from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import StrEnum
import hashlib
import json
import re
from typing import Any, Iterable

from nexus.agents import MANIFESTS


class LoopPhase(StrEnum):
    ORIENT = "ORIENT"
    DECOMPOSE = "DECOMPOSE"
    DECIDE = "DECIDE"
    ACT = "ACT"
    OBSERVE = "OBSERVE"
    VERIFY = "VERIFY"
    REFLECT = "REFLECT"
    RECOVER = "RECOVER"
    REPORT = "REPORT"


class WorkStatus(StrEnum):
    PENDING = "pending"
    READY = "ready"
    ACTIVE = "active"
    BLOCKED = "blocked"
    DONE = "done"
    VERIFIED = "verified"
    FAILED = "failed"
    SKIPPED = "skipped"


@dataclass(slots=True)
class WorkItem:
    id: str
    title: str
    objective: str
    owner: str = "orchestrator"
    dependencies: tuple[str, ...] = ()
    done_when: tuple[str, ...] = ()
    status: WorkStatus = WorkStatus.PENDING
    attempts: int = 0
    evidence: list[str] = field(default_factory=list)
    last_error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        value = asdict(self)
        value["status"] = self.status.value
        value["dependencies"] = list(self.dependencies)
        value["done_when"] = list(self.done_when)
        return value


@dataclass(slots=True)
class ActionCritique:
    accepted: bool
    violations: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    focus_id: str | None = None
    phase: LoopPhase = LoopPhase.DECIDE

    def to_dict(self) -> dict[str, Any]:
        return {
            "accepted": self.accepted,
            "violations": list(self.violations),
            "warnings": list(self.warnings),
            "focusId": self.focus_id,
            "phase": self.phase.value,
        }


@dataclass(slots=True)
class Reflection:
    progress: bool
    failure_class: str | None
    strategy: str
    next_phase: LoopPhase
    focus_id: str | None
    progress_percent: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "progress": self.progress,
            "failureClass": self.failure_class,
            "strategy": self.strategy,
            "nextPhase": self.next_phase.value,
            "focusId": self.focus_id,
            "progressPercent": self.progress_percent,
        }


_READ_TOOLS = {
    "read_file", "list_directory", "repository_map", "git_status", "git_diff",
    "system_info", "http_get", "web_search", "hash_file", "security_audit",
    "binary_inspect", "dependency_inventory", "workspace_permissions",
    "local_ports", "apk_metadata",
}
_WRITE_TOOLS = {"write_file", "atomic_edit", "checkpoint_restore", "shell", "create_zip"}
_VERIFY_TOOLS = {
    "git_status", "git_diff", "security_audit", "hash_file", "dependency_inventory",
    "workspace_permissions", "binary_inspect", "apk_metadata",
}
_SHELL_READ_COMMANDS = {
    "cat", "head", "tail", "grep", "rg", "find", "ls", "pwd", "wc", "stat",
    "file", "which", "command", "env", "printenv", "uname", "du", "df",
}
_SHELL_VERIFY_MARKERS = {
    "pytest", "unittest", "compileall", "ruff", "mypy", "pyright", "shellcheck",
    "test", "vet", "lint", "check", "build", "tsc", "eslint", "sha256sum",
}


def _clean_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value.strip()] if value.strip() else []
    if not isinstance(value, Iterable) or isinstance(value, (bytes, dict)):
        return []
    return [str(item).strip() for item in value if str(item).strip()]


def _slug(value: str) -> str:
    value = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return value[:40] or "work"


class CognitiveCore:
    """Provider-independent task state, action criticism, and completion gates.

    The model proposes actions. The cognitive core owns the task graph, validates
    proposals, records observed evidence, detects no-progress loops, and decides
    whether a final answer is allowed. This keeps the same engineering behaviour
    across hosted APIs, local models, and future provider adapters.
    """

    def __init__(
        self,
        *,
        task: str,
        profile: Any,
        plan: dict[str, Any],
        contract: dict[str, Any],
        tool_descriptors: list[dict[str, Any]],
        no_progress_limit: int = 4,
    ) -> None:
        self.task = task
        self.profile = profile
        self.plan = plan
        self.contract = contract
        self.tool_descriptors = tool_descriptors
        self.tool_names = {str(item.get("name")) for item in tool_descriptors}
        self.no_progress_limit = max(2, no_progress_limit)
        self.phase = LoopPhase.ORIENT
        self.cycle = 0
        self.work_items = self._build_graph(plan)
        self.focus_id: str | None = None
        self.hypotheses = _clean_list(plan.get("unknowns"))
        self.invariants = _clean_list(plan.get("invariants")) + [
            "Never claim an unobserved result.",
            "Stay inside the authorised workspace.",
            "Inspect before changing and verify after changing.",
        ]
        self.decision_log: list[dict[str, Any]] = []
        self.observations: list[dict[str, Any]] = []
        self.evidence_ids: list[str] = []
        self.failures: list[dict[str, Any]] = []
        self.no_progress_cycles = 0
        self._last_progress_token = ""
        self._last_action_fingerprint = ""
        self._rejected_fingerprints: dict[str, int] = {}
        self.modified = False
        self.verified = False
        self.tool_evidence = False
        self.phase = LoopPhase.DECOMPOSE
        self._refresh_readiness()
        self.focus_id = self._select_focus()

    @staticmethod
    def _build_graph(plan: dict[str, Any]) -> list[WorkItem]:
        workstreams = plan.get("workstreams")
        items: list[WorkItem] = []
        if isinstance(workstreams, list):
            for index, raw in enumerate(workstreams, 1):
                if isinstance(raw, str):
                    raw = {"title": raw, "objective": raw}
                if not isinstance(raw, dict):
                    continue
                item_id = str(raw.get("id") or f"W{index:02d}").upper()
                title = str(raw.get("title") or raw.get("objective") or f"Workstream {index}").strip()
                objective = str(raw.get("objective") or title).strip()
                dependencies = tuple(str(dep).upper() for dep in _clean_list(raw.get("dependencies")))
                done_when = tuple(_clean_list(raw.get("done_when") or raw.get("doneWhen")))
                items.append(WorkItem(
                    id=item_id,
                    title=title,
                    objective=objective,
                    owner=str(raw.get("owner") or "orchestrator"),
                    dependencies=dependencies,
                    done_when=done_when,
                ))
        if not items:
            for index, step in enumerate(_clean_list(plan.get("steps")), 1):
                item_id = f"W{index:02d}"
                dependencies = (f"W{index - 1:02d}",) if index > 1 else ()
                items.append(WorkItem(
                    id=item_id,
                    title=step[:90],
                    objective=step,
                    owner="orchestrator",
                    dependencies=dependencies,
                    done_when=(f"Observable evidence confirms: {step}",),
                ))
        if not items:
            items.append(WorkItem(
                id="W01",
                title="Complete task",
                objective=str(plan.get("goal") or "Complete the requested task"),
                done_when=("Task requirements are supported by evidence",),
            ))
        return items

    def _refresh_readiness(self) -> None:
        statuses = {item.id: item.status for item in self.work_items}
        for item in self.work_items:
            if item.status not in {WorkStatus.PENDING, WorkStatus.BLOCKED, WorkStatus.READY}:
                continue
            dependencies_done = all(
                statuses.get(dep) in {WorkStatus.DONE, WorkStatus.VERIFIED, WorkStatus.SKIPPED}
                for dep in item.dependencies
            )
            item.status = WorkStatus.READY if dependencies_done else WorkStatus.BLOCKED

    def _select_focus(self) -> str | None:
        self._refresh_readiness()
        for item in self.work_items:
            if item.status in {WorkStatus.ACTIVE, WorkStatus.READY}:
                return item.id
        for item in self.work_items:
            if item.status not in {WorkStatus.DONE, WorkStatus.VERIFIED, WorkStatus.SKIPPED}:
                return item.id
        return None

    def current_item(self) -> WorkItem | None:
        return next((item for item in self.work_items if item.id == self.focus_id), None)

    def begin_cycle(self) -> dict[str, Any]:
        self.cycle += 1
        self.phase = LoopPhase.ORIENT
        self.focus_id = self._select_focus()
        item = self.current_item()
        if item and item.status == WorkStatus.READY:
            item.status = WorkStatus.ACTIVE
        return {
            "cycle": self.cycle,
            "phase": self.phase.value,
            "focusId": self.focus_id,
            "focus": item.objective if item else "Completion and reporting",
            "progressPercent": self.progress_percent(),
        }

    def snapshot(self) -> dict[str, Any]:
        item = self.current_item()
        return {
            "protocol": "NEXUS_COGNITIVE_KERNEL_V4",
            "phase": self.phase.value,
            "cycle": self.cycle,
            "focus": item.to_dict() if item else None,
            "progressPercent": self.progress_percent(),
            "workGraph": [work.to_dict() for work in self.work_items],
            "invariants": self.invariants[-10:],
            "unknowns": self.hypotheses[-10:],
            "recentDecisions": self.decision_log[-6:],
            "recentObservations": self.observations[-8:],
            "recentFailures": self.failures[-5:],
            "completionState": {
                "modifiedWorkspace": self.modified,
                "toolEvidence": self.tool_evidence,
                "verificationObserved": self.verified,
                "noProgressCycles": self.no_progress_cycles,
            },
            "doctrine": [
                "Orient from evidence, not assumptions.",
                "Choose one focused next action with an expected observation.",
                "Act through a registered tool only.",
                "Observe exact output and update the task graph.",
                "Verify changes independently before completion.",
                "Reflect after every action; change strategy when progress stalls.",
            ],
        }

    @staticmethod
    def _action_fingerprint(action: dict[str, Any]) -> str:
        tool = action.get("tool") or {}
        delegate = action.get("delegate") or {}
        value = {
            "final": bool("final" in action),
            "name": tool.get("name"),
            "arguments": tool.get("arguments") or {},
            "delegateAgent": delegate.get("agent"),
            "delegateWorkItem": delegate.get("workItem"),
            "focus": (action.get("brain") or {}).get("focus"),
        }
        return hashlib.sha256(json.dumps(value, sort_keys=True, default=str).encode()).hexdigest()

    def critique(
        self,
        action: dict[str, Any],
        *,
        evidence_required: bool,
        verification_required: bool,
    ) -> ActionCritique:
        self.phase = LoopPhase.DECIDE
        violations: list[str] = []
        warnings: list[str] = []
        fingerprint = self._action_fingerprint(action)
        self._last_action_fingerprint = fingerprint

        brain = action.get("brain") or {}
        if brain and not isinstance(brain, dict):
            violations.append("brain metadata must be an object")
            brain = {}
        focus = str(brain.get("focus") or self.focus_id or "").upper() or None
        if focus and focus not in {item.id for item in self.work_items}:
            warnings.append(f"Unknown focus {focus}; current focus {self.focus_id} will be used")
            focus = self.focus_id

        if "final" in action:
            gate = self.completion_gate(
                evidence_required=evidence_required,
                verification_required=verification_required,
            )
            violations.extend(gate)
            phase = LoopPhase.REPORT
        elif "delegate" in action:
            phase = LoopPhase.DECIDE
            delegate = action.get("delegate")
            if not isinstance(delegate, dict):
                violations.append("delegate must be an object")
            else:
                target = str(delegate.get("agent") or "").strip()
                work_item = str(delegate.get("workItem") or self.focus_id or "").upper()
                reason = str(delegate.get("reason") or "").strip()
                current = self.current_item()
                if not target:
                    violations.append("delegate.agent is required")
                elif target not in MANIFESTS:
                    violations.append(f"unknown specialist: {target}")
                elif current and target == current.owner:
                    violations.append(f"work item {current.id} is already owned by {target}")
                if not work_item:
                    violations.append("delegate.workItem is required")
                elif work_item != self.focus_id:
                    violations.append("delegation may only transfer the current focused work item")
                if not reason:
                    violations.append("delegate.reason is required")
                elif len(reason) < 12:
                    warnings.append("Handoff reason is too brief to preserve useful context")
                if not self.tool_evidence and target not in {"explorer", "architect", "research"}:
                    warnings.append("Delegating implementation before inspection evidence may increase rework")
        else:
            tool = action.get("tool")
            phase = LoopPhase.ACT
            if not isinstance(tool, dict):
                violations.append("action must contain a tool object, delegate object, or final")
            else:
                name = str(tool.get("name") or "")
                arguments = tool.get("arguments")
                if not name:
                    violations.append("tool.name is required")
                elif name not in self.tool_names:
                    violations.append(f"unknown tool: {name}")
                if arguments is None:
                    tool["arguments"] = {}
                elif not isinstance(arguments, dict):
                    violations.append("tool.arguments must be an object")
                if name in _WRITE_TOOLS and not self.tool_evidence:
                    warnings.append("Workspace modification proposed before any successful inspection evidence")
                expected = str(brain.get("expected") or "").strip()
                if not expected:
                    warnings.append("No expected observation supplied; infer one from the tool purpose")

        if self._rejected_fingerprints.get(fingerprint, 0) >= 2:
            violations.append("the same rejected action was proposed repeatedly")
        accepted = not violations
        if not accepted:
            self._rejected_fingerprints[fingerprint] = self._rejected_fingerprints.get(fingerprint, 0) + 1
        critique = ActionCritique(accepted, violations, warnings, focus, phase)
        self.decision_log.append({
            "cycle": self.cycle,
            "accepted": accepted,
            "focusId": focus,
            "tool": str((action.get("tool") or {}).get("name") or ("delegate" if "delegate" in action else "final")),
            "violations": violations,
            "warnings": warnings,
        })
        return critique


    def observe_handoff(self, *, to_agent: str, reason: str, work_item_id: str | None = None) -> Reflection:
        """Record a specialist transfer without falsely treating it as task evidence."""
        target_id = (work_item_id or self.focus_id or "").upper()
        item = next((row for row in self.work_items if row.id == target_id), None)
        if item is None:
            raise ValueError(f"Unknown work item for handoff: {target_id or '<none>'}")
        previous = item.owner
        item.owner = to_agent
        item.status = WorkStatus.READY
        self.focus_id = item.id
        self.phase = LoopPhase.REFLECT
        self.no_progress_cycles = 0
        self.decision_log.append({
            "cycle": self.cycle,
            "accepted": True,
            "focusId": item.id,
            "tool": "delegate",
            "fromAgent": previous,
            "toAgent": to_agent,
            "reason": reason[:500],
            "violations": [],
            "warnings": [],
        })
        return Reflection(
            progress=True,
            failure_class=None,
            strategy=f"Handoff accepted. {to_agent} now owns {item.id}; continue from the existing evidence without repeating completed inspection.",
            next_phase=LoopPhase.ORIENT,
            focus_id=item.id,
            progress_percent=self.progress_percent(),
        )

    def completion_gate(self, *, evidence_required: bool, verification_required: bool) -> list[str]:
        violations: list[str] = []
        if evidence_required and not self.tool_evidence:
            violations.append("completion blocked: no successful workspace tool evidence")
        if (verification_required or self.modified) and not self.verified:
            violations.append("completion blocked: modified or verification-required work lacks independent verification")
        if self.no_progress_cycles >= self.no_progress_limit:
            violations.append("completion blocked: loop stalled; report the blocker or materially change strategy")
        blocking = [item.id for item in self.work_items if item.status in {WorkStatus.ACTIVE, WorkStatus.FAILED}]
        if blocking and (verification_required or self.modified) and not self.verified:
            violations.append("completion blocked: active work items remain without verification: " + ", ".join(blocking[:5]))
        return violations

    @staticmethod
    def _failure_class(output: str, metadata: dict[str, Any]) -> str:
        text = output.lower()
        if "permission" in text or "approval" in text or "denied" in text:
            return "permission"
        if "timed out" in text or "timeout" in text:
            return "timeout"
        if "command not found" in text or "no such file or directory" in text:
            return "environment"
        if "not logged" in text or "authentication" in text or "401" in text or "403" in text:
            return "authentication"
        if "usage limit" in text or "quota" in text or "429" in text or "credit" in text:
            return "quota"
        if "test" in text or metadata.get("exit_code") not in {None, 0}:
            return "execution"
        return "tool"

    @staticmethod
    def _shell_command(arguments: dict[str, Any], metadata: dict[str, Any] | None = None) -> list[str]:
        raw = (metadata or {}).get("command") or arguments.get("command") or []
        if isinstance(raw, str):
            # Classification only. Execution remains argument-array based in ShellTool.
            return raw.strip().split()
        if isinstance(raw, list):
            return [str(part) for part in raw]
        return []

    @classmethod
    def is_verification_action(
        cls,
        name: str,
        arguments: dict[str, Any],
        metadata: dict[str, Any] | None = None,
    ) -> bool:
        if name in _VERIFY_TOOLS:
            return True
        if name != "shell":
            return False
        command = cls._shell_command(arguments, metadata)
        lowered = [part.lower() for part in command]
        joined = " ".join(lowered)
        return any(marker in lowered or f" {marker} " in f" {joined} " for marker in _SHELL_VERIFY_MARKERS)

    @classmethod
    def is_modifying_action(
        cls,
        name: str,
        arguments: dict[str, Any],
        metadata: dict[str, Any] | None = None,
        risk: str = "read_only",
    ) -> bool:
        if name in _WRITE_TOOLS and name != "shell":
            return True
        if name != "shell":
            return risk in {"workspace_write", "system_change", "destructive"}
        command = cls._shell_command(arguments, metadata)
        if not command:
            return risk in {"workspace_write", "system_change", "destructive"}
        first = command[0].lower()
        if first in _SHELL_READ_COMMANDS or cls.is_verification_action(name, arguments, metadata):
            return False
        return True

    @staticmethod
    def _evidence_id(cycle: int, tool: str, output: str) -> str:
        digest = hashlib.sha256(f"{cycle}:{tool}:{output}".encode()).hexdigest()[:10]
        return f"E{cycle:02d}-{digest}"

    def observe_tool(
        self,
        *,
        name: str,
        arguments: dict[str, Any],
        ok: bool,
        output: str,
        metadata: dict[str, Any],
        risk: str = "read_only",
    ) -> Reflection:
        self.phase = LoopPhase.OBSERVE
        evidence_id = self._evidence_id(self.cycle, name, output)
        self.evidence_ids.append(evidence_id)
        item = self.current_item()
        if item:
            item.attempts += 1
            item.evidence.append(evidence_id)
        observation = {
            "id": evidence_id,
            "cycle": self.cycle,
            "tool": name,
            "ok": ok,
            "output": output[:600],
            "metadata": dict(metadata or {}),
            "focusId": self.focus_id,
        }
        self.observations.append(observation)
        if ok:
            self.tool_evidence = True
            modifying_action = self.is_modifying_action(name, arguments, metadata, risk)
            verification_action = self.is_verification_action(name, arguments, metadata)
            if modifying_action:
                self.modified = True
                # A previous check cannot verify a later mutation.
                self.verified = False
            if verification_action:
                self.verified = True
                if item:
                    item.status = WorkStatus.VERIFIED
            elif item and name in _READ_TOOLS:
                item.status = WorkStatus.DONE
            elif item:
                item.status = WorkStatus.DONE
            failure_class = None
        else:
            failure_class = self._failure_class(output, metadata)
            failure = {
                "cycle": self.cycle,
                "tool": name,
                "class": failure_class,
                "detail": output[:500],
                "focusId": self.focus_id,
            }
            self.failures.append(failure)
            if item:
                item.status = WorkStatus.FAILED
                item.last_error = output[:500]

        progress_token = hashlib.sha256(json.dumps({
            "statuses": [item.status.value for item in self.work_items],
            "evidence": self.evidence_ids[-5:],
            "modified": self.modified,
            "verified": self.verified,
            "ok": ok,
            "tool": name,
            "output": output[:300],
        }, sort_keys=True).encode()).hexdigest()
        progress = progress_token != self._last_progress_token and (ok or bool(output.strip()))
        if progress:
            self.no_progress_cycles = 0
            self._last_progress_token = progress_token
        else:
            self.no_progress_cycles += 1

        self.phase = LoopPhase.REFLECT
        strategy = self._strategy(ok, failure_class, name)
        if not ok and item:
            item.status = WorkStatus.READY if item.attempts < 3 else WorkStatus.BLOCKED
        self._refresh_readiness()
        self.focus_id = self._select_focus()
        next_phase = LoopPhase.RECOVER if not ok else (LoopPhase.VERIFY if self.modified and not self.verified else LoopPhase.ORIENT)
        return Reflection(
            progress=progress,
            failure_class=failure_class,
            strategy=strategy,
            next_phase=next_phase,
            focus_id=self.focus_id,
            progress_percent=self.progress_percent(),
        )

    def reject_action(self, critique: ActionCritique) -> Reflection:
        self.phase = LoopPhase.REFLECT
        self.no_progress_cycles += 1
        strategy = "Correct the protocol violation, inspect the current evidence, and choose a materially different valid action."
        if critique.violations:
            strategy += " Violations: " + "; ".join(critique.violations[:4])
        next_phase = LoopPhase.RECOVER if self.no_progress_cycles >= 2 else LoopPhase.DECIDE
        return Reflection(False, "invalid-decision", strategy, next_phase, self.focus_id, self.progress_percent())

    def _strategy(self, ok: bool, failure_class: str | None, tool: str) -> str:
        if ok:
            if self.modified and not self.verified:
                return "The action produced evidence. Run an independent verification step before reporting completion."
            return "The action produced evidence. Re-orient against the task graph and advance the focused work item."
        strategies = {
            "permission": "Do not repeat the operation blindly. Reduce scope, explain the exact change, or request the required approval.",
            "timeout": "Narrow the command, inspect partial state, and retry once with a bounded timeout.",
            "environment": "Inspect executable paths, platform constraints, and dependencies before choosing an alternate command.",
            "authentication": "Stop execution and report the exact authentication recovery action without inventing access.",
            "quota": "Stop provider-dependent retries. Preserve state and report the reset or alternate-provider path.",
            "execution": "Read the failing output, isolate the smallest root cause, then run a focused diagnostic instead of repeating the full command.",
            "tool": "Inspect the tool schema and current workspace state, then choose a different evidence-producing action.",
        }
        return strategies.get(failure_class or "tool", f"Change strategy after failed {tool} action.")

    def mark_focus_complete(self, *, verified: bool = False) -> None:
        item = self.current_item()
        if item:
            item.status = WorkStatus.VERIFIED if verified else WorkStatus.DONE
        self._refresh_readiness()
        self.focus_id = self._select_focus()

    def progress_percent(self) -> int:
        if not self.work_items:
            return 0
        weights = {
            WorkStatus.PENDING: 0.0,
            WorkStatus.BLOCKED: 0.0,
            WorkStatus.READY: 0.08,
            WorkStatus.ACTIVE: 0.40,
            WorkStatus.FAILED: 0.20,
            WorkStatus.DONE: 0.82,
            WorkStatus.VERIFIED: 1.0,
            WorkStatus.SKIPPED: 0.75,
        }
        score = sum(weights[item.status] for item in self.work_items) / len(self.work_items)
        return max(0, min(100, round(score * 100)))

    def final_evidence(self) -> dict[str, Any]:
        self.phase = LoopPhase.REPORT
        return {
            "progressPercent": self.progress_percent(),
            "workGraph": [item.to_dict() for item in self.work_items],
            "evidenceIds": list(self.evidence_ids),
            "modifiedWorkspace": self.modified,
            "verificationObserved": self.verified,
            "failures": self.failures[-10:],
            "cycles": self.cycle,
        }


def build_governed_bridge_prompt(task: str, bridge: str, workspace: str) -> str:
    """Wrap an external coding-agent prompt in the same NEXUS engineering doctrine."""
    return f"""NEXUS FORGE GOVERNED EXECUTION CONTRACT v3

You are operating as the {bridge} execution provider inside NEXUS FORGE.
The user's actual task is below. Treat the current directory as the only authorised workspace.

TASK
{task}

WORKSPACE
{workspace}

MANDATORY LOOP
1. ORIENT: inspect relevant repository state before assumptions.
2. DECOMPOSE: form a small dependency-aware plan and identify unknowns.
3. ACT: make the smallest coherent changes needed; do not stop after merely describing them.
4. OBSERVE: read exact command and tool output.
5. VERIFY: run focused tests or equivalent checks after modifications.
6. REFLECT: if a step fails, diagnose the failure and materially change strategy; do not repeat blindly.
7. REPORT: state files changed, verification run, observed results, blockers, and limitations.

INVARIANTS
- Never fabricate file contents, commands, tests, progress, or completion.
- Stay inside the authorised workspace.
- Preserve existing behaviour unless the task requires changing it.
- Prefer reversible edits and avoid destructive actions.
- A plan is not completion. Implementation plus observed verification is completion.
- If account quota, authentication, permissions, or platform limitations block work, report the exact blocker and preserve current state.

Begin execution now. Do not return a generic tutorial. Use your repository tools and finish as much of the task as the environment permits."""

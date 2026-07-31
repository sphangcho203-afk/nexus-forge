from __future__ import annotations

from collections.abc import Awaitable, Callable
import inspect
import json
from typing import Any

from nexus.agents import get_manifest
from nexus.exceptions import NexusError, ValidationError
from nexus.providers.base import Message
from nexus.providers.router import ProviderRouter
from nexus.runtime.action_protocol import normalise_action
from nexus.runtime.brain import CognitiveCore, LoopPhase
from nexus.runtime.kernel_v4 import COGNITIVE_PROTOCOL, WorldModel, build_contract, select_strategy
from nexus.runtime.budgets import BudgetExceeded, MissionBudget, limits_for_strategy
from nexus.runtime.capabilities import SpecialistCapabilityError, enforce_specialist_capability
from nexus.runtime.team import AgentTeamCoordinator, TeamConflict
from nexus.runtime.workflow import DurableWorkflow, NodeStatus, WorkflowConflict
from nexus.runtime.loop_guard import LoopGuard
from nexus.runtime.conversation import conversation_payload
from nexus.runtime.intelligence import (
    ContextShaper, EvidenceLedger, EvidenceRecord, RecoveryState, analyse_task,
)
from nexus.runtime.planner import Planner, normalise_plan, parse_json_object
from nexus.runtime.state import AgentState
from nexus.sessions.manager import SessionManager
from nexus.sessions.models import Session
from nexus.tools.registry import ToolRegistry


EventCallback = Callable[[str, dict[str, Any]], None | Awaitable[None]]

SYSTEM = """You are NEXUS FORGE, the reasoning provider attached to a local engineering cognitive core.
The cognitive core, not the provider, owns task state, permissions, evidence, progress, and completion gates.
You propose exactly one next action per cycle. NEXUS executes tools and returns observed output.

OPERATING DOCTRINE
- Orient from the supplied task graph, evidence ledger, and current focus.
- Resolve important unknowns before broad changes.
- Prefer one small evidence-producing action over vague multi-step narration.
- Inspect before modifying. Use atomic_edit for coherent multi-file changes.
- After modifications, independently verify with tests, status, diff, audit, or another suitable check.
- Diagnose failures from exact output and materially change strategy; never repeat blindly.
- Never fabricate file reads, command output, tests, citations, progress, costs, or completion.
- Stay inside the authorised workspace and registered tool set.
- Security work is local and defensive only.
- Do not reveal private chain-of-thought. Supply only concise action metadata.

RESPONSE PROTOCOL
Return exactly one JSON object and no markdown.

Tool action, Cognitive Kernel v4 shape:
{"summary":"short visible action","brain":{"focus":"W01","intent":"why this action is next","expected":"observable result","confidence":0.8},"tool":{"name":"tool_name","arguments":{}}}

Legacy tool shape is accepted:
{"summary":"short visible action","tool":{"name":"tool_name","arguments":{}}}

Finish only when the supplied completion gate permits it:
{"final":"evidence-backed result with observed verification and limitations","claims":[{"claim":"statement","evidence":["E01-id"]}]}

A plan is not completion. A confident tone is not evidence. NEXUS_COGNITIVE_KERNEL_V4"""


class Orchestrator:
    def __init__(
        self,
        router: ProviderRouter,
        tools: ToolRegistry,
        sessions: SessionManager,
        max_iterations: int = 12,
        max_repairs: int = 2,
        no_progress_limit: int = 4,
    ) -> None:
        self.router = router
        self.tools = tools
        self.sessions = sessions
        self.max_iterations = max(3, int(max_iterations))
        self.max_repairs = max(0, int(max_repairs))
        self.no_progress_limit = max(2, int(no_progress_limit))
        self.guard = LoopGuard(self.max_iterations, max_no_progress=self.no_progress_limit)

    async def _notify(self, callback: EventCallback | None, event: str, data: dict[str, Any]) -> None:
        if callback is None:
            return
        result = callback(event, data)
        if inspect.isawaitable(result):
            await result

    async def _workspace_context(self) -> dict[str, Any]:
        result = await self.tools.execute("repository_map", {"max_files": 500}, auto_approve=True)
        if not result.ok:
            return {"map": "", "metadata": {"error": result.output}}
        return {"map": result.output[:36_000], "metadata": result.metadata}

    async def _create_plan(self, task: str) -> dict[str, Any]:
        try:
            return await Planner(self.router).plan(task)
        except Exception as exc:
            return normalise_plan({
                "goal": task,
                "assumptions": [],
                "scope": {"included": ["authorised workspace"], "excluded": ["external systems"]},
                "unknowns": ["Relevant implementation paths have not yet been inspected"],
                "invariants": ["Preserve unrelated behaviour", "Do not fabricate verification"],
                "steps": ["Inspect relevant context", "Act minimally", "Verify evidence", "Report honestly"],
                "risks": [f"Planner unavailable: {type(exc).__name__}"],
                "verification": ["Inspect resulting files and status", "Run focused checks when permitted"],
                "completion_criteria": ["Task requirements are satisfied with observable evidence"],
            }, task)

    @staticmethod
    def _requires_tool_evidence(task: str, agent: str) -> bool:
        if agent in {
            "reviewer", "debugging", "security", "test-engineer", "release-manager",
            "coding", "architect", "integration", "performance", "explorer",
        }:
            return True
        lowered = task.lower()
        markers = {
            "inspect", "audit", "review", "fix", "change", "edit", "build", "test",
            "repository", "file", "code", "debug", "security", "dependency", "architecture",
        }
        return any(marker in lowered for marker in markers)

    async def run(
        self,
        task: str,
        provider: str,
        model: str,
        auto_approve: bool = False,
        on_status=None,
        on_event: EventCallback | None = None,
        agent: str = "orchestrator",
        session: Session | None = None,
        mentioned_context: list[dict[str, object]] | None = None,
    ) -> Session:
        ceiling = max(self.max_iterations, 24)
        task_profile = analyse_task(task, requested_agent=agent, ceiling=ceiling)
        agent = task_profile.agent
        manifest = get_manifest(agent)
        strategy = select_strategy(
            task_profile,
            risk="high" if task_profile.complexity.value == "high" else "moderate",
        )
        run_guard = LoopGuard(
            max(task_profile.max_iterations, strategy.max_cycles),
            max_repeats=3,
            max_no_progress=self.no_progress_limit,
        )
        shaper = ContextShaper(max(task_profile.context_budget, strategy.context_budget))
        budget = MissionBudget(limits_for_strategy(strategy))
        recovery = RecoveryState()
        ledger = EvidenceLedger()
        world = WorldModel()
        state = AgentState(task)
        if session is None:
            session = Session(task=task, provider=provider, model=model)
        else:
            session.task = task
            session.provider = provider
            session.model = model
            session.status = "running"
        self.sessions.save(session)
        conversation_history = conversation_payload(session, exclude_last_user=True)
        tool_descriptors = self.tools.descriptors()
        evidence_required = task_profile.evidence_required or self._requires_tool_evidence(task, agent)
        await self._notify(on_event, "task.classified", {
            "kind": task_profile.kind.value,
            "complexity": task_profile.complexity.value,
            "agent": agent,
            "confidence": task_profile.confidence,
            "iterationBudget": run_guard.max_iterations,
            "contextBudget": strategy.context_budget,
            "strategy": strategy.to_dict(),
            "missionBudget": budget.snapshot(),
            "signals": list(task_profile.signals),
        })

        await self._notify(on_event, "stage", {"phase": "ORIENT", "message": "Mapping the authorised workspace"})
        workspace = await self._workspace_context()
        await self._notify(on_event, "context.loaded", {
            "files": int(workspace.get("metadata", {}).get("count", 0)),
            "truncated": bool(workspace.get("metadata", {}).get("truncated", False)),
        })

        await self._notify(on_event, "stage", {"phase": "DECOMPOSE", "message": "Building a dependency-aware task graph"})
        plan = await self._create_plan(task)
        self.sessions.append(session, "plan", plan)
        await self._notify(on_event, "plan.created", {"plan": plan})

        contract_model = build_contract(
            task=task,
            profile=task_profile,
            strategy=strategy,
            workspace=str(self.tools.workspace) if hasattr(self.tools, "workspace") else "authorised workspace",
            permission_mode="autonomous" if auto_approve else "approval-gated",
            agent=agent,
            plan=plan,
        )
        contract = contract_model.to_dict() | {
            "specialistMission": manifest.mission,
            "evidenceRequired": evidence_required,
            "verificationRequired": task_profile.verification_required,
            "iterationBudget": run_guard.max_iterations,
            "contextBudget": strategy.context_budget,
            "classificationConfidence": task_profile.confidence,
            "completionGate": "Every completion claim must be supported by observed evidence after the last mutation.",
            "boundaries": [
                "authorised workspace only",
                "registered tools only",
                "no fabricated results",
                "defensive security only",
            ],
        }
        self.sessions.append(session, "contract", contract)
        await self._notify(on_event, "contract.created", contract)

        workflow = DurableWorkflow.from_plan(plan, concurrency=strategy.parallelism)
        team = AgentTeamCoordinator.from_workflow(workflow, max_parallel=strategy.parallelism)
        for unknown in plan.get("unknowns", []):
            world.add_unknown(str(unknown))
        await self._notify(on_event, "workflow.initialized", {
            "strategy": strategy.to_dict(),
            "workflow": workflow.snapshot.to_dict(),
            "team": team.snapshot(),
            "missionBudget": budget.snapshot(),
            "worldModel": world.to_dict(),
        })

        brain = CognitiveCore(
            task=task,
            profile=task_profile,
            plan=plan,
            contract=contract,
            tool_descriptors=tool_descriptors,
            no_progress_limit=self.no_progress_limit,
        )
        await self._notify(on_event, "brain.initialized", {
            "protocol": COGNITIVE_PROTOCOL,
            "strategy": strategy.to_dict(),
            "workflow": workflow.snapshot.to_dict(),
            "agent": agent,
            "workstreams": len(brain.work_items),
            "invariants": len(brain.invariants),
            "progressPercent": brain.progress_percent(),
            "snapshot": brain.snapshot(),
        })

        ledger.add(EvidenceRecord(
            "workspace_map",
            not bool(workspace.get("metadata", {}).get("error")),
            f"{workspace.get('metadata', {}).get('count', 0)} files mapped",
            source="repository_map",
        ))

        try:
            while True:
                try:
                    budget.consume_cycle()
                except BudgetExceeded as exc:
                    await self._notify(on_event, "mission.budget.exceeded", {
                        "metric": exc.metric.value,
                        "used": exc.used,
                        "limit": exc.limit,
                        "budget": budget.snapshot(),
                    })
                    raise NexusError(str(exc)) from exc
                if state.iteration >= run_guard.max_iterations:
                    raise NexusError(f"Maximum cognitive cycles reached ({run_guard.max_iterations})")
                cycle = brain.begin_cycle()
                await self._notify(on_event, "brain.cycle.started", cycle)
                await self._notify(on_event, "brain.focus", {
                    "cycle": cycle["cycle"],
                    "focusId": cycle["focusId"],
                    "focus": cycle["focus"],
                    "progressPercent": cycle["progressPercent"],
                    "workGraph": [item.to_dict() for item in brain.work_items],
                })
                current_item = brain.current_item()
                active_agent = current_item.owner if current_item and current_item.owner else agent
                active_manifest = get_manifest(active_agent)
                if current_item is not None:
                    try:
                        workflow_node = workflow.get(current_item.id)
                        if workflow_node.status is NodeStatus.READY:
                            try:
                                assignment = team.start(current_item.id, agent=active_agent)
                                workflow.start(current_item.id, agent=active_agent)
                            except (WorkflowConflict, TeamConflict) as exc:
                                try:
                                    team.fail(current_item.id, str(exc), retryable=True)
                                except TeamConflict:
                                    pass
                                raise NexusError(f"Unable to start workstream {current_item.id}: {exc}") from exc
                            await self._notify(on_event, "agent.assigned", {
                                "agent": active_agent,
                                "workItem": current_item.id,
                                "assignment": assignment.to_dict(),
                                "manifest": active_manifest.to_dict(),
                                "workflow": workflow.snapshot.to_dict(),
                                "team": team.snapshot(),
                            })
                    except WorkflowConflict:
                        pass
                context = {
                    "task": task,
                    "conversationHistory": conversation_history,
                    "attachedContext": list(mentioned_context or []),
                    "contract": contract,
                    "strategy": strategy.to_dict(),
                    "worldModel": world.to_dict(),
                    "workflow": workflow.snapshot.to_dict(),
                    "team": team.snapshot(),
                    "missionBudget": budget.snapshot(),
                    "specialist": active_manifest.to_dict(),
                    "iteration": state.iteration,
                    "plan": plan,
                    "brain": brain.snapshot(),
                    "workspace": shaper.workspace(workspace),
                    "tools": tool_descriptors,
                    "toolResults": shaper.tool_results(state.tool_results),
                    "tool_results": shaper.tool_results(state.tool_results),
                    "evidenceLedger": ledger.recent(16),
                    "recovery": {
                        "consecutiveFailures": recovery.consecutive_failures,
                        "repairsUsed": recovery.repairs_used,
                        "lastFailedTool": recovery.last_failed_tool,
                    },
                }
                await self._notify(on_event, "stage", {
                    "phase": "DECIDE",
                    "message": f"Selecting the next evidence-producing action ({state.iteration + 1}/{run_guard.max_iterations})",
                })
                provider_messages = [
                    Message("system", SYSTEM.replace("NEXUS_COGNITIVE_KERNEL_V4", COGNITIVE_PROTOCOL) + "\nACTIVE_SPECIALIST\n" + active_manifest.prompt),
                    Message("user", json.dumps(context, ensure_ascii=False)),
                ]
                try:
                    budget.consume_provider_call(prompt="\n".join(message.content for message in provider_messages))
                    result = await self.router.complete(provider_messages)
                    budget.consume_provider_response(result)
                    route = dict((result.raw or {}).get("nexusRoute") or {})
                    if route:
                        await self._notify(on_event, "provider.route.selected", {
                            "provider": route.get("selected") or self.router.primary,
                            "model": self.router.model,
                            "primary": route.get("primary") or self.router.primary,
                            "fallbackUsed": bool(route.get("fallbackUsed")),
                            "attempts": list(route.get("attempts") or []),
                            "health": dict(route.get("health") or {}),
                        })
                except BudgetExceeded as exc:
                    await self._notify(on_event, "mission.budget.exceeded", {
                        "metric": exc.metric.value,
                        "used": exc.used,
                        "limit": exc.limit,
                        "budget": budget.snapshot(),
                    })
                    raise NexusError(str(exc)) from exc
                raw_action = parse_json_object(result.content)
                action = normalise_action(raw_action, default_focus=brain.focus_id)
                self.sessions.append(session, "model_action", action)
                critique = brain.critique(
                    action,
                    evidence_required=evidence_required,
                    verification_required=task_profile.verification_required,
                )
                await self._notify(
                    on_event,
                    "brain.action.accepted" if critique.accepted else "brain.action.rejected",
                    critique.to_dict() | {"cycle": brain.cycle},
                )

                if not critique.accepted:
                    reflection = brain.reject_action(critique)
                    feedback = {
                        "name": "cognitive_critic",
                        "arguments": {},
                        "ok": False,
                        "output": reflection.strategy,
                        "metadata": critique.to_dict(),
                    }
                    state.tool_results.append(feedback)
                    ledger.add(EvidenceRecord(
                        "decision_rejected", False, reflection.strategy[:500], source="cognitive_critic",
                        metadata=critique.to_dict(),
                    ))
                    run_guard.observe(reflection.strategy, progress=False)
                    await self._notify(on_event, "brain.reflection", reflection.to_dict())
                    state.iteration += 1
                    continue

                if "delegate" in action:
                    delegation = dict(action.get("delegate") or {})
                    target_agent = str(delegation.get("agent") or "").strip()
                    work_item_id = str(delegation.get("workItem") or brain.focus_id or "").upper()
                    reason = " ".join(str(delegation.get("reason") or "Specialist handoff").split())
                    try:
                        workflow_node = workflow.get(work_item_id)
                        assignment = team.get(work_item_id)
                        source_agent = assignment.agent
                        evidence_ids = list(assignment.evidence_ids)
                        if workflow_node.status is NodeStatus.RUNNING:
                            workflow.reassign(work_item_id, target_agent)
                        else:
                            workflow_node.owner = target_agent
                            workflow_node.assigned_agent = ""
                            workflow.snapshot.revision += 1
                        handoff = team.handoff(
                            work_item_id,
                            to_agent=target_agent,
                            reason=reason,
                            evidence_ids=evidence_ids,
                        )
                        reflection = brain.observe_handoff(
                            to_agent=target_agent,
                            reason=reason,
                            work_item_id=work_item_id,
                        )
                    except (WorkflowConflict, TeamConflict, ValueError) as exc:
                        raise NexusError(f"Unable to hand off {work_item_id or 'focused work'}: {exc}") from exc
                    handoff_payload = {
                        "workItem": work_item_id,
                        "fromAgent": source_agent,
                        "toAgent": target_agent,
                        "reason": reason,
                        "handoff": handoff.to_dict(),
                        "workflow": workflow.snapshot.to_dict(),
                        "team": team.snapshot(),
                        "missionBudget": budget.snapshot(),
                    }
                    self.sessions.append(session, "agent_handoff", handoff_payload)
                    await self._notify(on_event, "agent.handoff", handoff_payload)
                    await self._notify(on_event, "brain.reflection", reflection.to_dict())
                    await self._notify(on_event, "brain.progress", {
                        "cycle": brain.cycle,
                        "progressPercent": reflection.progress_percent,
                        "focusId": reflection.focus_id,
                        "modifiedWorkspace": brain.modified,
                        "verificationObserved": brain.verified,
                        "workGraph": [item.to_dict() for item in brain.work_items],
                        "workflow": workflow.snapshot.to_dict(),
                        "team": team.snapshot(),
                        "missionBudget": budget.snapshot(),
                        "worldModelRevision": world.revision,
                    })
                    run_guard.observe(
                        json.dumps({"handoff": work_item_id, "from": source_agent, "to": target_agent}, sort_keys=True),
                        progress=True,
                    )
                    state.iteration += 1
                    continue

                if "final" in action:
                    final_evidence = brain.final_evidence()
                    await self._notify(on_event, "brain.completed", {
                        **final_evidence,
                        "team": team.snapshot(),
                        "missionBudget": budget.snapshot(),
                    })
                    await self._notify(on_event, "verification.completed", {
                        "message": f"Completion gate passed with {ledger.count()} evidence record(s).",
                        "evidence": ledger.recent(16),
                        "brain": final_evidence,
                        "team": team.snapshot(),
                        "missionBudget": budget.snapshot(),
                    })
                    state.final = str(action["final"])
                    session.status = "completed"
                    self.sessions.append(session, "final", {
                        "content": state.final,
                        "claims": action.get("claims") or [],
                        "evidence": ledger.recent(100),
                        "brain": final_evidence,
                        "team": team.snapshot(),
                        "missionBudget": budget.snapshot(),
                    })
                    await self._notify(on_event, "report.ready", {
                        "content": state.final,
                        "evidence": ledger.recent(100),
                        "brain": final_evidence,
                        "team": team.snapshot(),
                        "missionBudget": budget.snapshot(),
                    })
                    return session

                acted_focus_id = critique.focus_id or brain.focus_id
                tool = action.get("tool") or {}
                name = str(tool.get("name") or "")
                arguments = dict(tool.get("arguments") or {})
                run_guard.check(state.iteration, name, arguments)
                summary = str(action.get("summary") or f"Running {name}")
                if on_status:
                    on_status(summary)
                await self._notify(on_event, "stage", {"phase": "ACT", "message": summary})
                descriptor = next((item for item in tool_descriptors if item["name"] == name), {})
                try:
                    capability = enforce_specialist_capability(
                        active_manifest,
                        descriptor or {"name": name, "risk": "read_only"},
                    )
                except SpecialistCapabilityError as exc:
                    decision = {
                        "agent": active_manifest.id,
                        "tool": name,
                        "detail": str(exc),
                    }
                    await self._notify(on_event, "agent.capability.blocked", decision)
                    raise NexusError(str(exc)) from exc
                await self._notify(on_event, "agent.capability.allowed", capability.to_dict())
                try:
                    budget.consume_tool(descriptor or {"name": name, "risk": "read_only"})
                except BudgetExceeded as exc:
                    await self._notify(on_event, "mission.budget.exceeded", {
                        "metric": exc.metric.value,
                        "used": exc.used,
                        "limit": exc.limit,
                        "tool": name,
                        "budget": budget.snapshot(),
                    })
                    raise NexusError(str(exc)) from exc
                await self._notify(on_event, "tool.started", {
                    "name": name,
                    "arguments": arguments,
                    "summary": summary,
                    "focusId": acted_focus_id,
                    "cycle": brain.cycle,
                    "missionBudget": budget.snapshot(),
                })
                tool_result = await self.tools.execute(name, arguments, auto_approve=auto_approve)
                record = {
                    "name": name,
                    "arguments": arguments,
                    "ok": tool_result.ok,
                    "output": tool_result.output[:30_000],
                    "metadata": tool_result.metadata,
                }
                state.tool_results.append(record)
                ledger.add(EvidenceRecord(
                    "tool_result", tool_result.ok, tool_result.output[:500], source=name,
                    metadata={"arguments": arguments, **dict(tool_result.metadata or {})},
                ))
                if tool_result.ok:
                    fact = world.observe(
                        tool_result.output[:1000] or f"{name} completed successfully",
                        source=name,
                        confidence=1.0,
                    )
                    await self._notify(on_event, "world.observed", {
                        "fact": fact.to_dict(),
                        "worldModel": world.to_dict(),
                    })
                recovery.observe(name, tool_result.ok)
                self.sessions.append(session, "tool_result", record)
                await self._notify(on_event, "tool.completed", record)
                reflection = brain.observe_tool(
                    name=name,
                    arguments=arguments,
                    ok=tool_result.ok,
                    output=tool_result.output,
                    metadata=tool_result.metadata,
                    risk=str(descriptor.get("risk") or "read_only"),
                )
                run_guard.observe(
                    json.dumps({"focus": reflection.focus_id, "progress": reflection.progress_percent, "tool": name, "ok": tool_result.ok}, sort_keys=True),
                    progress=reflection.progress,
                )
                if tool_result.ok and brain.is_verification_action(name, arguments, tool_result.metadata):
                    ledger.add(EvidenceRecord("verification", True, tool_result.output[:500], source=name))
                await self._notify(on_event, "brain.observation", {
                    "cycle": brain.cycle,
                    "tool": name,
                    "ok": tool_result.ok,
                    "focusId": critique.focus_id,
                    "progressPercent": reflection.progress_percent,
                })
                await self._notify(on_event, "brain.reflection", reflection.to_dict())
                focus_item = next((item for item in brain.work_items if item.id == acted_focus_id), None)
                if focus_item is not None:
                    try:
                        workflow_node = workflow.get(focus_item.id)
                        evidence_ids = list(focus_item.evidence)
                        if focus_item.status.value in {"done", "verified"} and workflow_node.status is NodeStatus.RUNNING:
                            workflow.complete(
                                focus_item.id,
                                evidence_ids=evidence_ids,
                                verified=focus_item.status.value == "verified",
                            )
                            team.complete(focus_item.id, evidence_ids=evidence_ids)
                        elif not tool_result.ok and workflow_node.status is NodeStatus.RUNNING:
                            workflow.fail(focus_item.id, tool_result.output[:500], retryable=True)
                            team.fail(focus_item.id, tool_result.output[:500], retryable=True)
                    except WorkflowConflict:
                        pass
                await self._notify(on_event, "brain.progress", {
                    "cycle": brain.cycle,
                    "progressPercent": reflection.progress_percent,
                    "focusId": reflection.focus_id,
                    "modifiedWorkspace": brain.modified,
                    "verificationObserved": brain.verified,
                    "workGraph": [item.to_dict() for item in brain.work_items],
                    "workflow": workflow.snapshot.to_dict(),
                    "team": team.snapshot(),
                    "missionBudget": budget.snapshot(),
                    "worldModelRevision": world.revision,
                })

                should_replan = recovery.should_replan(self.max_repairs)
                if reflection.next_phase == LoopPhase.RECOVER and recovery.repairs_used < self.max_repairs:
                    should_replan = should_replan or recovery.consecutive_failures >= 1
                if should_replan:
                    await self._notify(on_event, "recovery.started", {
                        "failedTool": recovery.last_failed_tool,
                        "repair": recovery.repairs_used + 1,
                        "message": reflection.strategy,
                    })
                    plan = await self._create_plan(
                        task
                        + "\nThe prior strategy failed. Use this failure evidence and produce a materially different, safer task graph:\n"
                        + json.dumps(brain.failures[-3:], ensure_ascii=False)
                    )
                    self.sessions.append(session, "replan", plan)
                    recovery.mark_repair()
                    workflow = DurableWorkflow.from_plan(plan, concurrency=strategy.parallelism)
                    team = AgentTeamCoordinator.from_workflow(workflow, max_parallel=strategy.parallelism)
                    brain = CognitiveCore(
                        task=task,
                        profile=task_profile,
                        plan=plan,
                        contract=contract,
                        tool_descriptors=tool_descriptors,
                        no_progress_limit=self.no_progress_limit,
                    )
                    # Preserve observed truth across replanning.
                    brain.tool_evidence = ledger.has_successful_tool_evidence()
                    brain.verified = ledger.has_verification()
                    brain.modified = any(
                        str(item.get("risk")) in {"workspace_write", "system_change", "destructive"}
                        for item in tool_descriptors
                        if item.get("name") in {entry.get("name") for entry in state.tool_results if entry.get("ok")}
                    )
                    await self._notify(on_event, "plan.revised", {
                        "plan": plan,
                        "workflow": workflow.snapshot.to_dict(),
                        "team": team.snapshot(),
                        "missionBudget": budget.snapshot(),
                    })
                state.iteration += 1
        except Exception as exc:
            session.status = "failed"
            self.sessions.append(session, "error", {"type": type(exc).__name__, "message": str(exc)})
            await self._notify(on_event, "agent.failed", {"type": type(exc).__name__, "message": str(exc)})
            raise

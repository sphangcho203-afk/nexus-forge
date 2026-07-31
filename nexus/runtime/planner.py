from __future__ import annotations

import json
from typing import Any

from nexus.exceptions import ValidationError
from nexus.providers.base import Message
from nexus.providers.router import ProviderRouter


def parse_json_object(text: str) -> dict[str, Any]:
    text = text.strip()
    try:
        value = json.loads(text)
        if not isinstance(value, dict):
            raise ValidationError("Model JSON must be an object")
        return value
    except json.JSONDecodeError:
        decoder = json.JSONDecoder()
        for index, char in enumerate(text):
            if char != "{":
                continue
            try:
                value, _ = decoder.raw_decode(text[index:])
            except json.JSONDecodeError:
                continue
            if isinstance(value, dict):
                return value
        raise ValidationError("Model did not return a valid JSON object")


def _list(value: Any) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def normalise_plan(plan: dict[str, Any], task: str) -> dict[str, Any]:
    plan = dict(plan)
    plan.setdefault("protocol", "NEXUS_PLAN_V3")
    plan.setdefault("goal", task)
    plan["assumptions"] = [str(item) for item in _list(plan.get("assumptions")) if str(item).strip()]
    scope = plan.get("scope") if isinstance(plan.get("scope"), dict) else {}
    plan["scope"] = {
        "included": [str(item) for item in _list(scope.get("included"))],
        "excluded": [str(item) for item in _list(scope.get("excluded"))],
    }
    steps = [str(item) for item in _list(plan.get("steps")) if str(item).strip()]
    if not steps:
        steps = ["Inspect relevant context", "Implement the smallest coherent change", "Verify observed behaviour", "Report evidence and limitations"]
    plan["steps"] = steps
    plan["risks"] = [str(item) for item in _list(plan.get("risks")) if str(item).strip()]
    plan["unknowns"] = [str(item) for item in _list(plan.get("unknowns")) if str(item).strip()]
    plan["invariants"] = [str(item) for item in _list(plan.get("invariants")) if str(item).strip()]
    plan["verification"] = [str(item) for item in _list(plan.get("verification")) if str(item).strip()]
    if not plan["verification"]:
        plan["verification"] = ["Inspect resulting state", "Run focused checks when permitted"]
    plan["completion_criteria"] = [str(item) for item in _list(plan.get("completion_criteria")) if str(item).strip()]
    if not plan["completion_criteria"]:
        plan["completion_criteria"] = ["Every completion claim is supported by observed evidence"]

    workstreams = plan.get("workstreams")
    normalised: list[dict[str, Any]] = []
    if isinstance(workstreams, list):
        for index, raw in enumerate(workstreams, 1):
            if isinstance(raw, str):
                raw = {"title": raw, "objective": raw}
            if not isinstance(raw, dict):
                continue
            normalised.append({
                "id": str(raw.get("id") or f"W{index:02d}").upper(),
                "title": str(raw.get("title") or raw.get("objective") or f"Workstream {index}"),
                "objective": str(raw.get("objective") or raw.get("title") or f"Complete workstream {index}"),
                "owner": str(raw.get("owner") or "orchestrator"),
                "dependencies": [str(value).upper() for value in _list(raw.get("dependencies"))],
                "done_when": [str(value) for value in _list(raw.get("done_when") or raw.get("doneWhen"))],
            })
    if not normalised:
        for index, step in enumerate(steps, 1):
            normalised.append({
                "id": f"W{index:02d}",
                "title": step[:90],
                "objective": step,
                "owner": "orchestrator",
                "dependencies": [f"W{index - 1:02d}"] if index > 1 else [],
                "done_when": [f"Observed evidence supports: {step}"],
            })
    plan["workstreams"] = normalised
    matrix = plan.get("verification_matrix")
    if not isinstance(matrix, list):
        matrix = [
            {"claim": criterion, "evidence": plan["verification"]}
            for criterion in plan["completion_criteria"]
        ]
    plan["verification_matrix"] = matrix
    return plan


class Planner:
    def __init__(self, router: ProviderRouter):
        self.router = router

    async def plan(self, task: str) -> dict[str, Any]:
        prompt = {
            "protocol": "NEXUS_PLAN_V3",
            "task": task,
            "required_fields": [
                "goal", "assumptions", "scope", "unknowns", "invariants",
                "workstreams", "risks", "verification_matrix",
                "verification", "completion_criteria",
            ],
            "workstream_schema": {
                "id": "W01",
                "title": "short label",
                "objective": "observable objective",
                "owner": "best specialist role",
                "dependencies": ["W00"],
                "done_when": ["observable condition"],
            },
            "rules": [
                "Return exactly one JSON object and no markdown.",
                "Decompose by dependency and observable outcome, not vague phases.",
                "Keep one integration owner and assign specialist roles only where useful.",
                "List important unknowns instead of silently assuming them.",
                "Do not claim files, tests, commands, or facts that were not observed.",
                "Prefer the smallest safe plan capable of satisfying the whole task.",
                "Verification must map completion claims to observable evidence.",
                "A plan must support recovery: name platform, permission, dependency, and test risks.",
            ],
        }
        response = await self.router.complete([
            Message(
                "system",
                "You are the NEXUS decomposition unit. Build dependency-aware, evidence-oriented engineering task graphs. Return only JSON.",
            ),
            Message("user", json.dumps(prompt, ensure_ascii=False)),
        ])
        return normalise_plan(parse_json_object(response.content), task)

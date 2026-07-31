from __future__ import annotations

import json
from typing import Any

from nexus.providers.base import BaseProvider, Message, ProviderResponse


class MockProvider(BaseProvider):
    """Deterministic offline provider used to validate the full NEXUS loop.

    It intentionally performs an inspection action, a verification action when
    the task contract requires one, and only then emits a final report. This
    keeps the diagnostic route aligned with the same completion gates used by
    hosted providers instead of looping on rejected final answers.
    """

    name = "mock"

    def __init__(self, model: str = "nexus-mock") -> None:
        self.model = model

    @staticmethod
    def _json_payload(text: str) -> dict[str, Any]:
        try:
            value = json.loads(text)
        except (TypeError, json.JSONDecodeError):
            return {}
        return value if isinstance(value, dict) else {}

    @staticmethod
    def _tool_results(context: dict[str, Any]) -> list[dict[str, Any]]:
        raw = context.get("toolResults")
        if not isinstance(raw, list):
            raw = context.get("tool_results")
        return [item for item in raw if isinstance(item, dict)] if isinstance(raw, list) else []

    @staticmethod
    def _verification_required(context: dict[str, Any]) -> bool:
        contract = context.get("contract")
        return bool(contract.get("verificationRequired")) if isinstance(contract, dict) else False

    async def complete(self, messages: list[Message], *, temperature: float = 0.1) -> ProviderResponse:
        last = messages[-1].content if messages else ""
        combined = "\n".join(message.content for message in messages)

        if "NEXUS_AGENT_PROTOCOL" in combined or "NEXUS_COGNITIVE_PROTOCOL" in combined or "NEXUS_COGNITIVE_KERNEL" in combined:
            context = self._json_payload(last)
            results = self._tool_results(context)
            successful = [item for item in results if item.get("ok") is True]
            verified = any(
                item.get("name") in {
                    "git_status", "git_diff", "security_audit", "hash_file",
                    "dependency_inventory", "workspace_permissions",
                    "binary_inspect", "apk_metadata",
                }
                for item in successful
            )

            if not successful:
                content = json.dumps({
                    "summary": "Inspecting the authorised workspace",
                    "brain": {
                        "intent": "Collect real repository evidence before reporting",
                        "expected": "A workspace listing that grounds the diagnostic report",
                        "confidence": 1.0,
                    },
                    "tool": {"name": "list_directory", "arguments": {"path": "."}},
                })
            elif self._verification_required(context) and not verified:
                content = json.dumps({
                    "summary": "Verifying repository state",
                    "brain": {
                        "intent": "Satisfy the independent verification gate",
                        "expected": "Observed Git state suitable for an evidence-backed report",
                        "confidence": 1.0,
                    },
                    "tool": {"name": "workspace_permissions", "arguments": {}},
                })
            else:
                evidence = [
                    str((item.get("metadata") or {}).get("evidence_id") or item.get("name") or "tool-result")
                    for item in successful[-4:]
                ]
                content = json.dumps({
                    "final": "Mock diagnostic completed with observed workspace evidence and the required verification gate.",
                    "claims": [{
                        "claim": "The NEXUS cognitive loop executed successfully through completion.",
                        "evidence": evidence,
                    }],
                })
        elif any(token in combined for token in ("PLAN_ONLY_PROTOCOL", "NEXUS_PLAN_V2", "NEXUS_PLAN_V3")):
            prompt = self._json_payload(last)
            task = str(prompt.get("task") or "Complete the requested task")
            content = json.dumps({
                "goal": task,
                "assumptions": [],
                "scope": {"included": ["authorised workspace"], "excluded": ["external systems"]},
                "unknowns": ["Relevant repository state must be observed"],
                "invariants": ["Do not fabricate results", "Preserve unrelated behaviour"],
                "workstreams": [
                    {
                        "id": "W01",
                        "title": "Inspect workspace",
                        "objective": "Collect observed repository evidence",
                        "owner": "explorer",
                        "dependencies": [],
                        "done_when": ["A registered read tool returns workspace evidence"],
                    },
                    {
                        "id": "W02",
                        "title": "Verify and report",
                        "objective": "Satisfy required verification and produce an evidence-backed report",
                        "owner": "orchestrator",
                        "dependencies": ["W01"],
                        "done_when": ["Completion gates permit the final report"],
                    },
                ],
                "steps": ["Inspect workspace", "Verify when required", "Report evidence"],
                "risks": ["Environment differences"],
                "verification": ["Observe repository status through a registered verification tool"],
                "completion_criteria": ["The cognitive loop reaches a final evidence-backed report"],
            })
        else:
            content = f"Mock provider received: {last[:300]}"

        return ProviderResponse(content=content, model=self.model, provider=self.name)

    async def stream(self, messages: list[Message], *, temperature: float = 0.1):
        response = await self.complete(messages, temperature=temperature)
        words = response.content.split(" ")
        for index, word in enumerate(words):
            yield word + (" " if index < len(words) - 1 else "")

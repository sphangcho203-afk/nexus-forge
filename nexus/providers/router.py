from __future__ import annotations

import time

from nexus.providers.base import Message, ProviderResponse
from nexus.providers.health import ProviderHealthRegistry
from nexus.providers.registry import ProviderRegistry
from nexus.exceptions import ProviderError


class ProviderRouter:
    """Capability-neutral provider routing with circuit-broken fallback.

    Every route attempt is recorded. Failed providers enter typed health states,
    repeated transient failures open a circuit, and a single half-open probe is
    allowed after cooldown. Mission state remains outside the provider, so
    fallback never resets the workflow.
    """

    def __init__(
        self,
        registry: ProviderRegistry,
        primary: str,
        model: str,
        fallbacks: list[str] | None = None,
        health: ProviderHealthRegistry | None = None,
    ) -> None:
        self.registry = registry
        self.primary = primary
        self.model = model
        self.fallbacks = fallbacks or []
        self.health = health or ProviderHealthRegistry()

    def _candidates(self) -> list[tuple[str, str]]:
        rows: list[tuple[str, str]] = []
        for item in [f"{self.primary}:{self.model}", *self.fallbacks]:
            name, _, model = item.partition(":")
            pair = (name, model or self.model)
            if pair not in rows:
                rows.append(pair)
        return rows

    async def complete(self, messages: list[Message], *, temperature: float = 0.1) -> ProviderResponse:
        errors: list[str] = []
        attempts: list[dict[str, object]] = []
        candidates = self._candidates()
        for name, model in candidates:
            before = self.health.get(name).to_dict()
            if not self.health.begin_attempt(name):
                attempts.append({
                    "provider": name,
                    "model": model,
                    "status": "skipped",
                    "reason": f"route unavailable ({before['state']}/{before['circuit_state']})",
                })
                errors.append(f"{name}: skipped ({before['state']}/{before['circuit_state']})")
                continue
            started = time.perf_counter()
            try:
                response = await self.registry.create(name, model or None).complete(messages, temperature=temperature)
                latency_ms = (time.perf_counter() - started) * 1000
                health = self.health.success(name, capabilities={"streaming": True}, latency_ms=latency_ms)
                attempts.append({
                    "provider": name,
                    "model": model,
                    "status": "selected",
                    "latencyMs": round(latency_ms, 3),
                })
                response.raw = {
                    **dict(response.raw or {}),
                    "nexusRoute": {
                        "primary": self.primary,
                        "selected": name,
                        "fallbackUsed": name != self.primary,
                        "attempts": attempts,
                        "health": health.to_dict(),
                    },
                }
                return response
            except ProviderError as exc:
                health = self.health.failure(name, exc)
                attempts.append({
                    "provider": name,
                    "model": model,
                    "status": "failed",
                    "category": health.last_category,
                    "circuit": health.circuit_state.value,
                    "error": str(exc)[:500],
                })
                errors.append(f"{name}: {exc}")
        raise ProviderError("All providers failed: " + " | ".join(errors or ["no route available"]))

    async def stream(self, messages: list[Message], *, temperature: float = 0.1):
        errors: list[str] = []
        candidates = self._candidates()
        for name, model in candidates:
            before = self.health.get(name).to_dict()
            if not self.health.begin_attempt(name):
                errors.append(f"{name}: skipped ({before['state']}/{before['circuit_state']})")
                continue
            provider = self.registry.create(name, model or None)
            emitted = False
            started = time.perf_counter()
            try:
                async for chunk in provider.stream(messages, temperature=temperature):
                    emitted = True
                    yield chunk
                latency_ms = (time.perf_counter() - started) * 1000
                self.health.success(name, capabilities={"streaming": True}, latency_ms=latency_ms)
                return
            except ProviderError as exc:
                self.health.failure(name, exc)
                if emitted:
                    # Never splice a second provider into a partially emitted
                    # answer; that would create an incoherent response.
                    raise
                errors.append(f"{name}: {exc}")
        raise ProviderError("All providers failed: " + " | ".join(errors or ["no route available"]))

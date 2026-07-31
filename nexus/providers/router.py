from __future__ import annotations

from nexus.providers.base import Message, ProviderResponse
from nexus.providers.health import ProviderHealthRegistry
from nexus.providers.registry import ProviderRegistry
from nexus.exceptions import ProviderError


class ProviderRouter:
    """Capability-neutral provider routing with health-aware fallback.

    Provider failures update a local health record. A temporarily unavailable
    route is skipped when another candidate exists, while the final candidate is
    still attempted so a stale cooldown can never permanently brick routing.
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
        candidates = self._candidates()
        for index, (name, model) in enumerate(candidates):
            record = self.health.get(name)
            if not record.available() and index < len(candidates) - 1:
                errors.append(f"{name}: skipped ({record.state.value})")
                continue
            try:
                response = await self.registry.create(name, model or None).complete(messages, temperature=temperature)
                self.health.success(name, capabilities={"streaming": True})
                response.raw = {
                    **dict(response.raw or {}),
                    "nexusRoute": {
                        "primary": self.primary,
                        "selected": name,
                        "fallbackUsed": name != self.primary,
                        "health": self.health.get(name).to_dict(),
                    },
                }
                return response
            except ProviderError as exc:
                self.health.failure(name, exc)
                errors.append(f"{name}: {exc}")
        raise ProviderError("All providers failed: " + " | ".join(errors))

    async def stream(self, messages: list[Message], *, temperature: float = 0.1):
        errors: list[str] = []
        candidates = self._candidates()
        for index, (name, model) in enumerate(candidates):
            record = self.health.get(name)
            if not record.available() and index < len(candidates) - 1:
                errors.append(f"{name}: skipped ({record.state.value})")
                continue
            provider = self.registry.create(name, model or None)
            emitted = False
            try:
                async for chunk in provider.stream(messages, temperature=temperature):
                    emitted = True
                    yield chunk
                self.health.success(name, capabilities={"streaming": True})
                return
            except ProviderError as exc:
                self.health.failure(name, exc)
                if emitted:
                    raise
                errors.append(f"{name}: {exc}")
        raise ProviderError("All providers failed: " + " | ".join(errors))

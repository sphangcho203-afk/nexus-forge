from nexus.providers.base import BaseProvider, Message, ProviderResponse
from nexus.providers.registry import ProviderRegistry
from nexus.exceptions import ProviderError

class ProviderRouter:
    def __init__(self, registry: ProviderRegistry, primary: str, model: str, fallbacks: list[str] | None = None) -> None:
        self.registry, self.primary, self.model = registry, primary, model
        self.fallbacks = fallbacks or []

    async def complete(self, messages: list[Message], *, temperature: float = 0.1) -> ProviderResponse:
        errors=[]
        candidates=[f"{self.primary}:{self.model}",*self.fallbacks]
        for item in candidates:
            name, _, model = item.partition(":")
            try: return await self.registry.create(name, model or None).complete(messages, temperature=temperature)
            except ProviderError as exc: errors.append(f"{name}: {exc}")
        raise ProviderError("All providers failed: " + " | ".join(errors))


    async def stream(self, messages: list[Message], *, temperature: float = 0.1):
        errors=[]
        candidates=[f"{self.primary}:{self.model}",*self.fallbacks]
        for item in candidates:
            name, _, model = item.partition(":")
            provider=self.registry.create(name, model or None)
            emitted=False
            try:
                async for chunk in provider.stream(messages, temperature=temperature):
                    emitted=True
                    yield chunk
                return
            except ProviderError as exc:
                if emitted:
                    raise
                errors.append(f"{name}: {exc}")
        raise ProviderError("All providers failed: " + " | ".join(errors))

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import AsyncIterator, Any

@dataclass(slots=True)
class Message:
    role: str
    content: str

@dataclass(slots=True)
class ProviderResponse:
    content: str
    model: str
    provider: str
    usage: dict[str, int] = field(default_factory=dict)
    raw: dict[str, Any] = field(default_factory=dict)

class BaseProvider(ABC):
    name: str
    model: str

    @abstractmethod
    async def complete(self, messages: list[Message], *, temperature: float = 0.1) -> ProviderResponse: ...

    async def stream(self, messages: list[Message], *, temperature: float = 0.1) -> AsyncIterator[str]:
        response = await self.complete(messages, temperature=temperature)
        yield response.content

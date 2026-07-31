from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any
from nexus.permissions.risk import RiskLevel

@dataclass(slots=True)
class ToolResult:
    ok: bool
    output: str
    metadata: dict[str, Any] = field(default_factory=dict)

class BaseTool(ABC):
    name: str
    description: str
    risk: RiskLevel = RiskLevel.READ_ONLY
    modifies_state: bool = False
    timeout: int = 60
    @property
    def schema(self) -> dict[str, Any]: return {"type":"object","properties":{}}
    @abstractmethod
    async def run(self, **kwargs: Any) -> ToolResult: ...
    def descriptor(self) -> dict[str, Any]:
        return {"name":self.name,"description":self.description,"risk":self.risk.value,"input_schema":self.schema}

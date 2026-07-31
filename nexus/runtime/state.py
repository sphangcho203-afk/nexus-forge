from dataclasses import dataclass, field
from typing import Any
@dataclass
class AgentState:
    task: str
    iteration: int = 0
    tool_results: list[dict[str,Any]] = field(default_factory=list)
    final: str | None = None

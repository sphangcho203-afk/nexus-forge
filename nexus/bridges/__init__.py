"""External coding-agent bridge support.

NEXUS never reads or stores credentials owned by external agents.  Each bridge
uses the agent's official CLI for authentication and execution.
"""

from .manager import AgentBridgeManager
from .models import BridgeAction, BridgeResult, BridgeSpec, BridgeState

__all__ = [
    "AgentBridgeManager",
    "BridgeAction",
    "BridgeResult",
    "BridgeSpec",
    "BridgeState",
]

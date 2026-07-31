from enum import StrEnum
class RiskLevel(StrEnum):
    READ_ONLY="read_only"
    WORKSPACE_WRITE="workspace_write"
    SYSTEM_CHANGE="system_change"
    NETWORK="network"
    DESTRUCTIVE="destructive"
    SENSITIVE="sensitive"

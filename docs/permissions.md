# Permissions

NEXUS uses two independent control layers.

## Mission authorization

Large and critical tasks require an explicit operator decision before any
provider or external coding-agent bridge begins execution. The checkpoint is
never remembered for later missions.

## Tool authorization

- **Strict:** read-only tools proceed; writes, network operations, and commands ask.
- **Balanced:** read-only and network tools proceed; workspace changes ask.
- **Autonomous:** read-only, network, and workspace writes may proceed; sensitive,
  destructive, and system-level actions still require approval.

Repository grants are tool-specific. Sensitive, destructive, and system-change
approvals are never persisted.

See [`permission-intelligence-alpha27.md`](permission-intelligence-alpha27.md).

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

The mission-level `--auto-approve` option can bypass ordinary tool prompts for
workspace writes and network operations. It never bypasses the explicit approval
gate for `system_change`, `destructive`, or `sensitive` operations. In
particular, it does not make shell execution implicitly trusted.

Repository grants are tool-specific. Sensitive, destructive, and system-change
approvals are never persisted.

See [`permission-intelligence-alpha27.md`](permission-intelligence-alpha27.md).

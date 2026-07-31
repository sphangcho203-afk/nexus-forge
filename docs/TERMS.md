# NEXUS Safe-Use Agreement

Version: 2026-07

The installer or pre-interface setup flow asks for explicit acceptance before
the full-screen workspace opens. By continuing, the user confirms:

- They will use NEXUS only on repositories, systems, and accounts they own or
  are authorised to access.
- They understand NEXUS can make mistakes and will review important commands,
  diffs, permissions, and results.
- They remain responsible for deciding whether a proposed change is suitable
  for their project.
- Official account authentication stays with the official provider flow.
  NEXUS does not promise that every external service exposes OAuth, MCP, CLI, or
  API access.
- They can deny a requested operation, stop a task, change permission mode, or
  exit at any time.

NEXUS stores provider API credentials in its restricted local credential store.
Official Codex and Claude Code account sessions remain managed by those
official CLIs. `/terms` inside the workspace is informational and never an
acceptance gate.

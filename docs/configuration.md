# Configuration

NEXUS keeps global configuration under the platform path printed by `nexus config`. On Termux this is normally `~/.config/nexus/config.yaml`; project metadata lives in `.nexus/` inside the workspace.

## Credentials

The full-screen interface manages credentials with `/connect`. Keys are entered through a masked field and saved outside the repository in `~/.config/nexus/auth.json` with restrictive POSIX permissions where supported.

Environment variables remain supported for temporary or automated sessions, but they are not the primary interactive workflow.

## Interface preferences

`/theme`, `/motion`, `/layout`, and `/details` persist locally. Alpha.4 preserves these files during upgrades.

## Provider and model

Use `/provider` and `/model` to switch interactively. `/route` shows the active route and configured fallback information. Model availability is read from provider catalogues where the provider supports discovery; NEXUS does not invent authoritative model IDs.

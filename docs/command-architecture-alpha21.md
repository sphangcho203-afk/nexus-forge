# Command Architecture in alpha.21

Alpha.21 is the terminal product, not a landing page. The same repository
workspace adapts to narrow phones and wide desktop terminals while preserving
one execution contract.

## Fixed hierarchy

The first four rows always identify:

1. `NEXUS // COMMAND` and current state.
2. Repository space, branch, file count, and access mode.
3. Active engine route and session boundary.
4. `CONTEXT → PLAN → ACT → VERIFY → REPORT`.

The composer and the “NEXUS may be wrong” review reminder remain anchored at
the bottom. During work, Enter steers the current task, Tab queues a later
request, and `/btw` opens an ephemeral side question without interrupting or
saving it.

## Active task field

An active mobile task exposes these boundaries instead of leaving an empty
page:

- `SCOPE`: current repository.
- `ROUTE`: NEXUS Native, Codex, Claude Code, or configured provider.
- `AUTHORIZATION`: official provider-owned session or local credential store.
- `CHANGE POLICY`: current approval mode and repository scope.
- `CHECKPOINT`: atomic change ledger state.
- `SIDE CHANNEL`: `/btw` availability.
- `NEXT`: the next verification and reporting obligation.

The execution rail is driven by real core events. It labels Context, Plan, Act,
Verify, and Report as queued, active, or complete and attaches the latest
activity evidence to its stage.

## Account authorization

`/provider` opens `ENGINE // AUTHORIZE + ROUTE`.

- OpenAI Codex uses the installed official CLI. Browser authorization runs
  `codex login`; phone and remote terminals can use
  `codex login --device-auth`.
- Claude Code uses the installed official CLI command `claude auth login`.
- NEXUS temporarily leaves full-screen mode for the official handoff, then
  restarts the workspace and refreshes status.
- NEXUS stores the selected bridge and resumable external session identifier.
  It does not copy browser passwords or account credentials.

Missing CLIs are labeled `MISSING`; NEXUS does not imitate an authorization
flow that the provider has not published.

## Change control

Sensitive operations open a labeled decision layer with four outcomes:

- Allow once.
- Always for this repository.
- Deny.
- Deny and say why.

Remembered permission grants bind one resolved repository, tool, and risk
class. Destructive, system-wide, and sensitive decisions are never converted
into an unrestricted global grant.

## Setup boundary

The 2026-07 operator agreement is shown by the installer or pre-interface setup
flow. It is not an acceptance modal inside the full-screen workspace.
`/terms` remains an informational reference.

## Platforms

The release contains native interfaces for:

- Linux amd64 and arm64.
- Android/Termux arm64.
- macOS amd64 and arm64.
- Windows amd64 and arm64.

The POSIX and PowerShell installers stage the matching binary beside the Python
runtime and validate their exact release, protocol, command schema, and
component contract before activation.

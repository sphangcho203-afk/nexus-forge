# Agent Bridge: alpha.14

NEXUS can act as a single front door for several locally installed coding-agent CLIs while preserving each product's official account, permission, and session systems.

## Supported routes

| Route | Detection | Official account flow | Delegation | Session resume |
|---|---|---|---|---|
| NEXUS Native | built in | NEXUS provider setup | JSON-RPC core | NEXUS sessions |
| OpenAI Codex CLI | `codex` | `codex login` | `codex exec --json` | external thread ID |
| Claude Code | `claude` | `claude auth login` | print mode with `stream-json` | external session ID |
| Cursor Agent | `cursor-agent` | `cursor-agent login` | print mode with `stream-json` | external chat ID |
| Hermes Agent | `hermes` | `hermes model` or `hermes auth` | quiet one-shot chat | external session ID when emitted |
| Codex Security | web handoff | ChatGPT/Codex web | not exposed as a local CLI | managed by Codex web |

Command forms are detected before use. Unsupported actions are shown as unavailable instead of being guessed.

## User flow

```text
/hub
  → choose agent
  → inspect Missing / Sign in / Ready / Active
  → run official account flow
  → return automatically to NEXUS
  → select preferred agent
  → type tasks normally
```

The header displays `AGENT` instead of `ROUTE` whenever an external agent is selected.

## Credential boundary

NEXUS does not request, parse, copy, migrate, or persist credentials belonging to external agents. Interactive account actions leave the full-screen NEXUS interface and attach the terminal directly to the official CLI process. NEXUS stores only:

- the selected bridge identifier;
- external session identifiers required for resume;
- redacted status and version information.

The bridge session map is written with user-only permissions outside the workspace.

## Output boundary

Structured external output is normalised into:

- assistant text;
- concise tool or file activity;
- external session identifiers;
- completion, cancellation, or failure state.

Events identified as private reasoning, thinking, analysis deltas, or chain-of-thought are discarded and never rendered or saved as assistant output.

## Cancellation

Delegated tasks run in their own process group. NEXUS cancellation terminates the external process group and records a cancelled task without deleting the conversation or external account state.

## Codex Security

Codex Security is represented as an official web handoff because the current research preview connects to GitHub through Codex web. NEXUS does not pretend it is a locally invokable CLI or undocumented API. Findings can be reviewed and brought back into the normal repository workflow manually.

## Headless controls

```bash
nexus bridge list
nexus bridge use codex
nexus bridge login codex
nexus bridge open claude
nexus bridge update cursor
nexus bridge logout cursor
```

The full-screen Agent Hub remains the recommended path because it shows installation, account, version, capability, and active-route state together.

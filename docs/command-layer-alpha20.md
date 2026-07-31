# Command Layer in alpha.20

Alpha.20 keeps NEXUS a real terminal application. It does not introduce a web
dashboard, landing page, or fake connector login.

## Mobile structure

The narrow renderer uses five stable zones:

1. NEXUS identity, repository/branch, runtime state, and access mode.
2. A raw transcript with typed recovery commands.
3. A lower command layer for providers, permissions, connections, and help.
4. One composer that supports natural prompts, slash commands, `@file`, and
   `! command`.
5. A permanent reminder to review important changes.

The default palette is near-black with warm white text, violet NEXUS identity,
cyan selection, and green/amber/red reserved for real status.

## One engine command

`/provider` is the simple path:

- Codex: official Codex CLI and ChatGPT account sign-in.
- Claude Code: official Claude Code CLI and Anthropic account sign-in.
- Local model: a tested Ollama endpoint with no API key.
- API endpoint: Provider Studio for built-in or compatible API profiles.
- NEXUS mock: offline diagnostics with no account or quota.

`/providers` remains the advanced profile editor. NEXUS does not present an
account login as “connected” unless the official CLI reports a usable state.

Official references:

- Codex authentication: <https://developers.openai.com/codex/auth>
- Claude Code authentication: <https://docs.anthropic.com/en/docs/claude-code/iam>
- Ollama CLI: <https://docs.ollama.com/cli>

## Connections

`/connections` routes external tools through a provider's published OAuth, MCP,
CLI, or API flow. Codex and Claude MCP management opens their official terminal
interface. NEXUS does not scrape browser sessions, copy another CLI's stored
credentials, or fabricate a Higgsfield/speech-service login.

Codex MCP authentication reference:
<https://developers.openai.com/codex/mcp>

## Approval contract

When a native agent tool is not auto-allowed by the current permission mode,
the core emits a structured request and waits. The user can:

- Allow once.
- Always allow that tool in this exact repository.
- Deny.
- Deny and send a short correction.

Persistent grants are tool-specific and repository-specific. System changes,
destructive operations, and sensitive operations are never persisted as
“always allow” grants.

## Termux font

JetBrains Mono Medium is bundled under the SIL Open Font License. NEXUS does not
replace a user's Termux font automatically.

```bash
nexus font status
nexus font install
nexus font restore
```

Install preserves an existing `~/.termux/font.ttf` as
`font.ttf.nexus-backup`. Restore puts that font back.

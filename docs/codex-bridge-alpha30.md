# Codex bridge transport — Alpha.30

## Physical-device failure

During the Alpha.29 Termux pass, an official Codex CLI child process printed:

```text
Reading additional input from stdin...
```

and then failed without starting the mission. The NEXUS subprocess had supplied a positional prompt while also attaching non-interactive stdin. Codex can interpret non-TTY stdin as additional prompt context and wait for EOF.

## Alpha.30 contract

NEXUS now uses one unambiguous transport for Codex:

```text
codex exec --json --skip-git-repo-check -
```

For resumed work:

```text
codex exec --json --skip-git-repo-check resume SESSION_ID -
```

The governed prompt is written to a dedicated stdin pipe, the pipe is closed immediately, and JSONL output is then consumed. This keeps the prompt out of process arguments and guarantees EOF through Termux/proot wrappers.

## Boundaries

- Official Codex authentication remains owned by Codex CLI.
- NEXUS does not copy browser credentials or account cookies.
- Provider quota and network failures remain external conditions and are surfaced as mission failures or recovery routes.
- Alpha.30 changes prompt transport only; it does not bypass Codex permissions, sandboxing, account limits, or provider policy.

# v0.4 Reuse / Replace Decision

| Area | Decision | Reason |
|---|---|---|
| Provider adapters | Reuse | Already streams and handles multiple APIs |
| Tool registry and permissions | Reuse | Existing workspace and destructive-command controls |
| Sessions and memory | Reuse, then migrate to events | Working persistence foundation |
| Headless Typer CLI | Reuse | Automation compatibility |
| prompt-toolkit TUI | Fallback only | Replaced by Go FORGE UI |
| Shell-export credential UX | Replace | In-app vault remains planned |
| Giant traceback display | Replace | Structured protocol errors |
| Direct UI/provider coupling | Delete | Core events now drive presentation |

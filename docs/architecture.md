# Architecture

NEXUS v0.5 uses two cooperating processes:

1. **`nexus-ui`**: native Go terminal renderer, raw Termux keyboard parser, FORGE layouts, command grid, overlays, message cards, operation log, themes, motion, and recovery decks.
2. **`nexus-core`**: Python JSON-RPC server, provider adapters, orchestration, planning, tools, permissions, sessions, memory, indexing, diagnostics, and defensive local security modules.

Communication is newline-delimited JSON-RPC 2.0 over stdio. The core emits structured lifecycle events; the UI renders those events instead of fabricating progress.

See `architecture-v0.5.md` and `protocol-v0.5.md` for the detailed execution and protocol model.

# NEXUS v0.5 FORGE Architecture

## Processes

- `nexus-ui`: native Go terminal renderer, keyboard parser, overlays, command matrix, activity presentation, themes, motion, and local visual state.
- `nexus-core`: Python JSON-RPC server, providers, orchestration, permissions, tools, sessions, memory, and indexing.

## Agent path

1. UI immediately renders the submitted user message.
2. Core accepts an agent task and emits `agent.started`.
3. Orchestrator maps repository context.
4. Planner creates a structured plan.
5. Specialist profile and provider choose bounded tool actions.
6. Tool results become structured events.
7. Any workspace modification requires subsequent evidence before finalisation.
8. Core emits a final report and `task.completed`.

## Safety boundary

The security agent is defensive. Local security tools do not attack remote systems. Shell execution requires policy authorisation and a deny-first UI confirmation.

## Renderer

The current renderer uses the Go standard library because external module downloads were unavailable. The protocol and model are independent of the renderer, so a future Bubble Tea implementation can replace presentation without rewriting the Python core.

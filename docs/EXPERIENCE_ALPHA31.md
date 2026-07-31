# Alpha.31 — Living Control Surface

Alpha.31 converts NEXUS from a static terminal dashboard into a stateful engineering experience. The design borrows proven interaction principles from mature coding agents without copying their branding or visual identity.

## Experience principles

1. **Home is not a blank transcript.** Before the first command, NEXUS presents the Operator Core, route, workspace, control mode, recent missions, and clear starting actions.
2. **Work appears as a timeline.** Requests, reasoning, todos, tools, observations, verification, and recovery use bullets and subordinate evidence rather than repeated rectangular cards.
3. **Motion communicates state.** Spinners and pulses appear only for active work. Completed work becomes a check, blocked work becomes a clear recovery state, and idle surfaces remain calm.
4. **Time is live.** Native mobile, native desktop, and the Python recovery surface refresh seconds continuously.
5. **Permission is a decision surface.** Mission and tool approvals show scope, risk, guarantees, and reversible choices. Approval never silently expands.
6. **Failure retains dignity.** Unexpected native exits restore terminal state and open a supervised recovery surface with the same workspace and persisted NEXUS data.
7. **Identity is functional.** The Operator Core appears in the terminal home and repository assets as a recognizable system presence, not decoration pasted over a generic UI.

## Terminal states

### Mission Home

- Operator Core sticker
- active route and model
- workspace and control mode
- recent missions when present
- launch suggestions and command hints

### Active mission

- live phase narrative
- update-todos block
- active focus, proof, and control summary
- semantic live work log
- steerable command deck

### Completed mission

- final response
- verification/evidence acknowledgement
- persisted mission history
- next-command readiness

### Recovery

- failure classification
- preserved mission state
- concrete recovery commands
- automatic Python recovery surface if the native process exits unexpectedly

## Native process supervision

The Python entrypoint now supervises the Go control surface instead of replacing itself with `execve`. A normal native exit remains final. A version mismatch remains blocked. An unexpected exit restores terminal mode, records a fallback marker, and opens the Python recovery interface.

The Go protocol client also separates process completion from event-stream closure. The reader owns event-channel closure, process waiting owns core termination, and all close operations are idempotent. This removes a class of shutdown races around concurrent event delivery.

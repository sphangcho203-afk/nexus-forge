# Interaction Contract in alpha.12

Alpha.12 defines one user-facing contract across the native interface and Python core.

## Turn lifecycle

1. The interface records `YOU · SENT` immediately.
2. If another turn is active, the request becomes `QUEUED` and retains its requested mode and specialist.
3. The core classifies auto-routed turns.
4. Chat and explanatory requests use the direct multi-turn provider path.
5. Engineering requests use the orchestrator, tools, evidence ledger, and verification gate.
6. Completion, cancellation, typed failure, or provider recovery becomes a visible terminal state.
7. The next queued turn begins only through the same contract.

## Conversation persistence

Only user messages and assistant answers enter conversational history. Tool calls, plans, lifecycle events, diagnostics, and internal model actions remain in the evidence/session ledger but never masquerade as dialogue.

Provider context is bounded to the most recent useful messages. Session resume and fork can restore up to 200 recent conversational messages independently of the smaller provider context budget.

## Input grammar

- `/` opens commands.
- `@` indexes the authorised workspace and opens a file picker.
- `!` opens an approval flow for a local shell command.
- `Enter` submits or queues.
- `Esc` restores the last prompt when the composer is empty.
- `Ctrl+C` cancels active work or exits while idle.

## Failure contract

- Provider failures offer provider/model/retry recovery.
- Workspace path failures explain the workspace boundary.
- Session failures route to sessions or repair.
- Input failures ask for a corrected request.
- Tool failures retain evidence and offer retry or inspection.
- Internal core failures produce redacted diagnostics and point to support tooling.

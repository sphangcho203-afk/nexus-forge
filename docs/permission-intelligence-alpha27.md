# Permission Intelligence — Alpha.27

Alpha.27 separates **mission authorization** from **tool authorization**.

## Why two gates exist

Approving a large mission answers one question:

> May NEXUS begin planning and executing this mission?

It does not answer:

> May every possible command or workspace mutation run without review?

Tool permissions remain active after mission approval. This prevents one broad
approval from becoming a blank cheque.

## Mission checkpoint

Before provider execution, NEXUS deterministically assesses:

- task kind and complexity;
- broad repository or cross-system scope;
- high-impact architecture, release, security, and integration work;
- multi-step workspace-changing intent;
- critical operations such as production deployment or system-wide changes;
- the need for post-change verification.

Large and critical missions always pause. The provider cannot bypass this gate,
and remembered tool grants do not satisfy it.

The operator sees:

- requested outcome;
- mission size and risk;
- expected change surface;
- reasons the checkpoint triggered;
- likely actions;
- safeguards that remain active.

## Decisions

### Approve mission

Runs the mission under the configured permission mode. Strict, Balanced, and
Autonomous still control individual tools.

### Approve with strict controls

Runs this mission under Strict mode without changing the user's global default.
Every write, network action, and command requires a separate approval.

### Deny and revise

Cancels the mission before provider execution. Mission state and the denial are
recorded in the canonical event ledger, while the workspace remains unchanged.

## Headless operation

`nexus run` requires an interactive confirmation for large missions. In
non-interactive automation, the caller must provide `--auto-approve`; that flag
is treated as the explicit mission authorization. Tool behavior then follows the
configured permission mode.

## Invariants

1. Large mission approval is never persisted across missions.
2. Provider output cannot downgrade mission size or skip authorization.
3. Tool-level permission checks remain active after mission approval.
4. Denial occurs before provider execution.
5. Strict mission approval is mission-scoped and does not mutate global config.
6. Mission approval events are stored in the hash-chained mission ledger.

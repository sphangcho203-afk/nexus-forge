# NEXUS FORGE 0.5.0-alpha.26 — Canonical Mission Runtime

Alpha.26 is the first implementation release of the NEXUS 1.0 foundation reset.
It replaces fragmented runtime interpretation with one durable, replayable
mission state.

## Added

- Append-only JSONL mission ledgers.
- SHA-256 event hash chaining and strict sequence validation.
- Deterministic `MissionState` reducer and replay.
- Mission lifecycle, phase, provider health, focus, work graph, tool, evidence,
  permission, recovery, and report state.
- `mission.list`, `mission.get`, and `mission.events` RPC methods.
- `mission.state` snapshots after persisted runtime events.
- Compact native snapshots that expose current mission state without
  rebroadcasting the complete activity, evidence, and tool history.
- Native Mission surface showing mission ID, status, progress, provider health,
  focus, work item, and ledger revision.
- Mission restart, replay, tamper, quota, and permission regressions.

## Changed

- Protocol version: `0.8`.
- Component contract: `nexus-component-contract-v3`.
- The mobile masthead is now `NEXUS // MISSION` rather than a generic command
  shell label.
- Active mission rendering is driven by canonical core state.
- Cognitive events now include work-graph snapshots required by mission replay.
- Provider token-stream fragments remain live UI events but are excluded from
  the durable mission ledger.

## Reliability boundary

The ledger validates stored state, but Alpha.26 does not yet implement the full
NEXUS 1.0 branching workflow engine or multi-agent write locking. Those remain
tracked architecture epics.

## Verification

The release is accepted only after:

- the complete Python suite passes;
- the complete Go suite passes;
- Go race and vet checks pass;
- mission replay and tamper tests pass;
- packaged wheel and ZIP installation succeed;
- Linux native protocol smoke succeeds;
- Android ARM64 and all desktop binaries are rebuilt from the same source.

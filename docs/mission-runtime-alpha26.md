# Alpha.26 Canonical Mission Runtime

## Purpose

Alpha.26 begins the NEXUS 1.0 foundation reset. Earlier releases emitted useful
runtime events, but the interface, provider layer, session history, and
cognitive loop could each interpret those events differently. Alpha.26 creates
one canonical mission model.

A mission is now an append-only stream of versioned events. The current state is
always produced by replaying those events through a deterministic reducer.

```text
REQUEST
  → mission.created
  → contract.created
  → plan.created
  → brain.focus
  → tool.started / tool.completed
  → verification.completed
  → report.ready
  → task.completed

               deterministic reducer
                         ↓
                  canonical MissionState
                         ↓
     native UI · provider context · recovery · reports
```

## Event ledger

Each mission event stores:

- mission ID and monotonic sequence number;
- event type and structured data;
- UTC timestamp;
- previous event hash;
- event SHA-256 hash;
- event and schema versions.

The ledger is written as private JSON Lines under the NEXUS data directory.
Every append is flushed and synced before the in-memory state advances.
Replaying validates the complete sequence and hash chain. Modified, missing, or
reordered events are rejected rather than silently accepted.

## Canonical state

`MissionState` owns:

- lifecycle status and current phase;
- provider, model, provider health, and specialist;
- task contract, plan, and work graph;
- progress, focus, and active action;
- tool runs and evidence;
- permission blockers;
- provider and execution blockers;
- recovery state;
- final report;
- ledger revision and last hash.

The state is provider-independent. Changing from one model or provider to
another does not replace the mission or discard its evidence.

## Native interface contract

The core emits a `mission.state` snapshot after each persisted mission event.
The Go interface uses that snapshot to render mission status, progress, focus,
provider health, and ledger revision. It no longer needs to infer the mission
from a collection of unrelated display strings.

The native snapshot is an operational projection, not a copy of the complete
ledger. Historical activity, evidence bodies, tool logs, and event hashes stay
available through mission RPC without being rebroadcast after every update.
Streaming `model.delta` fragments remain live interface events and are not
stored as durable mission events.

## RPC

Alpha.26 adds:

- `mission.list`
- `mission.get`
- `mission.events`

These methods expose summaries, canonical state, and the validated event stream.

## Current boundary

Alpha.26 is the foundation slice, not the complete NEXUS 1.0 workflow engine.
The existing Cognitive Core v3 still proposes and evaluates actions. Future
releases will move task contracts, strategy profiles, agent teams, branching,
retries, and compensation fully onto the canonical mission runtime.

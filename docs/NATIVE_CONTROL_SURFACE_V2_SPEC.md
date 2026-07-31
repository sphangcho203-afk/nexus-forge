# Native Control Surface v2 — Product and Interaction Specification

## 1. Purpose

The NEXUS interface must behave like an engineering control system, not a chat transcript with decorative rails.

The interface has four jobs:

1. make the current mission understandable;
2. make the next action controllable;
3. make evidence and changes inspectable;
4. make failures recoverable without leaving NEXUS.

Every screen must work on narrow Termux displays and scale into a richer desktop layout without changing the underlying workflow.

---

## 2. Information architecture

### Primary views

The permanent product navigation contains:

- **Mission** — conversation, current focus, outcome, blockers, and next action.
- **Plan** — dependency-aware work graph and progress.
- **Agents** — active specialists, assignments, handoffs, and status.
- **Changes** — files, diffs, checkpoints, and rollback.
- **Evidence** — observations, tests, citations, and proof obligations.
- **Activity** — structured event timeline and tool runs.
- **Providers** — provider catalogue, health, models, authentication, and routing.
- **Memory** — project index, saved procedures, and editable memories.
- **Settings** — control mode, permissions, appearance, budgets, and platform options.

On narrow terminals these views are opened through the command deck or a compact tab switcher. On wide terminals they may remain visible as a side navigation.

### Global surfaces

- Command palette
- Context attachment picker
- Approval panel
- Provider recovery panel
- Error and incident panel
- Quick switcher
- Help and keyboard reference
- First-run initialization

---

## 3. Mission screen

### Header

The header displays only durable, useful state:

- NEXUS release;
- active engine and model;
- provider health;
- workspace and branch;
- control mode;
- mission elapsed time;
- connection state.

Do not show invented token counters or unsupported telemetry.

### Phase rail

The phase rail reflects the actual cognitive pipeline:

`INTAKE · CONTRACT · MODEL · PLAN · ACT · VERIFY · REFLECT · REPORT`

Only the current phase is emphasized. Completed phases remain visible but quiet. Recovery appears as a temporary branch rather than replacing the entire phase history.

### Mission card

The mission card contains:

- objective;
- requested deliverables;
- current focus;
- progress summary;
- blockers;
- acceptance criteria status;
- latest verified evidence.

The card collapses on tiny screens.

### Conversation and events

Human-facing conversation remains readable. Internal events are summarized into labelled cards:

- Plan
- Agent assignment
- Tool action
- Change
- Verification
- Recovery
- Decision required
- Final report

Raw JSON, traces, and provider chatter belong in diagnostics, not the main conversation.

### Composer

The composer supports:

- ordinary steering text;
- `/` command palette;
- `@` context attachment;
- approved `!` shell execution;
- Tab to queue;
- Enter to steer;
- Esc to cancel or back out;
- explicit send, queue, and interrupt states.

The interface must clearly distinguish editing the current task from submitting a new mission.

---

## 4. Plan view

The Plan view is a work graph, not a static checklist.

Each work item displays:

- stable ID and title;
- state: queued, ready, active, blocked, verifying, completed, failed, waived;
- dependencies;
- assigned agent;
- risk;
- expected deliverable;
- proof obligation status;
- retry and recovery count.

### Narrow layout

Show one focused work item with compact predecessor/successor indicators and an ordered list of remaining nodes.

### Wide layout

Show a graph or grouped columns:

- Ready
- Active
- Blocked
- Verify
- Done

The user can inspect, pause, reprioritize, waive, split, or reassign work items according to control policy.

---

## 5. Agents view

Agents are displayed as workers with assignments, not personalities performing theatre.

Each agent card contains:

- role;
- current work item;
- provider/model;
- context budget;
- tools granted;
- status;
- evidence produced;
- last handoff;
- blockers;
- stop or reassign action.

The orchestrator is shown separately from specialists.

Parallel work must display write-scope conflicts before execution.

---

## 6. Changes view

The Changes view owns all workspace mutations.

It includes:

- files added, modified, deleted, or renamed;
- diff summary;
- unverified-change indicator;
- checkpoint history;
- restore and rollback actions;
- tests associated with each change set;
- agent and tool responsible;
- approval status.

A change cannot appear as verified if a later mutation invalidated its evidence.

---

## 7. Evidence view

Evidence is grouped by proof obligation.

Examples:

- test results;
- build results;
- lint/static analysis;
- direct file observations;
- provider/authentication status;
- artifact hashes;
- research citations;
- screenshots or device checks;
- operator confirmation.

Each record displays provenance, freshness, verification status, and the claim it supports.

---

## 8. Provider Control v2

Provider Control is a full subsystem.

### Provider states

- Unconfigured
- Ready
- Active
- Degraded
- Authentication required
- Quota limited
- Offline
- Quarantined
- Unsupported on platform

### Provider card

Displays:

- name and protocol;
- authentication method;
- health;
- active model;
- capabilities;
- context size when known;
- quota/reset telemetry when exposed;
- last successful test;
- fallback priority;
- edit, test, activate, disable, quarantine, delete, or repair actions.

### Add-provider flow

1. Choose provider type.
2. Explain required fields before asking for secrets.
3. Configure endpoint and protocol.
4. Add credential through a secure field.
5. Discover or enter model.
6. Run a live test.
7. Review capabilities.
8. Activate or save as fallback.

A failed test never saves the provider as active.

### Failure recovery

When the active provider fails, the user receives a branded recovery panel:

- Retry
- Repair authentication
- Switch model
- Switch provider
- Continue offline
- Stop safely

The current mission remains intact.

---

## 9. First-run initialization

The initialization flow uses the real interface and never requires typed magic words.

Stages:

1. Welcome and system purpose.
2. Workspace selection.
3. Safe-use and authorization boundaries.
4. Control mode.
5. Engine path.
6. Environment verification.
7. Optional provider connection.
8. Ready screen with a real sample mission.

Every stage supports Back, Skip where safe, and Resume after interruption.

---

## 10. Responsive layouts

### Tiny: under 48 columns

- no permanent sidebars;
- single focused panel;
- short labels;
- command palette navigation;
- no clipped tables;
- horizontal scrolling prohibited in primary flows.

### Mobile: 48–90 columns

- compact header;
- phase rail;
- one main panel and one contextual drawer;
- bottom composer;
- list-based plan and evidence views.

### Desktop: over 90 columns

- side navigation;
- main mission area;
- contextual right rail for plan, agents, or evidence;
- optional split diff and activity views.

The same state and commands power every layout.

---

## 11. Visual system

### Identity

- Forge Black background
- Graphite surfaces
- Nexus Violet primary accent
- Signal Cyan information and active routing
- Verified Green evidence and completion
- Warning Amber degraded state
- Incident Red critical failure

Color must never be the only status indicator.

### Typography

- terminal-safe monospace for system data, commands, diffs, and evidence;
- restrained display treatment for the NEXUS mark and major product headings;
- no decorative font that harms code readability.

### Motion

Motion reflects state transitions only:

- provider connecting;
- agent active;
- tool running;
- verification pending;
- recovery in progress.

Idle screens remain still.

---

## 12. State catalogue

Every major surface must define:

- empty;
- loading;
- ready;
- active;
- success;
- degraded;
- blocked;
- permission required;
- authentication required;
- quota limited;
- offline;
- error;
- recovery;
- cancelled;
- resumed.

No generic “Something went wrong” where a classified failure exists.

---

## 13. Command deck

Commands are generated from the command contract and sorted A–Z.

Every command entry includes:

- command;
- arguments;
- one-line purpose;
- availability conditions;
- permission impact;
- keyboard equivalent when present.

The palette hides unsupported platform actions and explains disabled actions.

---

## 14. Interaction quality gates

A screen is complete only when:

- it works on tiny, mobile, and desktop fixtures;
- keyboard navigation is complete;
- focus order is deterministic;
- Esc behaviour is defined;
- loading, error, and recovery states exist;
- no raw provider or Python traceback leaks into the main interface;
- all visible actions have handlers;
- golden render tests exist;
- an end-to-end interaction test reaches the expected state.

---

## 15. Alpha.26 acceptance gates

Native Control Surface v2 foundation is ready when:

- `MissionState` is the only source of mission rendering;
- Mission, Plan, Providers, Evidence, Activity, and Settings routes exist;
- command lists are contract-generated and alphabetized;
- provider failures never trap navigation;
- no raw setup or credential prompt appears outside the interface;
- narrow Termux fixtures contain no clipped critical action;
- every advertised command has a native handler;
- golden fixtures cover at least first run, idle, active task, approval, provider failure, recovery, and final report;
- packaged Android ARM64 build passes a physical-device flow.

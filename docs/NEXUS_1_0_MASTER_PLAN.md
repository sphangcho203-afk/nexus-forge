# NEXUS FORGE 1.0 — Master Architecture and Product Plan

**Status:** design baseline  
**Branch:** `architecture/nexus-1.0-blueprint`  
**Purpose:** stop feature-by-feature drift and define the system NEXUS is becoming.

---

## 1. Product thesis

NEXUS FORGE is a provider-independent engineering operating system for the terminal.

A model is not the product. A provider is not the product. A chat window is not the product.

NEXUS is the governed runtime around models and tools:

- it converts a request into an explicit contract;
- builds and maintains a dependency-aware work graph;
- selects an execution strategy;
- delegates work to specialist agents when useful;
- executes typed tools through permissions and checkpoints;
- collects evidence instead of trusting persuasive prose;
- verifies changes independently;
- detects stalled loops and materially replans;
- survives provider failure, quota exhaustion, process crashes, and interrupted sessions;
- reports exactly what changed, what was verified, and what remains uncertain.

The long-term promise is simple:

> **Models propose. NEXUS governs. Tools execute. Evidence decides.**

---

## 2. What NEXUS 1.0 must feel like

A user should never have to understand internal package wiring, provider quirks, or hidden state to use the system.

### First launch

1. NEXUS opens inside its branded native interface.
2. The user chooses a workspace or creates one.
3. The user selects a control mode: Strict, Balanced, or Autonomous.
4. The user selects an engine path: Offline, API Provider, or Coding-Agent CLI.
5. NEXUS verifies the environment and explains any blocker in plain language.
6. The user lands in Mission Control with a working system, not a half-configured shell.

### Starting a task

1. The user describes the outcome.
2. NEXUS clarifies only what is genuinely unresolved.
3. NEXUS displays a compact task contract and proposed work graph.
4. The user approves or edits the plan when the control mode requires it.
5. NEXUS executes while continuously showing focus, progress, agents, tools, evidence, and risk.
6. NEXUS stops only after completion gates are satisfied or a real blocker is reached.

### During failure

A failed provider, tool, test, or permission must never trap the interface.

NEXUS classifies the failure, preserves work, chooses a recovery path, and offers clear actions:

- retry with changed parameters;
- switch provider;
- switch to offline mode;
- continue with another specialist;
- restore a checkpoint;
- ask the operator for a missing decision;
- stop safely with a complete incident report.

---

## 3. Non-negotiable principles

### 3.1 Provider independence

All providers receive the same task-state contract. Provider-specific features are adapters, not architecture.

### 3.2 Explicit state

Mission, plan, focus, evidence, permissions, provider health, and completion status must exist as typed state, not inferred from chat text.

### 3.3 Evidence before completion

A model saying “done” is a claim. NEXUS completion requires proof obligations appropriate to the task.

### 3.4 No decorative features

Every advertised command, button, panel, and shortcut must have a real handler and a regression test. Otherwise it remains hidden.

### 3.5 Safe autonomy

Autonomy means less interruption, not removal of boundaries. Workspace scope, secrets, network access, destructive operations, and external side effects remain capability controlled.

### 3.6 Local-first durability

Sessions, plans, evidence, checkpoints, provider configuration, and memory must survive provider changes and restarts.

### 3.7 Progressive disclosure

The default interface remains calm and readable. Detailed traces, agent internals, and diagnostics are available when requested, not dumped into every conversation.

### 3.8 Honest alpha behaviour

Unsupported capability must be labelled unsupported. NEXUS must never simulate success, invent telemetry, or claim verification it did not perform.

---

## 4. Target system architecture

NEXUS 1.0 is divided into ten explicit layers.

### Layer 1 — Native Control Surface

The Go interface owns:

- first-run setup;
- Mission Control;
- provider and agent routing;
- plan and work-graph views;
- approvals and permission changes;
- diff and evidence inspection;
- recovery, checkpoints, and session navigation;
- responsive Termux, desktop, and tiny-terminal layouts.

### Layer 2 — Mission Runtime

The mission runtime owns one durable engineering task:

- request and task contract;
- current phase;
- work graph;
- active focus;
- assigned agents;
- budgets and deadlines;
- observations and evidence;
- changed-resource ledger;
- risks, blockers, and recovery state;
- final report.

### Layer 3 — Cognitive Kernel v4

The kernel performs:

`INTAKE → CONTRACT → MODEL → PLAN → DECIDE → CRITIC → ACT → OBSERVE → VERIFY → REFLECT → RECOVER → REPORT`

It supports fast, standard, and deep execution profiles without changing the underlying state contract.

### Layer 4 — Workflow and Loop Engine

The loop engine executes the work graph with:

- dependencies;
- branches;
- retries;
- compensation actions;
- checkpoints;
- parallel-safe work;
- no-progress detection;
- cycle and token budgets;
- completion gates;
- resumable event sourcing.

### Layer 5 — Agent Team Runtime

Agents are capability-bearing workers, not renamed prompts.

Each agent manifest defines:

- mission;
- responsibilities and exclusions;
- preferred tools;
- required evidence;
- context budget;
- concurrency rules;
- handoff contract;
- deliverable schema;
- trust and permission level.

### Layer 6 — Tool and Skill Fabric

All tools use typed schemas and return structured observations.

Tool classes include:

- repository and file operations;
- search and code intelligence;
- Git and change management;
- shell and process execution;
- tests, build, lint, and static analysis;
- HTTP and documentation research;
- archives and packaging;
- device and platform diagnostics;
- defensive security analysis;
- user-installed skills and MCP-compatible integrations.

### Layer 7 — Context and Memory System

Five memory classes remain separate:

1. **Working memory** — current mission state and recent observations.
2. **Episodic memory** — previous missions, decisions, failures, and outcomes.
3. **Semantic memory** — indexed project facts and documentation.
4. **Procedural memory** — validated workflows, commands, and recovery playbooks.
5. **User/project preferences** — explicit persistent choices with editable provenance.

Retrieval must be scoped, cited, deduplicated, and bounded.

### Layer 8 — Provider Mesh

The provider mesh normalizes:

- API providers;
- official coding-agent CLIs;
- local runtimes;
- offline mock and deterministic test engines.

Every adapter exposes capabilities, limits, context size, tool support, authentication state, health, and quota signals when available.

### Layer 9 — Security and Control Plane

The control plane owns:

- scoped capabilities;
- approval policies;
- credential isolation;
- secret redaction;
- network policy;
- workspace boundaries;
- destructive-action gates;
- checkpoint and rollback policy;
- audit events;
- quarantine and repair.

### Layer 10 — Observability and Evaluation

NEXUS must measure its own performance through:

- structured event traces;
- task outcome metrics;
- tool success and failure rates;
- provider latency and reliability;
- loop efficiency;
- repeated-action and no-progress incidents;
- evidence quality;
- regression suites and benchmark missions.

---

## 5. Major workstreams

### Workstream A — Native Control Surface v2

Replace the current conversation-centric screen with a real mission-oriented control surface.

Deliverables:

- stable screen architecture;
- responsive mobile and desktop layouts;
- Mission, Plan, Agents, Changes, Evidence, Activity, Providers, Memory, and Settings views;
- generated A–Z command deck;
- universal command palette;
- consistent empty, loading, success, degraded, blocked, and recovery states;
- no raw configuration prompts outside a branded modal or panel;
- screenshot and golden-render tests for every major state.

### Workstream B — Cognitive Kernel v4

Deliverables:

- typed task contract;
- world-state model;
- strategy selection;
- plan compiler;
- action critic;
- proof-obligation registry;
- confidence calibration;
- reflection and recovery policy;
- bounded learning from completed missions.

### Workstream C — Durable Workflow Engine

Deliverables:

- event-sourced mission ledger;
- resumable work graph;
- dependency and branch handling;
- transactional tool execution;
- idempotency keys;
- timeout and cancellation semantics;
- checkpoint-aware rollback;
- parallel execution where safe.

### Workstream D — Agent Teams

Deliverables:

- agent manifest schema;
- orchestrator and specialist selection;
- shared evidence board;
- agent mailboxes and handoff messages;
- conflict resolution;
- concurrency budget;
- operator-visible agent activity;
- deterministic mock team for testing.

### Workstream E — Provider Mesh v2

Deliverables:

- one provider capability contract;
- health-state machine;
- test-before-activate flow;
- quarantine and automatic fallback;
- model catalogue normalization;
- quota and reset telemetry when providers expose it;
- external CLI bridge reliability;
- provider switching without mission loss.

### Workstream F — Tool and Skill SDK

Deliverables:

- versioned tool schema;
- skill manifest format;
- isolated execution boundary;
- permission declaration;
- test harness;
- discovery and installation flow;
- MCP bridge support;
- community skill registry design.

### Workstream G — Memory and Project Intelligence

Deliverables:

- local project index;
- incremental ingestion;
- scoped retrieval;
- source citations;
- memory write policies;
- user-editable memory;
- expiration and compaction;
- migration and corruption recovery.

### Workstream H — Reliability, Evals, and Release Engineering

Deliverables:

- benchmark mission suite;
- deterministic provider simulator;
- fault injection;
- upgrade and rollback tests;
- physical-device matrix;
- signed checksums and provenance;
- CI for Python, Go, installers, and packaged archives;
- release channels: nightly, alpha, beta, stable.

### Workstream I — Public Product and Ecosystem

Deliverables:

- installation documentation verified on clean devices;
- screenshots and demos based on real builds;
- issue and pull-request templates;
- contribution paths for providers, tools, agents, and UI;
- landing page;
- release notes and migration guides;
- community governance.

---

## 6. Release sequence

### Alpha.26 — Foundation reset

Goal: create one source of truth for interface state and mission state.

Required outcomes:

- `MissionState` schema becomes the canonical runtime contract;
- native UI renders from mission events rather than ad-hoc strings;
- command registry is generated from the core contract;
- provider health uses an explicit state machine;
- all existing visible screens receive defined empty/error/recovery states;
- current alpha features are hidden if not operational;
- golden tests cover Termux narrow, standard mobile, and desktop layouts.

### Alpha.27 — Cognitive Kernel v4

Goal: replace prompt-driven orchestration with a typed cognitive pipeline.

Required outcomes:

- task contracts;
- world model;
- strategy profiles;
- plan compiler;
- proof obligations;
- calibrated completion;
- stronger no-progress recovery.

### Alpha.28 — Workflow engine and agent teams

Goal: durable, resumable, multi-agent execution.

Required outcomes:

- event-sourced work graph;
- safe parallel branches;
- agent manifests and handoffs;
- shared evidence board;
- crash-safe resume.

### Alpha.29 — Memory and skill platform

Goal: project intelligence and extensibility.

Required outcomes:

- scoped local index;
- cited retrieval;
- procedural memory;
- skill SDK and discovery;
- MCP-compatible integrations.

### Beta.1 — Public usability

Goal: a stranger can install and finish a useful task without developer assistance.

Required outcomes:

- verified installers;
- polished onboarding;
- stable provider control;
- complete error and recovery flows;
- benchmark results;
- public documentation and demos.

### 1.0

Goal: stable mission contracts, upgrade compatibility, and documented extension APIs.

---

## 7. Alpha.26 implementation order

1. Define canonical mission, provider, agent, tool, and evidence event schemas.
2. Add schema versioning and migrations.
3. Build an event reducer that produces `MissionState` deterministically.
4. Replace ad-hoc UI state with reducer output.
5. Build the new screen router and responsive layout system.
6. Implement Provider Health state machine and recovery actions.
7. Generate command lists from the command contract.
8. Add golden render fixtures for every major screen and failure state.
9. Add end-to-end Termux flows: first run, provider failure, task start, approval, recovery, report.
10. Remove or hide every feature without a passing interaction test.

---

## 8. Definition of done

A NEXUS feature is done only when:

- the behaviour has a typed contract;
- the native interface exposes a complete flow;
- narrow and desktop layouts work;
- failure and recovery states exist;
- permissions and security implications are defined;
- the behaviour survives restart where appropriate;
- tests cover success, failure, cancellation, and upgrade;
- documentation states real limitations;
- no placeholder telemetry or decorative controls remain.

A release is done only when the packaged archive, not merely the source tree, passes installation and mission smoke tests.

---

## 9. Success metrics

NEXUS 1.0 should be evaluated on outcomes, not feature count.

Primary metrics:

- task completion rate;
- verified completion rate;
- false-completion rate;
- recovery success rate;
- repeated-action incidents;
- median operator interruptions per task;
- provider-switch survival rate;
- crash-resume success rate;
- installation success on clean systems;
- time from request to first useful action;
- percentage of visible controls with interaction coverage.

---

## 10. Product boundaries

NEXUS aims to be an all-round engineering agent, not an unrestricted machine.

It should support software engineering, research, documentation, analysis, automation, project operations, local file work, and user-installed skills. It must still respect authorization, workspace boundaries, credentials, provider policies, and explicit capability permissions.

“General purpose” means extensible architecture and broad competence. It does not mean silent access to everything on a device or bypassing external systems.

---

## 11. Immediate decision

No new unrelated feature enters `main` until it maps to one of the workstreams above and states its acceptance gates.

The next engineering release is **Alpha.26: Foundation Reset**.

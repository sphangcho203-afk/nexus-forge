# Cognitive Kernel v4 — Technical Specification

## 1. Purpose

Cognitive Kernel v4 turns NEXUS from a provider-driven agent loop into a deterministic mission runtime that uses models as reasoning engines.

The kernel must remain useful when:

- the active provider changes;
- a provider reaches quota;
- a provider returns malformed output;
- an agent process crashes;
- a tool fails midway;
- the terminal disconnects;
- the mission resumes hours later;
- different models handle different parts of the same task.

The kernel therefore owns state, policy, evidence, recovery, and completion. Providers supply candidate reasoning and actions.

---

## 2. Canonical cognitive cycle

```text
INTAKE
  → CONTRACT
  → MODEL
  → PLAN
  → SELECT
  → CRITIC
  → ACT
  → OBSERVE
  → VERIFY
  → REFLECT
  → RECOVER
  → REPORT
```

### INTAKE

Normalize the user request, attached context, workspace, provider capabilities, permissions, and environmental constraints.

### CONTRACT

Produce a typed `TaskContract` containing:

- objective;
- requested deliverables;
- constraints;
- exclusions;
- acceptance criteria;
- proof obligations;
- operator decisions still required;
- risk classification.

### MODEL

Build a bounded `WorldModel` from observed facts:

- repository structure;
- platform and tools;
- provider state;
- relevant project memory;
- current files and changes;
- known unknowns;
- assumptions with provenance.

No world-model fact may be presented as observed unless it has evidence.

### PLAN

Compile a `WorkGraph`, not a prose checklist.

Every work item defines:

- stable ID;
- objective;
- dependencies;
- state;
- assigned agent;
- required tools;
- expected outputs;
- proof obligations;
- retry policy;
- compensation or rollback action;
- estimated cost and risk.

### SELECT

Choose the next executable work item and candidate strategy based on dependencies, expected information gain, risk, cost, and provider capability.

### CRITIC

Reject unsafe or low-quality actions before execution.

The critic checks:

- tool existence and schema;
- permission scope;
- workspace boundaries;
- duplicated or circular actions;
- stale assumptions;
- missing preconditions;
- unsupported completion;
- excessive risk;
- secret exposure;
- destructive operations without recovery.

### ACT

Execute a typed tool, invoke a specialist, request operator input, or perform a provider handoff.

### OBSERVE

Convert raw output into structured observations:

- result;
- changed resources;
- evidence;
- warnings;
- tool telemetry;
- uncertainty;
- follow-up requirements.

### VERIFY

Evaluate task-specific proof obligations. Verification should be as independent as practical from the action that produced the change.

Examples:

- tests and static checks after code changes;
- diff inspection after edits;
- schema validation after configuration changes;
- source citations after research;
- artifact integrity after packaging;
- direct status checks after provider or authentication setup.

### REFLECT

Compare expected and observed progress:

- Did the action reduce uncertainty?
- Did it satisfy a work item?
- Did it introduce new risk?
- Is the current strategy still rational?
- Has the system repeated itself?
- Is the evidence sufficient?

### RECOVER

Choose a materially different recovery action when needed:

- adjust parameters;
- inspect a different source;
- switch tool;
- switch agent;
- switch provider;
- restore checkpoint;
- split the work item;
- revise assumptions;
- ask the operator;
- stop safely.

### REPORT

Produce a final `MissionReport` with:

- requested outcome;
- completed work;
- changed resources;
- verification evidence;
- unresolved items;
- risks and limitations;
- provider and agent participation;
- recovery events;
- reproducible next commands when relevant.

---

## 3. Core data contracts

### TaskContract

```text
id
objective
deliverables[]
constraints[]
exclusions[]
acceptance_criteria[]
proof_obligations[]
open_questions[]
risk_level
created_at
version
```

### MissionState

```text
mission_id
phase
contract
world_model
work_graph
active_focus
agents
providers
tool_runs
observations
evidence
changed_resources
checkpoints
permissions
budgets
risks
blockers
recovery_state
completion_state
report
sequence
schema_version
```

### EvidenceRecord

```text
id
kind
source
claim
location
digest
created_at
producer
verification_status
expires_at?
```

### ActionProposal

```text
proposal_id
work_item_id
actor
intent
action_type
tool_or_agent
arguments
expected_result
preconditions
risk
cost_estimate
rollback_plan
```

### ActionDecision

```text
proposal_id
verdict: approve | revise | reject | ask_operator
reasons[]
required_changes[]
permission_request?
```

### Observation

```text
id
proposal_id
status
summary
structured_result
changed_resources[]
evidence_ids[]
warnings[]
error_class?
retryable
```

---

## 4. Strategy profiles

The user may choose speed, but all profiles use the same contracts.

### Fast

- minimal decomposition;
- one primary agent;
- low-cost verification;
- short context;
- suitable for questions, small edits, and obvious fixes.

### Standard

- dependency-aware work graph;
- specialist routing when useful;
- normal proof obligations;
- bounded reflection and recovery.

### Deep

- explicit assumptions and unknowns;
- competing candidate strategies;
- independent reviewer;
- stronger verification;
- larger recovery and research budgets;
- suitable for architecture, migrations, security review, and releases.

The kernel may escalate from Fast to Standard or Deep when risk or uncertainty increases. It must explain the escalation.

---

## 5. Loop engineering

### Progress model

Progress is not message count. The kernel tracks:

- work items completed;
- proof obligations satisfied;
- uncertainty reduced;
- blockers resolved;
- changed resources verified;
- deliverables produced.

### No-progress detection

Trigger recovery when any condition occurs:

- same action signature repeats without new evidence;
- same error class repeats beyond policy;
- cycles occur without state transition;
- token or time spend exceeds expected information gain;
- provider responses repeatedly fail schema validation;
- active focus remains blocked while other graph nodes are executable.

### Completion gates

A mission may complete only when:

- required deliverables exist;
- required work items are complete or explicitly waived;
- proof obligations are satisfied;
- modified resources have fresh verification after the final mutation;
- no critical blocker remains hidden;
- final report is grounded in mission evidence.

### Budget control

Budgets include:

- cognitive cycles;
- model tokens when measurable;
- elapsed time;
- tool invocations;
- network calls;
- retry count;
- concurrency;
- operator interruptions.

Budget exhaustion produces a partial report and recovery choices, not silent failure.

---

## 6. Agent-team model

### Roles

Initial structured roles:

- Orchestrator
- Architect
- Explorer
- Implementer
- Debugger
- Test Engineer
- Reviewer
- Security Engineer
- Integration Engineer
- Performance Engineer
- Documentation Engineer
- Release Engineer
- Research Engineer

### Handoff contract

An agent handoff must include:

- assigned work item;
- relevant world-state slice;
- available tools and permissions;
- evidence already collected;
- constraints and exclusions;
- required deliverable schema;
- completion and escalation conditions.

Agents do not receive the entire mission transcript by default. Context is shaped to the work item.

### Shared evidence board

All agents read and contribute to one evidence ledger. Conflicting claims remain explicit until resolved.

### Concurrency rules

Parallel execution is permitted only when:

- work items have no unresolved dependency;
- write scopes do not conflict;
- provider and tool budgets permit it;
- rollback remains possible;
- the operator’s control mode allows it.

---

## 7. Memory policy

The kernel never stores arbitrary conversation text as permanent memory by default.

Memory writes require:

- a defined memory class;
- source provenance;
- relevance to future missions;
- redaction of secrets;
- confidence or verification status;
- user visibility and deletion support.

Procedural memory is created only from successful, verified workflows.

---

## 8. Provider contract

Every provider adapter reports:

- availability;
- authentication state;
- health state;
- model catalogue;
- context limits;
- structured-output support;
- tool-calling support;
- image/file support;
- latency and timeout policy;
- quota/reset telemetry when exposed;
- supported execution profiles.

Provider output is parsed into a versioned `ReasoningEnvelope` containing candidate plan updates, action proposals, questions, and report fragments. Invalid output is repaired or rejected without corrupting mission state.

---

## 9. Reliability model

The kernel uses append-only mission events and deterministic reducers.

Benefits:

- crash-safe resume;
- reproducible state;
- debugging and support bundles;
- migration support;
- time-travel inspection;
- deterministic tests;
- provider-independent replay.

Tool execution uses idempotency keys where possible. Workspace-changing actions create rollback checkpoints based on control policy and risk.

---

## 10. Evaluation suite

Kernel quality must be tested with mission benchmarks, not only unit tests.

Benchmark groups:

- repository understanding;
- targeted bug repair;
- multi-file feature implementation;
- failing-test diagnosis;
- provider outage recovery;
- quota exhaustion and provider switch;
- interrupted-session resume;
- conflicting agent conclusions;
- unsafe action rejection;
- evidence-backed research;
- packaging and release verification.

Metrics:

- verified completion;
- false completion;
- tool efficiency;
- recovery quality;
- repeated-action rate;
- operator interruptions;
- evidence precision;
- state-replay determinism.

---

## 11. Alpha.27 acceptance gates

Cognitive Kernel v4 is ready for an alpha release only when:

- all contracts are versioned and serializable;
- mission state can be rebuilt from events;
- Fast, Standard, and Deep profiles pass benchmark missions;
- provider switching preserves mission state;
- malformed provider output cannot corrupt state;
- no-progress recovery passes deterministic tests;
- modified work cannot complete without fresh verification;
- final reports cite evidence records;
- packaged-install mission smoke tests pass.

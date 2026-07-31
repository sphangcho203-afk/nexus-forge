# NEXUS FORGE Alpha.34 — Governed Mission Fabric

## Purpose

Alpha.34 makes NEXUS more capable by making the systems around the model more explicit, bounded, and interoperable. It does not grant unlimited autonomy. It turns mission budgets, specialist ownership, provider recovery, skills, tools, permissions, and evidence into one governed fabric.

The release rule is:

> **More capability must produce more observable control, not less.**

## Mission Fabric

```text
REQUEST
  → TASK CONTRACT
  → STRATEGY + MISSION BUDGET
  → DEPENDENCY WORK GRAPH
  → SPECIALIST OWNERSHIP
  → CANDIDATE ACTION
  → CAPABILITY + PERMISSION GATES
  → TOOL EXECUTION
  → OBSERVATION + EVIDENCE
  → PROVIDER / TOOL RECOVERY
  → VERIFICATION
  → REPORT
```

The fabric has six independently enforceable layers:

1. **Cognitive kernel** — task contract, world model, focus, critic, reflection, and completion gates.
2. **Mission budget** — bounded cycles, provider calls, tools, writes, shell calls, network calls, estimated tokens, and elapsed time.
3. **Agent team** — explicit specialist ownership, handoffs, concurrency limits, and write-scope coordination.
4. **Capability policy** — a specialist may only invoke tools permitted by its manifest, even when the overall mission is approved.
5. **Provider mesh** — typed health, fallback attempts, circuit breaking, and half-open recovery probes without resetting mission state.
6. **Skill contract** — stable fingerprints, declared permissions, risk, capabilities, platforms, step limits, and output limits.

## Bounded autonomy

NEXUS control modes still define operator approval behaviour. Alpha.34 adds a second boundary: each mission receives a budget derived from its Fast, Standard, or Deep strategy.

A mission budget is not a provider quota. It is a local safety and reliability envelope. When a budget is exceeded, NEXUS stops, records the exact metric, preserves mission state, and reports the blocker instead of silently continuing.

Tracked metrics:

- cognitive cycles;
- provider calls;
- typed tool calls;
- workspace writes;
- shell calls;
- network calls;
- provider-reported or locally estimated tokens;
- elapsed time.

The operator can deliberately select a deeper strategy for broader work. The model cannot widen its own budget.

## Specialist ownership and handoffs

Agents are not parallel personalities chatting about the same task. Each work node has one current owner.

A provider may propose a delegation action:

```json
{
  "summary": "Move the focused work to implementation",
  "delegate": {
    "agent": "coding",
    "workItem": "W03",
    "reason": "Architecture evidence is complete and implementation is now required"
  }
}
```

NEXUS validates that:

- the specialist exists;
- the work item is the current focus;
- the owner actually changes;
- the handoff reason preserves useful context;
- existing evidence is retained;
- workflow and write locks are released and reacquired safely;
- concurrency limits remain satisfied;
- permissions are not widened by the handoff.

The handoff becomes a durable mission event. The next specialist resumes from evidence instead of repeating completed inspection.

## Specialist capability policy

Mission approval is not a universal tool grant.

Examples:

- an architect can inspect architecture and system metadata but cannot edit files;
- a reviewer can read diffs and audits but cannot silently become an implementer;
- an implementation engineer can modify the workspace and use checkpoints;
- a research engineer can use network tools but cannot write the repository;
- a release manager can package releases but still passes mission and tool approval gates.

Capability checks happen inside NEXUS before the ordinary permission manager. `auto_approve` cannot bypass a missing specialist capability.

## Provider circuit breaking

Provider failures are classified into authentication, quota, timeout, network, malformed response, unsupported route, and provider error.

Repeated transient failures open a circuit. While the circuit is open, NEXUS skips the unhealthy route instead of spending cycles retrying it. After cooldown, exactly one half-open recovery probe is permitted. A successful probe closes the circuit; a failed probe reopens it.

Fallback is route-level. It does not recreate the mission or discard evidence. A partially streamed answer is never spliced with output from a second provider.

## Skill contracts

A skill is an inspectable manifest, not an opaque prompt bundle.

Every skill declares:

- stable ID and semantic version;
- deterministic fingerprint;
- required permissions;
- risk class;
- capabilities;
- supported platforms;
- minimum NEXUS version;
- ordered typed steps;
- maximum steps;
- maximum output bytes;
- source and ownership.

NEXUS refuses a workspace-writing skill that does not declare write permission. Skill execution also stops when its own step or output budget is exceeded.

## Operator surface

`/fabric` exposes:

- Mission Fabric protocol versions;
- Fast, Standard, and Deep budget profiles;
- specialist manifests and permission scopes;
- provider states and circuit states;
- skill fingerprints and budgets;
- non-negotiable system boundaries.

The live mission surface receives current budget utilisation, remaining tool/write allowances, and team state from canonical mission data.

## Evaluation

`nexus evaluate` includes deterministic provider-free checks for:

- Fast, Standard, and Deep strategy selection;
- workflow dependencies and write-lock release;
- provider authentication, quota, network, and malformed-response classification;
- mission budget enforcement;
- specialist handoff state;
- provider circuit opening and recovery;
- skill contract validation.

These tests validate NEXUS control logic, not external model intelligence.

## Public story

NEXUS is a student-led open-source project built through sustained human–AI collaboration, largely from a phone and terminal. That origin is part of the story, not an excuse for weak engineering. Public claims remain tied to reproducible tests, actual screenshots, packaged builds, and stated platform boundaries.

## Release blockers

Alpha.34 cannot ship unless:

1. specialist capability checks cannot be bypassed by mission auto-approval;
2. provider-proposed handoffs are scoped to the focused work item;
3. handoffs preserve evidence and workflow state;
4. budgets stop runaway cycles and mutations with an explicit blocker;
5. provider circuits skip unhealthy routes and allow one recovery probe;
6. skill fingerprints and permission contracts are deterministic;
7. `/fabric` exists in both Python and Go command contracts;
8. actual screenshots and README commands match the packaged renderer;
9. Python, Go, race, vet, release-integrity, and clean-install gates pass;
10. the physical Termux interaction pass confirms the public behaviour.

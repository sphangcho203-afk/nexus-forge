# Cognitive Core v3 and Loop Engineering

NEXUS 0.5.0-alpha.22 separates the **brain** from the **provider**.

A provider is no longer treated as the agent runtime. It proposes one candidate
next action. NEXUS owns the task contract, work graph, tool boundary,
permissions, observations, evidence, recovery state, progress, and completion
gate. The same control system therefore applies to OpenAI-compatible APIs,
Anthropic, Gemini, local models, and future provider adapters.

## Cognitive loop

```text
ORIENT
  read the task contract, current work item, workspace map, evidence, failures
    ↓
DECOMPOSE
  build dependency-aware workstreams, unknowns, invariants, done conditions
    ↓
DECIDE
  provider proposes exactly one focused tool action and expected observation
    ↓
CRITIC
  reject unknown tools, malformed arguments, repeated rejected actions,
  unsupported completion, and verification gaps
    ↓
ACT
  execute through the typed tool registry and repository-scoped permissions
    ↓
OBSERVE
  record exact output, exit state, metadata, checkpoint IDs, and evidence IDs
    ↓
VERIFY
  require independent checks after modifications or verification-class tasks
    ↓
REFLECT
  classify failure, measure progress, update the work graph, choose next focus
    ↓
RECOVER
  materially revise the strategy after failure instead of repeating blindly
    ↓
REPORT
  allow completion only when evidence and verification gates pass
```

## Provider protocol

The preferred response is one JSON action:

```json
{
  "summary": "Inspect the provider bridge before editing",
  "brain": {
    "focus": "W02",
    "intent": "Locate the Termux environment boundary",
    "expected": "Exact subprocess environment and executable path",
    "confidence": 0.82
  },
  "tool": {
    "name": "read_file",
    "arguments": {"path": "nexus/bridges/manager.py"}
  }
}
```

Protocol-v2 tool responses remain accepted. Private chain-of-thought is neither
requested nor stored.

## Task graph

Plans are normalised into workstreams containing:

- stable ID
- title and observable objective
- specialist owner
- dependencies
- explicit done conditions
- status, attempts, evidence IDs, and last failure

The graph is execution state, not decorative planning text. NEXUS chooses one
ready work item as the active focus and updates it from observed tool output.

## Cognitive critic

Before execution, the critic verifies:

- the response contains one tool action or a final answer
- the tool exists in the active registry
- arguments are an object compatible with the tool boundary
- the selected focus exists
- completion has successful workspace evidence when required
- modified work has independent verification
- the same rejected action is not being repeated
- the loop has not stalled without progress

Rejected actions become visible evidence for the next cycle rather than silent
provider failures.

## Evidence and completion

Every executed tool creates an evidence record. Completion gates distinguish:

- successful tool evidence
- workspace modification
- independent verification
- failures and blockers
- workstream state
- no-progress cycles

A provider cannot bypass the gate by confidently returning `final`.

## Failure taxonomy and recovery

NEXUS classifies observed failures as permission, timeout, environment,
authentication, quota, execution, or tool failures. Each class has a different
recovery policy. A quota failure, for example, stops provider-dependent retries
and preserves state; it is not treated like a failing test command.

## Specialist system

Alpha.22 includes structured manifests for:

- orchestrator
- architect
- repository explorer
- implementation engineer
- debugging engineer
- test engineer
- reviewer
- security engineer
- integration engineer
- performance engineer
- documentation engineer
- release manager
- research engineer

Each manifest defines mission, doctrine, tool priorities, and required
deliverables. Specialists share one task graph and evidence ledger rather than
acting as isolated personas.

## External agent governance

Codex, Claude Code, Cursor, and Hermes remain official external CLI bridges.
Before delegation, NEXUS wraps the task in a governed execution contract that
requires inspection, implementation, verification, reflection, and an honest
report. The external CLI still owns its account session and internal tools.

On Termux, NEXUS preserves the Android/proot runtime environment required by
CLI wrappers. This fixes the alpha.21 state where a wrapper could be detected
but fail when launched from inside NEXUS. The bridge stream reader also no
longer skips alternating JSON events.

## Boundaries

Loop engineering improves control and reliability. It does not make any model
infallible. Provider quota, authentication, platform support, missing tools,
and denied permissions remain real blockers and are reported as such.

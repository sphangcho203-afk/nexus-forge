# NEXUS FORGE 0.5.0-alpha.34 — Governed Mission Fabric

Alpha.34 strengthens NEXUS by connecting mission budgets, specialist teams, provider recovery, skill contracts, permissions, and evidence into one governed fabric.

## R2 lifecycle hotfix

- Expire unanswered mission and tool approvals after 10 minutes instead of waiting indefinitely.
- Stop tasks after 20 minutes without observable activity or two hours of total runtime.
- Convert uncaught background-task exceptions into durable `FAILED` mission events.
- Prevent watchdog failures from being overwritten by a later cancellation event.
- Remove expired approval blockers from canonical mission state.
- Expose approval and task watchdog limits through diagnostics.
- Package the release without Python bytecode or pytest caches.

## Mission budgets

- Bounded cycles, provider calls, tool calls, workspace writes, shell calls, network calls, tokens, and elapsed time.
- Fast, Standard, and Deep profiles receive explicit local envelopes.
- Provider-reported token usage is preferred when available; otherwise NEXUS uses a conservative local estimate.
- Budget violations become durable mission blockers instead of silent runaway execution.

## Real specialist coordination

- Providers may propose a scoped `delegate` action.
- NEXUS validates the target specialist, focused work item, ownership change, and handoff reason.
- Handoffs preserve evidence and workflow state.
- Write locks are released and reacquired through the durable workflow.
- Specialist capability scopes are enforced independently of mission auto-approval.

## Provider Mesh resilience

- Typed provider health and failure categories.
- Circuit breakers for repeated transient failures.
- Single half-open recovery probes after cooldown.
- Fallback route attempts are recorded without resetting mission state.
- Partially streamed answers are never spliced across providers.

## Skill contracts

- Stable skill fingerprints.
- Declared permissions, capabilities, risk, platforms, minimum version, and source.
- Step and output budgets.
- Workspace-writing skills are rejected unless write permission is declared.

## Operator surface

- New `/fabric` command in Python and native Go interfaces.
- Live mission state includes budget utilisation and remaining tool/write allowances.
- Team ownership and handoffs are represented in canonical mission state.
- Provider route selection and fallback use are recorded as mission activity.

## Verification expansion

`nexus evaluate` now includes Mission Fabric checks for budgets, handoffs, provider circuits, and skill contracts in addition to the existing strategy, workflow, and provider-failure benchmarks.

## Release identity

- Display version: `0.5.0-alpha.34`
- Python package: `0.5.0a34`
- JSON-RPC protocol: `1.2`
- Component contract: `nexus-component-contract-v11`
- Cognitive protocol: `NEXUS_COGNITIVE_KERNEL_V4`
- Mission Fabric: `NEXUS_MISSION_FABRIC_V1`

## Honest boundary

Alpha.34 improves orchestration and control logic. It does not make external models infallible, bypass provider quotas, or claim physical certification on platforms that were only cross-built. The physical Termux pass remains required before public release publication.

## Automated release evidence

- 186 Python tests passed, including R2 approval, watchdog, and background-failure regressions.
- 85 Go tests passed.
- Go race detector and vet passed.
- 12/12 deterministic Mission Fabric evaluations passed.
- 21/21 runtime health checks passed in a clean installation.
- Seven native platform binaries were built.
- The exact installed archive completed a mock engineering mission.
- Native core/UI protocol smoke passed.
- Public commands, renderer media hashes, component identity, credentials, archive CRC, duplicate paths, and traversal paths were independently checked.

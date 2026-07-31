# NEXUS FORGE 0.5.0-alpha.32 — Honest Product Surface

Alpha.32 is the interface-integrity release. It aligns the mobile terminal experience, the public repository, and canonical mission state so the product shown to users is the product they actually install.

## Mission Home rebuilt

- Route portrait and compact Termux sessions to the mission-first surface instead of the sparse desktop transcript.
- Add NEXI, a compact stateful operator mascot with calm, focused, concerned, curious, and proud expressions.
- Present BUILD, INSPECT, and DEBUG as useful starter missions.
- Show the active engine, workspace, control mode, memory state, live clock, and real shortcuts.
- Reduce dead space and remove low-value border noise.

## Semantic live mission

- Group work under a semantic mission timeline rather than raw assistant cards.
- Show request, concise reasoning summary, current phase, progress, todos, proof/control, and recent signals.
- Give boot, idle, work, approval, recovery, and completion separate visual states.
- Keep private model reasoning private while showing useful operational summaries.

## Boot and launch polish

- Center the NEXUS FORGE pixel wordmark at narrow widths.
- Add real module progress and a completion percentage.
- Show launch identity, status, version, and local time without fake telemetry.
- Keep escape and controlled-exit behaviour visible.

## Brand and repository integrity

- Replace the reactor-like primary badge with a simpler hooded pixel N mark.
- Introduce NEXI as the repository mascot and compact terminal operator identity.
- Add an Alpha.32 hero that combines labelled brand art with an actual renderer capture.
- Add reproducible boot, idle, working, and approval screenshots under `docs/assets/actual/`.
- Document the rule that concept art cannot be presented as a literal product capture.

## Reliability retained

Alpha.32 includes the Alpha.31 supervised native recovery system and the Alpha.30 closed-stdin Codex bridge transport. Canonical mission state, scoped approvals, provider health, durable workflows, evidence gates, skills, and memory remain part of the runtime.

## Release identity

- Display version: `0.5.0-alpha.32`
- Python package: `0.5.0a32`
- RPC protocol: `1.1`
- Component contract: `nexus-component-contract-v9`
- Cognitive protocol: `NEXUS_COGNITIVE_KERNEL_V4`
- Launch-readiness protocol: `NEXUS_LAUNCH_READINESS_V1`

## Honest boundary

The renderer and packaged binaries are tested automatically across supported build targets. A physical Termux pass remains the final certification boundary for touch keyboard behaviour, terminal font metrics, Android process lifecycle, and provider-specific authentication.

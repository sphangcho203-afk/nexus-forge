# NEXUS FORGE 0.5.0-alpha.33 — NEXI Identity + Honest Repository

Alpha.33 turns NEXUS identity and public documentation into reproducible product infrastructure.

## NEXI identity family

- Replaces the retired line-art robot with a generated xterm-256 NEXI portrait derived from the canonical repository character.
- Adds product-owned avatar, bust, sticker, hero, product mark, monochrome mark, wordmark, and social avatar assets.
- Separates the runtime logo from the operator mascot.
- Defines ready, orient, plan, act, verify, approval, recovery, complete, offline, and error presentation states.

## Adaptive terminal composition

- Adds explicit micro, compact, portrait, standard, and wide size classes.
- Treats Android keyboard height loss as a first-class layout condition.
- Keeps the prompt and Command Deck visible in keyboard-open Termux sessions.
- Removes secondary telemetry before essential mission controls.
- Adds a warmer Mission Home operator note without weakening engineering clarity.
- Adds dedicated recovery and verified-completion summaries.
- Uses a quiet NEXI decision state in approvals rather than a large mascot.

## Honest repository

- Rewrites the README through progressive disclosure: product outcome first, architecture later.
- Explains mission lifecycle, permissions, providers, first run, recovery, privacy, limitations, platforms, and contribution paths.
- Labels promotional brand art separately from executable captures.
- Generates eight actual UI states from the native Go renderer.
- Records version, dimensions, renderer hash, and capture hashes in `docs/assets/actual/alpha33/manifest.json`.

## Release identity

- Display version: `0.5.0-alpha.33`
- Python package: `0.5.0a33`
- RPC protocol: `1.1`
- Component contract: `nexus-component-contract-v10`
- Cognitive protocol: `NEXUS_COGNITIVE_KERNEL_V4`

## Verification boundary

Automated build and package gates prove source, renderer, archive, and offline mission behaviour. Physical Termux interaction remains the final evidence gate before a public stable claim.

### Publishing verifier correction

- command-contract verification no longer imports the interactive prompt-toolkit application
- `nexus.tui` exposes its public application API lazily
- clean publishing hosts can verify release metadata before runtime dependencies are installed

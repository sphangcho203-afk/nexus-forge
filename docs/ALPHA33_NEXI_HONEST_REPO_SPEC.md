# NEXUS FORGE Alpha.33 — NEXI Identity + Honest Repository

**Target:** `0.5.0-alpha.33`  
**Governing rule:** **One identity. One renderer. One product story. Every public claim reproducible.**

## Outcomes

Alpha.33 unifies five surfaces that previously drifted apart:

1. the NEXUS product mark;
2. the NEXI operator character;
3. the native terminal renderer;
4. the public README and screenshots;
5. the release package and its verification claims.

A visitor should understand NEXUS within one minute. A Termux user should receive the same product shown publicly. A release must fail when screenshots, commands, versions, assets, or physical behaviour disagree.

## Identity hierarchy

### Product mark

The geometric N mark represents the runtime, repository, binary, and project. It must remain recognizable at 16 px, in monochrome, and without glow. It must not resemble a hazard, reactor, or explosive symbol.

### NEXI

NEXI represents the operator presence. The canonical character is an original anime-inspired pixel operator with violet hair, dark hood, cyan signal details, and a calm expression.

Required contexts:

- repository hero art;
- square avatar;
- transparent sticker;
- medium bust;
- xterm-256 portrait;
- micro terminal fallback.

Operational states:

`ready` · `orient` · `plan` · `act` · `verify` · `approval` · `recover` · `complete` · `offline` · `error`

The mascot must never displace operational information. Approval and recovery use a quiet state marker rather than a large illustration.

## Terminal size classes

| Class | Boundary | Behaviour |
|---|---|---|
| Micro | width under 54 or height under 18 | Text-first interface and micro NEXI |
| Compact | height under 38 | Keyboard-aware layout; essential mission and prompt only |
| Portrait | width under 80 | Full mobile Mission Home and semantic mission flow |
| Standard | width 80–119 | Expanded mission surface |
| Wide | width 120+ | Full control surface |

Height takes priority because Android can preserve the terminal column count while the software keyboard removes most rows.

## State surfaces

### Boot

- centred pixel wordmark;
- real component progress;
- provider route and version;
- live clock;
- fast, skippable motion.

### Mission Home

- NEXI ready state;
- outcome-first prompt;
- BUILD, INSPECT, and DEBUG starters;
- workspace, route, control, and trust state;
- Command Deck always reachable;
- no dead black page caused by top-pinned content.

### Live mission

- original request;
- concise operational narrative, never private chain-of-thought;
- phase and progress;
- todos;
- current tool operation;
- evidence, blockers, and control state;
- recent signals;
- next proof checkpoint.

### Approval

- exact requested operation;
- explicit scope and reason;
- allow once;
- repository-scoped grant where policy permits;
- deny;
- deny with steering;
- no silent expansion.

### Recovery

- clear failure classification;
- preserved evidence and checkpoint;
- provider repair, retry, evidence inspection, and route switching;
- emotional continuity through the NEXI recovery state.

### Completion

- evidence-backed status;
- blockers and ledger revision;
- explicit uncertainty;
- next actions for report, changes, or a fresh mission.

## Public truth contract

Actual captures live in `docs/assets/actual/alpha33/` and are generated from `ui-go/cmd/nexus-render`. Each capture records:

- release version;
- state fixture;
- terminal dimensions;
- colour and motion mode;
- renderer SHA-256;
- ANSI SHA-256;
- PNG SHA-256;
- actual-versus-promotional classification.

Promotional artwork lives in `docs/assets/brand/` and is labelled as brand art. It cannot be presented as executable UI.

## Release blockers

Alpha.33 cannot ship unless:

1. the 16 px product mark remains recognizable;
2. NEXI has avatar, bust, sticker, and terminal variants;
3. the keyboard-open prompt remains visible;
4. NEXI never overlaps controls;
5. the clock updates in the interactive application;
6. boot, idle, work, approval, recovery, and completion remain distinct;
7. approval is scoped;
8. recovery preserves mission state;
9. completion is evidence-backed;
10. actual captures are generated from the packaged renderer;
11. capture hashes match the manifest;
12. README assets and commands exist;
13. version and component contracts agree;
14. Python tests pass;
15. Go tests, race detector, and vet pass;
16. cross-platform native binaries build;
17. the wheel installs cleanly;
18. the packaged mock mission completes;
19. credential and archive integrity checks pass;
20. the physical Termux interaction pass matches the public presentation.

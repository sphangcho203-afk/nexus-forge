# NEXUS FORGE 0.5.0-alpha.31 — Living Control Surface

Alpha.31 is the recovery and experience release produced from the first sustained physical Termux testing cycle. It repairs the native-process failure boundary and rebuilds the visible product so NEXUS presents engineering state as an intelligible mission timeline rather than a raw transcript or static dashboard.

## Living mission experience

- Replace repeated rectangular transcript cards with a semantic timeline for requests, NEXUS reasoning summaries, tools, observations, verification, recovery, and final reports.
- Add a distinct **Mission Home** before the first command, including the Operator Core, active route, workspace, control mode, memory state, recent missions, and useful launch actions.
- Replace generic `Working…` placeholders with state-derived language such as **Understanding mission**, **Designing execution**, **Executing controlled work**, **Proving the result**, and **Recovering intelligently**.
- Add live todo, focus, proof, control, and recent-signal sections during active work.
- Rebuild the mobile Command Deck and wide-layout execution rails around the same canonical mission state.

## Live time and motion

- Render local time with seconds on native mobile, native desktop, and the Python recovery surface.
- Force a native redraw when the local second changes, even while the mission is idle.
- Keep motion meaningful: active work animates; completed, blocked, and idle states remain calm and readable.

## Supervised native recovery

- Replace native `execve` handoff with a supervised process launch.
- Restore alternate-screen, cursor, colour, and terminal mode after an abnormal native exit.
- Open the Python recovery surface automatically with the same workspace, configuration, providers, sessions, and memory.
- Handle SIGINT, SIGTERM, and SIGQUIT through controlled context cancellation instead of exposing an unhandled Go goroutine/register dump.
- Make protocol completion, event-stream closure, pending calls, and stdin shutdown independently idempotent.

## Operator Core identity

- Add an original NEXUS Operator Core terminal avatar.
- Add colour and monochrome GitHub sticker assets.
- Update the repository hero and social preview for the living control-surface release.
- Keep the identity functional: the Operator Core anchors Mission Home and recovery rather than behaving as decorative clip art.

## Existing reliability retained

Alpha.31 includes the Alpha.30 Codex stdin transport repair. Initial and resumed Codex prompts are sent through an explicitly closed stdin stream, preventing the official CLI from waiting for additional input under Termux/proot.

## Release identity

- Display version: `0.5.0-alpha.31`
- Python package: `0.5.0a31`
- RPC protocol: `1.1`
- Component contract: `nexus-component-contract-v8`
- Cognitive protocol: `NEXUS_COGNITIVE_KERNEL_V4`
- Launch-readiness protocol: `NEXUS_LAUNCH_READINESS_V1`

## Honest boundary

The native lifecycle, fallback path, renderer, and packaged release are tested on the host and through deterministic process fixtures. A final physical Termux interaction pass remains required before the release is described as device-certified. Provider intelligence, quota, authentication, and network availability remain owned by the selected provider.

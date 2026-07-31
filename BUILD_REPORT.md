# NEXUS 0.5.0-alpha.31 Build Report

## Release identity

- Display release: `0.5.0-alpha.31`
- Python package: `0.5.0a31`
- Cognitive protocol: `NEXUS_COGNITIVE_KERNEL_V4`
- RPC protocol: `1.1`
- Component contract: `nexus-component-contract-v8`
- Wheel: `nexus_termux_agent-0.5.0a31-py3-none-any.whl`

## Release objective

Alpha.31 turns the NEXUS control surface into a living mission experience and removes the native process as a single unrecoverable point of failure. The native renderer and Python recovery surface now share semantic state language, live time, Mission Home, Command Deck behaviour, and a recognizable Operator Core identity.

## Verification results

| Check | Result |
|---|---:|
| Python test suite | **166 passed** |
| Go test suite | **75 passed** |
| Go race detector | **passed** |
| Go vet | **passed** |
| Native process lifecycle regressions | **passed** |
| Supervised Python fallback regressions | **passed** |
| Native mobile Mission Home rendering | **passed** |
| Semantic active-mission timeline | **passed** |
| Live seconds redraw contract | **passed** |
| Codex closed-stdin initial transport | **passed** |
| Codex closed-stdin resume transport | **passed** |
| Core/native component integrity | **verified** |
| Deterministic control evaluation | **8/8 passed** |
| Health system | **21 checks passed** |
| Native Linux version marker | **passed** |
| Wheel build | **passed** |
| Final archive clean installation | **passed** |
| Installed mock engineering mission | **completed** |
| Supervised packaged fallback | **passed** |
| Archive integrity | **305 unique entries; no CRC errors** |

## Native build matrix

| Target | Artifact |
|---|---|
| Android/Termux ARM64 | `bin/nexus-ui-android-arm64` |
| Linux AMD64 | `bin/nexus-ui-linux-amd64` |
| Linux ARM64 | `bin/nexus-ui-linux-arm64` |
| macOS AMD64 | `bin/nexus-ui-darwin-amd64` |
| macOS ARM64 | `bin/nexus-ui-darwin-arm64` |
| Windows AMD64 | `bin/nexus-ui-windows-amd64.exe` |
| Windows ARM64 | `bin/nexus-ui-windows-arm64.exe` |

The Linux AMD64 binary is executed during release validation. Other targets are cross-compiled from the same Go source. Cross-compilation is not represented as physical-device certification.

## Process and protocol boundary

- The Python launcher supervises the native process instead of replacing itself.
- A normal native exit remains final.
- A component mismatch remains blocked.
- An unexpected native exit restores terminal state and starts the Python recovery surface.
- The protocol reader exclusively owns event-channel closure.
- Process waiting owns child completion and pending-call resolution.
- Done, event, and stdin closures are guarded independently with `sync.Once`.
- Signals cancel the application context rather than emitting raw runtime dumps.

## Packaging boundary

The release builder excludes Git history, virtual environments, caches, local NEXUS state, `.env`, credentials, databases, debug logs, compiled Python cache files, and build directories. The final archive is checked for CRC integrity, duplicate entries, prohibited paths, credential-shaped material, and SHA-256 consistency. The packaged wheel is then installed into an isolated home before component, health, evaluation, fallback, and mock-mission checks are repeated.

## Remaining device gate

A real Termux interaction pass must confirm native launch, live clock movement, mission submission, approval, recovery, clean exit, and automatic fallback behaviour. Alpha.31 is not called physically certified until that pass is recorded.

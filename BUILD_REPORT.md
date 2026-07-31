# NEXUS FORGE 0.5.0-alpha.33 Build Report

## Release identity

- Display release: `0.5.0-alpha.33`
- Python package: `0.5.0a33`
- RPC protocol: `1.1`
- Component contract: `nexus-component-contract-v10`
- Cognitive protocol: `NEXUS_COGNITIVE_KERNEL_V4`
- Wheel: `nexus_termux_agent-0.5.0a33-py3-none-any.whl`

## Product-surface changes

- Portrait and compact Termux layouts now select Mission Home instead of the sparse desktop transcript.
- NEXI provides a compact stateful operator identity for boot/home/recovery presentation.
- Boot, idle, live mission, approval, recovery, and completion use distinct semantic layouts.
- Live mission presentation includes timeline, todos, proof/control, recent signals, mission context, and the next checkpoint.
- README media includes actual captures from the same Go renderer shipped in the native binaries.
- The primary logo was simplified from the previous octagonal/reactor-like badge to a hooded pixel N mark.

## Automated verification

- Python: **171 tests passed** across the complete test suite.
- Go: **83 tests passed**.
- Go race detector: **passed**.
- Go vet: **passed**.
- Python bytecode compilation: **passed**.
- Deterministic control evaluation: **8/8 passed**.
- Runtime health: **21/21 checks passed**.
- Core/native component integrity: **verified**.
- Protocol smoke test: **passed**.
- Offline mock engineering mission: **completed**.
- Independent release-integrity verifier: **passed**.

## Native artifacts

The release contains native interfaces for:

- Android/Termux ARM64
- Linux AMD64
- Linux ARM64
- macOS AMD64
- macOS ARM64
- Windows AMD64
- Windows ARM64

It also contains the Linux AMD64 deterministic renderer used for the repository's actual terminal captures.

## Screenshot integrity

The authoritative screenshots under `docs/assets/actual/alpha33/` are generated from `ui-go/internal/ui` using the bundled `nexus-render-linux-amd64`. Brand artwork and literal renderer captures are labelled separately in the README and experience specification.

## Remaining certification boundary

Automated cross-compilation does not certify Android terminal font metrics, touch-keyboard behaviour, provider browser handoff, or OS-specific process lifecycle. A physical Termux interaction pass remains required before stable device certification is claimed.

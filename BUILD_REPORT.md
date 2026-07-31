# NEXUS 0.5.0-alpha.26 Build Report

## Release identity

- Display release: `0.5.0-alpha.26`
- Python package: `0.5.0a26`
- Cognitive protocol: `NEXUS_COGNITIVE_CORE_V3`
- Mission schema: `1`
- RPC protocol: `0.8`
- Component contract: `nexus-component-contract-v3`
- Command schema: `4c3d786db02e88bebaaf222b1b0bce63a301f30958cd9c9e788adb086cbd385e`
- Wheel: `nexus_termux_agent-0.5.0a26-py3-none-any.whl`
- Wheel SHA-256: `d1b0bc2a0642013c8d3ba43604c7b8bbbbdb9c9793fde3935813fb7b1953de31`

## Verification results

| Check | Result |
|---|---:|
| Python test suite | **141 passed** |
| Go test suite | **64 passed** |
| Go race detector | **passed** |
| Go vet | **passed** |
| Python compileall | **passed** |
| Mission deterministic replay | **passed** |
| Mission event tamper detection | **passed** |
| Provider quota state transition | **passed** |
| Permission wait/resume state | **passed** |
| Mission RPC vertical slice | **passed** |
| Transient model-delta exclusion | **passed** |
| Compact native mission snapshot | **passed** |
| Native mission render regression | **passed** |
| Core/native component integrity | **verified** |
| Health system | **21 checks passed** |
| Native protocol smoke | **passed** |
| Wheel build | **passed** |

## Native build matrix

| Target | Artifact | Bytes |
|---|---|---:|
| Android ARM64 | `bin/nexus-ui-android-arm64` | 3,604,801 |
| Linux AMD64 | `bin/nexus-ui-linux-amd64` | 3,367,064 |
| Linux ARM64 | `bin/nexus-ui-linux-arm64` | 3,342,488 |
| macOS AMD64 | `bin/nexus-ui-darwin-amd64` | 3,386,368 |
| macOS ARM64 | `bin/nexus-ui-darwin-arm64` | 3,314,098 |
| Windows AMD64 | `bin/nexus-ui-windows-amd64.exe` | 3,508,736 |
| Windows ARM64 | `bin/nexus-ui-windows-arm64.exe` | 3,347,456 |

The Linux AMD64 binary executed locally and returned the exact marker
`0.5.0-alpha.26`. Other targets were cross-compiled from the same Go source.
A physical Android/Termux run remains the final interaction checkpoint.

## Alpha.26 foundation coverage

Tests verify:

- mission ledgers begin with exactly one `mission.created` event;
- event sequences are monotonic and contiguous;
- every event hash includes the previous event hash;
- altered event data is rejected during replay;
- identical event streams produce identical canonical state;
- provider quota failures become blocked, quota-limited mission state;
- permission requests pause the mission and resolution resumes it;
- completed missions reach 100 percent and a terminal status;
- `mission.get` and `mission.events` expose validated state and history;
- streamed `model.delta` fragments remain transient and never inflate the
  durable mission ledger;
- native mission snapshots omit historical activity, evidence bodies, tool
  logs, and event hashes while preserving current operational state;
- the Go interface renders mission ID, progress, focus, provider health, and
  ledger revision from `mission.state` events.

## Packaging boundary

The release builder excludes Git metadata, virtual environments, caches, local
NEXUS state, `.env`, credentials, databases, debug logs, and Python bytecode.
The final archive is checked separately for CRC integrity, duplicate entries,
prohibited paths, and checksum consistency.

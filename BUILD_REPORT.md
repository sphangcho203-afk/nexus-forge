# NEXUS 0.5.0-alpha.25 Build Report

## Release identity

- Display release: `0.5.0-alpha.25`
- Python package: `0.5.0a25`
- Cognitive protocol: `NEXUS_COGNITIVE_CORE_V3`
- RPC protocol: `0.7`
- Component contract: `nexus-component-contract-v2`
- Command schema: `4c3d786db02e88bebaaf222b1b0bce63a301f30958cd9c9e788adb086cbd385e`
- Wheel: `nexus_termux_agent-0.5.0a25-py3-none-any.whl`

## Verification results

| Check | Result |
|---|---:|
| Python test suite | **135 passed** |
| Go test suite | **62 passed** |
| Go race detector | **passed** |
| Go vet | **passed** |
| Python compileall | **passed** |
| Native first-run setup RPC | **passed** |
| Native initialization rendering | **passed** |
| Installer agreement removal | **passed** |
| Offline-aware POSIX installation | **passed** |
| Provider quarantine lifecycle | **passed** |
| Provider activation gate | **passed** |
| Secure credential renderer | **passed** |
| Alphabetical command contract | **passed** |
| Core/native component integrity | **verified** |
| Health system | **21 checks passed** |
| Native protocol smoke | **passed** |
| Mock provider cognitive loop | **passed** |
| Wheel build | **passed** |
| Final archive installation | **passed** |

## Native build matrix

| Target | Artifact | Bytes |
|---|---|---:|
| Android ARM64 | `bin/nexus-ui-android-arm64` | 3,604,801 |
| Linux AMD64 | `bin/nexus-ui-linux-amd64` | 3,362,968 |
| Linux ARM64 | `bin/nexus-ui-linux-arm64` | 3,342,488 |
| macOS AMD64 | `bin/nexus-ui-darwin-amd64` | 3,382,208 |
| macOS ARM64 | `bin/nexus-ui-darwin-arm64` | 3,314,034 |
| Windows AMD64 | `bin/nexus-ui-windows-amd64.exe` | 3,501,568 |
| Windows ARM64 | `bin/nexus-ui-windows-arm64.exe` | 3,340,800 |

The Linux AMD64 binary was executed locally and returned the exact release
marker `0.5.0-alpha.25`. Other targets were cross-compiled from the same Go
source. A physical Termux run remains the final device interaction checkpoint.

## Productization coverage

Tests and release checks cover:

- installers that stage and verify software without accepting an agreement
- no raw `Type ACCEPT` or equivalent shell gate in Termux, POSIX, or Windows
- first-launch native initialization with arrow-and-Enter navigation
- separate persisted states for safe-use acceptance and setup completion
- strict, balanced, and autonomous permission selection
- offline, API-provider, and coding-agent engine-path selection
- `/setup` reopening the same guided experience
- startup refusal when a core command lacks a compiled native handler
- rollback-safe activation that preserves a previous working installation
- reuse of compatible local Python dependencies when network access is absent

## Provider-control coverage

Tests cover:

- global A-to-Z command ordering in Python and native Go interfaces
- branded secure credential rendering on narrow and desktop terminals
- protocol-first custom-provider creation
- failed custom-provider quarantine and persisted reason
- activation refusal for quarantined or unverified routes
- restore, manual quarantine, and deletion lifecycle
- automatic mock fallback when a failed custom route was active
- failed credential verification never being saved
- core/native command schema and release identity consistency

## Packaged-release validation

The final release archive is extracted into an isolated directory and installed
with an isolated home directory. Validation confirms:

- the bundled wheel installs successfully
- compatible local dependencies can be reused without unnecessary downloads
- the installer does not create agreement or setup-completion state
- `nexus version`, `nexus components`, and `nexus health` succeed
- native protocol startup succeeds from the installed release
- first launch renders `NEXUS // INITIALIZATION` rather than a shell prompt

## Packaging boundary

The release builder excludes `.git`, virtual environments, caches, build
folders, local NEXUS state, `.env`, credentials, databases, debug logs, and
compiled Python cache files. The final archive is checked for CRC integrity,
duplicate entries, prohibited paths, and SHA-256 consistency.

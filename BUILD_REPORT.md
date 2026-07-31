# NEXUS FORGE 0.5.0-alpha.34 Build Report

## Release identity

- Display release: `0.5.0-alpha.34`
- Python package: `0.5.0a34`
- JSON-RPC protocol: `1.2`
- Component contract: `nexus-component-contract-v11`
- Mission Fabric: `NEXUS_MISSION_FABRIC_V1`
- Wheel: `nexus_termux_agent-0.5.0a34-py3-none-any.whl`

## Implemented systems

- bounded mission budgets;
- provider-proposed specialist handoffs;
- enforced specialist capability scopes;
- durable team and workflow state;
- provider circuit breaking and failover records;
- versioned skill contracts and fingerprints;
- `/fabric` operator surface;
- expanded provider-free evaluation;
- CI gates for Python, Go, race, vet, smoke, and public-contract integrity.

## Required release evidence

The final build report is completed only after the exact archive passes:

- complete Python test suite;
- complete Go test suite;
- Go race detector;
- Go vet;
- Python compilation;
- deterministic evaluation;
- cross-platform native builds;
- renderer media generation and manifest hashes;
- release-integrity verifier;
- clean isolated installation;
- packaged mock mission;
- native protocol smoke;
- archive CRC, duplicate-path, and traversal checks;
- credential scan;
- physical Termux interaction pass before publication.

The authoritative screenshots under `docs/assets/actual/alpha34/` are generated from `ui-go/internal/ui` using the bundled release renderer. Promotional NEXI artwork remains explicitly labelled as brand art.

## Final automated results

| Gate | Result |
|---|---:|
| Python tests | 181 passed |
| Go tests | 85 passed |
| Go race detector | passed |
| Go vet | passed |
| Python compilation | passed |
| Deterministic evaluation | 12/12 passed |
| Runtime health | 21/21 passed |
| Native platform binaries | 7 built |
| Source/public integrity | passed |
| Clean ZIP installation | passed |
| Installed Mission Fabric report | passed |
| Packaged mock mission | completed |
| Native JSON-RPC smoke | passed |

The archive entry count and SHA-256 are written by `scripts/build_release.py` and independently checked by `scripts/verify_release.py` after the final documentation and media pass.

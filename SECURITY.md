# Security

NEXUS is powerful by combining provider reasoning with bounded local tools, not by removing boundaries.

## Supported defensive work

- Local source and secret-pattern audits.
- Dependency inventory.
- SHA-256 hashing.
- Static local binary metadata inspection.
- Git status and diff review.
- Workspace-scoped test and build commands after permission checks.
- Security review of software the user owns or is authorised to inspect.

## Not supported

- Unauthorised access.
- Credential theft or dumping.
- Malware, persistence, evasion, or destructive payloads.
- Exploit weaponisation against third parties.
- Authentication, licence, or DRM bypass.
- Remote target scanning without explicit authorisation and a dedicated safe-lab design.

Credentials live outside the project under `~/.config/nexus`, with POSIX mode `0600` where supported. Common secret patterns are redacted from errors. Workspace paths are resolved before access, protected credential paths are blocked, and deny-first approval is used for shell execution.

Report vulnerabilities privately and do not include live credentials in reports.

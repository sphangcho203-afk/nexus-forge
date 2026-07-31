# Defensive Security Workspace

The security surface is intentionally local and authorised.

- `/security SCOPE` starts the specialist security agent.
- `/audit` runs static source and secret-pattern checks.
- `/hash FILE` calculates SHA-256.
- `/inspect FILE` inspects local metadata without execution.
- `/deps` inventories manifests.
- `/git` and `/diff` expose evidence.

Shell commands use a deny-first approval deck and remain subject to workspace and command safety checks. These capabilities are suitable for secure coding, local CTF practice repositories, owned APK or binary metadata, dependency review, and defensive red-team labs. They are not a general-purpose intrusion system.

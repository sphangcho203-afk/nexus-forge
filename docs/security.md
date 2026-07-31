# Security

- Credentials are stored outside the project at `~/.config/nexus/auth.json`.
- The parent directory is set to mode `0700` and the file to `0600` where the platform supports POSIX permissions.
- The file is not encrypted at rest.
- NEXUS redacts common API-key patterns from user-facing errors.
- Protected files and workspace boundaries remain enforced by tools.
- Risky actions use permission policy checks and can trigger an approval dialog.
- Automatic remote Git pushes are not implemented.

- Alpha.11 crash reports and support bundles redact common secret forms and exclude the credential store, source files, sessions, memory records, and command output.
- `/repair` archives damaged state instead of deleting it.

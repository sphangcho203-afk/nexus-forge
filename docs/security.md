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

## Explicit execution boundaries

- The shell tool starts host processes with the current user's operating-system
  privileges. Setting the working directory to the workspace is not an OS
  sandbox and does not prevent a command from reading or changing other files
  accessible to that user. Use only with a trusted workspace and operator.
- HTTP URL validation rejects non-public DNS answers and redirects, and response
  bodies are now streamed with a one-megabyte cap. DNS is currently resolved once
  for validation and may be resolved again by the HTTP transport; this leaves a
  DNS-rebinding/time-of-check-to-time-of-use gap. IP pinning at connection time
  remains required before treating this client as hardened against SSRF.
- The response-size cap bounds data retained by the HTTP tool; it is not a
  network bandwidth quota.

These are documented limitations, not claims of a complete sandbox or SSRF-proof
network boundary.

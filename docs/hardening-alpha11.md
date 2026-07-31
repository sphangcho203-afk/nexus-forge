# Alpha.11 Hardening

## Health

`health.check`, `/health`, and `nexus health` inspect the Python runtime, workspace access, configuration, data directories, credential permissions and parseability, session integrity, active provider connection, memory database integrity, Git, ripgrep, SQLite, and free storage.

Checks are local and do not contact model providers.

## Safe repair

`system.repair`, `/repair`, and `nexus repair` may:

- create missing NEXUS data directories;
- restore restrictive credential permissions;
- quarantine unreadable session files;
- quarantine an unreadable credential store for manual recovery;
- quarantine a corrupt memory database and its sidecars.

Repair does not modify workspace source files and never deletes quarantined records.

## Configuration recovery

A malformed global configuration is renamed with a UTC `corrupt` timestamp. NEXUS writes safe defaults atomically and surfaces a startup warning. Normal saves retain a `.bak` copy.

## Crash reports

Unexpected core exceptions generate local JSON reports containing version, platform, component, redacted message, redacted traceback, and limited non-secret context. Reports exclude credentials, file content, model prompts, and tool output.

## Support bundles

`support.bundle`, `/support`, and `nexus support` create a ZIP containing:

- manifest and privacy statement;
- redacted health report;
- redacted configuration;
- up to three already-redacted crash reports.

The bundle excludes credentials, session contents, memory records, source files, checkpoints, and command output.

## Installer transaction

The Termux installer creates a versioned virtual environment and stages the native binary. It verifies version output, health checks, and the mock protocol smoke before changing the active `~/.nexus/venv` symlink and native launcher. A commit failure restores the prior launcher.

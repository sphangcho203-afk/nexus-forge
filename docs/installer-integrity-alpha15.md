# Installer integrity in alpha.15

Alpha.15 fixes an upgrade failure that occurred when the installer was launched from an active legacy NEXUS virtual environment.

## Failure mode

The installer moved `~/.nexus/venv` into a rollback location during commit, then invoked the unqualified `python` command to rewrite the dependency bridge. In an activated shell, `python` resolved to `~/.nexus/venv/bin/python`, which no longer existed after the move. The commit failed and correctly rolled back, but the user remained on the previous release.

## Stable host interpreter

At startup the installer resolves Python's base executable through `sys._base_executable` and stores its real path as `HOST_PYTHON`. All installer-owned operations use this stable interpreter:

- Python version validation;
- creation of the staged virtual environment;
- host/runtime version comparison;
- dependency-bridge rewriting after the old runtime is moved.

The interpreter therefore remains available even when the shell was launched from the runtime being replaced.

## Commit invariant

The installer never executes a program through a path it mutates during the same commit. Staged validation still uses the staged runtime, and final validation uses the newly promoted runtime.

## Recovery

A failed alpha.14 attempt leaves the previous release active. Alpha.15 can be installed directly over that state. Credentials, sessions, memory, checkpoints, provider configuration, and interface preferences are not replaced.

# Reliability Core in alpha.10

Alpha.10 adds reversible execution primitives to the NEXUS runtime.

## Atomic edit transaction

`atomic_edit` accepts up to 100 UTF-8 file replacements and a maximum of 4 MB of new content. Before committing, NEXUS creates a content-addressed checkpoint outside the workspace. Each replacement is written to a sibling temporary file and then atomically renamed. If a commit fails, NEXUS restores the checkpoint.

## Checkpoints and undo

Checkpoints store metadata records separately from deduplicated SHA-256 blobs. They may represent both existing and not-yet-existing files, allowing undo to restore replaced files and remove files created by the transaction.

Commands:

- `/checkpoints`
- `/checkpoint FILE[,FILE]`
- `/undo CHECKPOINT`

## Sessions

- `/resume SESSION` reopens a persisted session and records a resume event.
- `/fork SESSION` creates a new session with an explicit parent reference and copied evidence history.

## Capability detection

The core exposes `model.capabilities`, returning conservative capability hints for streaming, tool use, vision, long context, and local execution. These hints inform routing; they are not represented as guarantees from a provider.

## Safety boundaries

- Checkpoint records live outside the repository.
- Every restored path is resolved against the authorised workspace.
- Directories are never deleted by undo.
- Transaction size and file-count limits are enforced.
- Writes still pass through the permission manager.

# Skills and Memory — Alpha.28

## Skills

Skills are versioned manifests with declared purpose, steps, permissions, and supported platforms. They execute through the same typed ToolRegistry as ordinary agent actions, so a skill cannot silently inherit unrestricted access.

Built-in manifests:

- `repository-audit`
- `release-readiness`

The native interface exposes `/skills` and `/skill SKILL` for inspection and operator-approved execution.

## Memory

Memory is divided into working, episodic, semantic, procedural, and preference classes. Records include source, source reference, confidence, visibility, timestamps, and content. They can be searched, edited, and forgotten.

Memory provenance is explicit. Retrieval does not turn an old model statement into an observed fact merely because it was stored.

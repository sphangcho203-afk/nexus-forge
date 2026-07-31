# Durable Workflow — Alpha.28

The workflow engine turns a plan into dependency-aware work nodes.

Each node contains an owner, dependencies, done conditions, write scopes, status, attempts, evidence, and failure state. The scheduler exposes only ready nodes, respects a concurrency budget, locks write scopes, and releases those locks on completion or failure.

Snapshots use `NEXUS_DURABLE_WORKFLOW_V1` and can be restored after interruption. Snapshot loading validates node status, dependencies, active assignments, and locks rather than trusting stale external state.

This release provides deterministic workflow state and resume primitives. Provider-independent background workers and distributed execution remain future layers built on this contract.

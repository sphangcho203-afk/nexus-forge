# NEXUS FORGE Protocol 0.5

Transport: newline-delimited JSON-RPC 2.0 over stdio.

## Requests

`initialize`, `commands.list`, `system.status`, `session.create`, `session.list`, `message.submit`, `message.cancel`, `plan.submit`, `agent.submit`, `provider.list`, `provider.select`, `provider.connect`, `provider.disconnect`, `model.list`, `model.select`, `permissions.get`, `permissions.set`, `tool.list`, `tool.execute`, `agent.list`, `memory.list`, `workspace.index`, `diagnostics.run`, `health.check`, `system.repair`, `support.bundle`, and `shutdown`.

## Events

`core.ready`, `system.repaired`, `session.updated`, `message.accepted`, `phase.changed`, `model.request.started`, `model.delta`, `model.request.completed`, `agent.started`, `context.loaded`, `plan.created`, `step.started`, `tool.started`, `tool.completed`, `report.ready`, `agent.completed`, `agent.failed`, `provider.failed`, `task.completed`, and `task.cancelled`.

Every event contains an event ID, type, UTC timestamp, optional session and task IDs, and structured data. Secrets are forbidden from protocol events.

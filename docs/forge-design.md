# NEXUS FORGE Alpha.5 Design System

## Goal

Create a terminal interface that feels powerful, alive, and intentionally engineered without becoming either a raw chat page or a theatrical cyberpunk dashboard.

## Hierarchy

1. **Identity and state**: compact product mark, project, online/busy/recovery state.
2. **Route and workspace**: provider/model, permission mode, workspace type and indexed file count.
3. **Workflow**: `CONTEXT → PLAN → ACT → VERIFY → REPORT` with the active stage highlighted.
4. **Session**: labelled evidence and conversation cards.
5. **Operation log**: recent protocol events only.
6. **Composer**: wrapped task input and contextual keyboard controls.

## Visual rules

- Near-black terminal background inherited from the terminal.
- Warm white primary text.
- Muted grey secondary labels.
- One restrained copper accent for identity and selection.
- Green only for success, amber for active/warning, red for failure, cyan for provider/model information.
- Thin separators rather than nested dashboard boxes.
- No permanent sidebars on mobile.
- No decorative CPU graphs, fake telemetry, giant ASCII logos, cartoon icons, or continuous idle animation.

## Motion

Animation is allowed only when it reports real state:

- Brief boot reveal.
- Active workflow spinner.
- Streaming cursor.
- Loading indicator for provider/model data.
- Indexing and tool activity.
- Short phase transition pulse.

Idle state remains still.

## Responsive layouts

- **System**: balanced default for phones.
- **Expanded**: more composer and operation context for long tasks.
- **Compact**: reduced vertical chrome for short terminals and open keyboards.

## Detail policy

Technical identifiers such as raw task IDs and session IDs are hidden by default. `/details` reveals them for debugging. User-facing labels describe meaning first.

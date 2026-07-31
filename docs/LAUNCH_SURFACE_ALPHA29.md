# NEXUS Launch Surface v1 — Alpha.29

Alpha.29 turns the terminal interface from a debug transcript into a mission-oriented control surface. The design is driven by canonical `MissionState`; it does not infer progress from decorative strings.

## Product contract

The operator should always be able to answer five questions:

1. What mission is active?
2. What is NEXUS doing now?
3. What proof has been collected?
4. What control or permission is active?
5. What can the operator do next?

If any of those answers is unavailable, the surface must say so explicitly rather than fill the gap with generic animation.

## Visual hierarchy

### Masthead

The masthead carries mission identity, active engine, provider health, control mode, strategy, progress, evidence, blockers, and team count. These values come from canonical mission state.

### Conversation

Conversation is supporting context, not the product center. Messages use semantic accents and clear status labels instead of full-width box borders.

### Execution surface

The active execution area exposes:

- current phase and experience label;
- current observable activity;
- focused work item;
- proof/evidence state;
- active permission policy;
- recent core signals;
- provider-latency warning when a request takes longer than expected.

### Command Deck

The Command Deck remains anchored at the bottom and always explains whether Enter sends, steers, selects, or confirms. Side questions, queueing, and safe stop remain visible during active work.

## Semantic states

| Canonical state | Operator-facing language |
|---|---|
| orient/context | Understanding mission |
| plan/think/decompose | Designing execution |
| act/tool | Executing controlled work |
| verify/test/review | Proving the result |
| reflect/recover | Recovering intelligently |
| report/done | Preparing evidence report |
| waiting/approval | Operator decision |
| failed | Recovery ready |
| completed | Verified complete |

`Working…` is prohibited because it reveals neither state nor progress.

## Permission flow

Large missions pause before provider execution. The checkpoint shows outcome, change surface, risk, trigger reasons, and control guarantees. Approval is scoped to one mission. Risky tools may still request separate approval. Denial leaves the workspace unchanged.

Tool-level requests use the same design language but are scoped to one action, one repository grant, or explicit denial.

## Provider flow

Provider setup explains the official authorization boundary in four steps. NEXUS never presents provider-owned credentials or browser sessions as if they were copied into its own account system.

Provider failures stay inline with clear recovery actions. They must not trap navigation or erase mission state.

## Launch readiness

`nexus launch-check` evaluates the installed runtime through explicit gates:

- local health;
- core/native integrity;
- deterministic control evaluation;
- provider route;
- operator setup;
- workspace access;
- physical-device certification boundary.

A conditional result is honest: the packaged runtime may pass while onboarding or physical-device verification remains pending.

## Rendering rules

- Use spacing and semantic accents instead of enclosing every block in borders.
- Use color by meaning, not decoration.
- Keep all critical actions visible at 72 columns.
- Keep primary flows free of horizontal scrolling.
- Never show raw tracebacks, package prompts, or credential values in the primary surface.
- Every visible command must have a compiled handler and interaction test.
- Preserve mission state during provider delay, failure, interruption, or recovery.

# Adaptive intelligence in alpha.9

Alpha.9 upgrades the runtime rather than adding another cosmetic mode.

## Task intelligence

Every agent submission is classified into a task kind, complexity level, specialist route, evidence requirement, verification requirement, iteration budget, and context budget. Explicit specialist commands remain authoritative.

## Adaptive execution budgets

Low-complexity work receives a short bounded path. Repository-wide, multi-step, or verification-heavy work receives a larger bounded path. No task receives an unbounded loop.

## Context shaping

The runtime preserves the latest tool failures and observations while compacting oversized workspace maps and stale outputs before sending context to a provider. Original tool output remains in the session ledger.

## Evidence ledger

Workspace observations, successful and failed tool calls, and verification results are tracked as separate typed records. Tasks that require evidence cannot complete from model prose alone.

## Recovery planning

Two consecutive tool failures trigger a bounded strategy revision, up to the configured repair limit. The revised plan must materially change the approach and remains subject to the same permission and evidence rules.

## Safety boundary

Security workflows remain authorised, local, and defensive. Adaptive planning does not expand tool permissions or bypass approval gates.

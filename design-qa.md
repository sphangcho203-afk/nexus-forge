# Design QA — alpha.21 Command Architecture

## Evidence

- Locked source: `docs/design/alpha20-command-layer.png`
- Provider implementation: `qa-alpha21-provider.png`
- Active-work implementation: `qa-alpha21-working.png`
- Change-control implementation: `qa-alpha21-approval.png`
- Same-input comparison: `design-qa-alpha21-comparison.png`
- Provider viewport: 72 columns × 78 rows.
- Raster viewport: 853 × 1844 pixels, 1× density.
- Active-work viewport: 72 columns × 60 rows.
- Typeface: bundled JetBrains Mono Medium.

The locked source and provider implementation were placed side by side at the
same viewport before review. They were not judged as unrelated screenshots.

## Acceptance checks

| Check | Result |
|---|---|
| Terminal-native product, not a landing page | Pass |
| NEXUS identity remains visible at every state | Pass |
| Repository, route, access, session, and phase are labeled | Pass |
| Context, Plan, Act, Verify, and Report remain visible | Pass |
| Idle center is an architectural command bus, not an empty page | Pass |
| Active center exposes scope, authorization, policy, checkpoint, and next action | Pass |
| `/provider` explains the official browser authorization handoff | Pass |
| Codex phone/device-code fallback is visible | Pass |
| Allow once, repository grant, deny, and deny-with-note remain fully labeled | Pass |
| Composer and review reminder stay anchored | Pass |
| Violet identity, cyan selection, and semantic status colors are preserved | Pass |
| 72-column labels and controls are not clipped | Pass |

## Review history

### Round 1

- P1: alpha.20’s upper transcript left the mobile system identity and execution
  contract implicit.
- P1: the provider selector did not explain what happened after choosing an
  official account.
- P2: working and provider states still contained a large visually unused
  center.

Fixes: added a fixed four-row command header, phase rail, system map, provider
authorization flow, and labeled task/execution fields.

### Round 2

- P2: replacing the empty center with repeated prose made the working state
  noisy.
- P2: the idle system map still ended in a mostly blank bordered area.

Fixes: reduced the working center to a quiet symbolic event spine and converted
the idle center into a five-node command bus with real readiness labels.

### Round 3

The same-viewport comparison shows the selected violet/cyan terminal language
is preserved while the alpha.21 hierarchy is materially stronger. No P0, P1,
or P2 visual issues remain in the deterministic provider and working states.

final result: passed

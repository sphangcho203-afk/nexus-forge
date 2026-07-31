# Cognitive Kernel v4

Cognitive Kernel v4 separates provider reasoning from NEXUS control.

## Contracts

- `TaskContractV4` defines goal, scope, exclusions, invariants, unknowns, completion criteria, verification requirements, permission mode, and strategy.
- `WorldModel` stores observed facts, assumptions, constraints, risks, and unresolved unknowns with revision numbers and provenance.
- `ActionProposal` is the provider candidate. `ActionDecision` is the NEXUS critic result.
- `ProofObligation` prevents completion claims from floating free of evidence.
- `MissionReport` records changed, verified, unresolved, cited evidence, and calibrated confidence.

## Strategy profiles

- **Fast**: narrow questions and inspection, one execution lane, compact context, focused verification.
- **Standard**: normal implementation and debugging, limited parallelism, fresh verification, periodic reflection.
- **Deep**: architecture, security, migrations, integration, and releases, wider context, multiple lanes, strict proof depth, reflection every cycle.

The strategy can escalate when risk or unresolved unknowns increase. Strategy is state, not a hidden prompt preference.

## Control loop

`INTAKE → CONTRACT → MODEL → DECOMPOSE → SELECT → CRITIC → ACT → OBSERVE → VERIFY → REFLECT → RECOVER → REPORT`

Models propose actions. NEXUS validates schemas, permissions, repetition, progress, evidence, and completion.

# Changelog


## 0.5.0-alpha.34

- R2 hotfix: added approval expiry, silent-task watchdogs, uncaught-task recovery, terminal-state deduplication, and cache-free packaging.
- Added governed Mission Fabric with bounded autonomy budgets.
- Added provider-proposed specialist handoffs with durable ownership and evidence continuity.
- Enforced specialist capability scopes independently of mission auto-approval.
- Added provider circuit breakers, half-open recovery probes, and route activity.
- Upgraded skills to fingerprinted permission/risk/budget contracts.
- Added `/fabric`, budget telemetry, expanded deterministic evaluation, and stronger CI.
- Bumped JSON-RPC to `1.2` and the core/native contract to `nexus-component-contract-v11`.

## 0.5.0-alpha.33

- Rebuilt portrait Termux startup around a mission-first home surface.
- Added the NEXI pixel operator identity and simplified primary N mark.
- Added semantic live mission, todo, proof/control, and recent-signal sections.
- Centered and shortened the boot sequence with real progress and live time.
- Added distinct boot, idle, work, approval, recovery, and completion states.
- Added actual renderer captures and an explicit screenshot-integrity contract.
- Bumped the core/native contract to `nexus-component-contract-v10`.
- Retained supervised native recovery and closed-stdin Codex transport.

## 0.5.0-alpha.31

- Rebuilt native and Python terminal surfaces around a living semantic timeline.
- Added a distinct Mission Home with the NEXUS Operator Core, route, workspace, control mode, recent missions, and launch actions.
- Added live seconds to mobile, desktop, and recovery headers.
- Added todo-style execution state, hierarchical tool activity, evidence acknowledgements, and calmer completion rendering.
- Added the Operator Core GitHub sticker in full-colour and monochrome assets.
- Supervise the native interface from the Python entrypoint and automatically open a recovery surface after unexpected native exits.
- Restore terminal mode before fallback instead of leaving raw mode or alternate-screen state behind.
- Catch SIGQUIT in the native process and cancel cleanly rather than printing a runtime goroutine dump.
- Harden protocol-client shutdown with idempotent close operations and reader-owned event-stream closure.
- Preserve mission, provider, credential, session, memory, checkpoint, and workspace state across fallback.

## 0.5.0-alpha.30

- Fix Codex CLI hanging or failing with `Reading additional input from stdin...` under Termux/proot child-process execution.
- Send Codex prompts through explicit forced-stdin mode and close the pipe before consuming JSONL output.
- Apply the same transport contract to resumed Codex sessions.
- Remove governed prompt content from process argument telemetry.
- Add initial and resumed-session regressions that verify exact stdin delivery and EOF.
- Make the GitHub publisher generate its checksum asset when the separate `.sha256` download is missing.
- Bump the component contract to v7 so mixed Alpha.29/Alpha.30 installations are rejected.

## 0.5.0-alpha.29

- Rebuilt mobile and desktop presentation around a semantic mission-control hierarchy.
- Removed cheap full-card borders and generic `Working…` placeholders from primary conversation flows.
- Added phase-aware experience labels, live narratives, latency signals, proof state, control state, and recent observable events.
- Added launch-readiness protocol and `nexus launch-check` with explicit blocking and non-blocking gates.
- Rebuilt mission and tool approval surfaces around scope, guarantees, and operator decisions.
- Rebuilt official provider authorization explanation and inline recovery presentation.
- Added Alpha.29 launch-surface, permission, provider, width, latency, desktop, and checkpoint regressions.
- Bumped RPC protocol to 1.1 and component contract to v6.
- Rebuilt the NEXUS Core Sigil, repository hero, social preview, and monochrome mark.

## 0.5.0-alpha.28

- Add Cognitive Kernel v4 contracts, world model, proof obligations, and Fast, Standard, and Deep strategy profiles.
- Add a durable dependency workflow with retries, evidence, cancellation, specialist assignment, concurrency capacity, and write-scope locks.
- Add health-aware provider routing with typed authentication, quota, timeout, network, malformed-response, unsupported, degraded, and quarantined states.
- Expand specialist manifests with exclusions, permission scopes, handoff conditions, concurrency limits, and deliverable contracts.
- Add a versioned skill registry and permission-aware skill runner with repository-audit and release-readiness skills.
- Add working, episodic, semantic, procedural, and preference memory classes with provenance, confidence, visibility, editing, and deletion.
- Add Mission, Team, Changes, Evidence, World, Skills, and Skill control-surface commands.
- Add deterministic `nexus evaluate` control-plane benchmarks that consume no provider usage.
- Upgrade RPC protocol to 1.0 and component contract to v5.

## 0.5.0-alpha.27

- Add deterministic large and critical mission assessment before provider execution.
- Require explicit per-mission authorization for broad, high-complexity, architecture, release, security, integration, and critical-impact work.
- Add Approve, Approve with Strict controls, and Deny and revise decisions.
- Keep mission authorization independent from tool-level permissions and repository grants.
- Persist scope assessment and approval status in canonical MissionState and the hash-chained mission ledger.
- Add `mission.approval.respond`, RPC protocol 0.9, and component contract v4.
- Add non-interactive CLI refusal for large missions without explicit `--auto-approve`.
- Expand the native mission field with class, risk, change surface, approval state, and mission-scoped permission mode.
- Replace the previous rounded neon logo with the crisp Forge Sigil and add monochrome assets.
- Add Python and Go regressions for scope classification, strict mission approval, canonical replay, RPC resolution, and native rendering.

## 0.5.0-alpha.26

- Add a hash-chained, append-only mission event ledger.
- Add deterministic canonical `MissionState` replay.
- Add mission lifecycle, provider health, focus, work graph, evidence, permission, recovery, and report state.
- Add `mission.list`, `mission.get`, and `mission.events` RPC methods.
- Emit canonical `mission.state` snapshots to the native interface.
- Replace the mobile command masthead with a mission-oriented control surface.
- Add mission replay, tamper detection, permission, quota, RPC, and native-render regressions.
- Bump the core/native protocol to `0.8` and component contract to v3.

## 0.5.0-alpha.25

- Remove raw `Type ACCEPT` gates from Termux, POSIX, and Windows installers.
- Move safe-use review into a four-stage native first-run interface controlled with arrows and Enter.
- Add guided permission-mode and engine-path selection during first launch.
- Add two-phase setup persistence so agreement acceptance and completed onboarding are distinct states.
- Add `/setup` for reopening the guided system configuration later.
- Expose setup state through the core/native JSON-RPC contract.
- Preserve atomic installation, rollback, component verification, and existing user data without silently accepting terms.
- Extend the command-contract release gate so `/setup`, like every visible command, requires a compiled native handler.
- Add native first-run rendering, setup RPC, installer deferral, and no-magic-word regressions.

## 0.5.0-alpha.23

- Repair the native command registry so `/brain` can launch on Termux and desktop builds.
- Add a regression test tying implemented native handlers to advertised core commands.
- Replace the fragile offline mock response heuristic with a protocol-aware inspect → verify → report loop.
- Add an end-to-end architecture-task regression that must reach a final report before the cycle budget.
- Rebuild all native binaries and the bundled Python wheel from one release version.

## 0.5.0-alpha.22

- Added provider-independent Cognitive Core v3 and a structured loop:
  Orient, Decompose, Decide, Act, Observe, Verify, Reflect, Recover, Report.
- Added dependency-aware work graphs, focused work items, invariants, unknowns,
  evidence IDs, progress state, action criticism, and completion gates.
- Added failure taxonomy, no-progress detection, rejected-action detection, and
  material replanning.
- Expanded specialist manifests to architecture, exploration, implementation,
  debugging, testing, review, security, integration, performance,
  documentation, release, research, and orchestration roles.
- Added governed execution contracts for official external coding-agent CLIs.
- Fixed Termux bridge environment handling and alternating-line stream loss.
- Added `/brain`, native cognitive events, protocol 0.7, and component contract v2.

## 0.5.0-alpha.21

- Rebuilt narrow terminals around a permanent branded command header, phase
  rail, system map, task field, execution rail, and anchored composer.
- Replaced generic “Working…” output and unexplained cancelled turns with
  labeled lifecycle states and verified activity evidence.
- Moved agreement acceptance out of the full-screen workspace and into the
  installer/pre-interface setup boundary.
- Added first-class `nexus auth status|login|logout` commands for official
  Codex and Claude Code account flows, including Codex device authorization.
- Added native terminal support and cross-compilation for Linux, Termux,
  macOS, and Windows on amd64 and arm64.
- Added guided POSIX, Termux, and PowerShell installers with pre-mutation
  agreement, staged component verification, and `nexus` command activation.
- Added deterministic idle, working, provider, and approval render states plus
  mobile architecture regression tests.

## 0.5.0-alpha.20

- Replaced the narrow interface with the locked terminal-native Command Layer.
- Unified official coding-agent accounts, local Ollama, APIs, and offline mock
  under `/provider`.
- Added `/connections`, first-run safe-use acceptance, and a persistent review
  reminder.
- Added real interactive agent-loop approvals with repo/tool-scoped grants and
  deny-with-note steering.
- Bundled an optional, reversible JetBrains Mono Termux font.
- Added deterministic ANSI rendering and visual design QA evidence.

## 0.5.0-alpha.19

### Added

- Added `/btw QUESTION` and `/side QUESTION` for ephemeral, context-aware,
  tool-free questions that do not interrupt active work or enter saved history.
- Added bare `/btw` reopening of the most recent side answer.
- Added explicit Enter-to-steer and Tab-to-queue behavior during active work.
- Added a compact raw-text renderer for narrow Termux screens.

### Changed

- Searchable overlays now yield `/` to the global command composer instead of
  swallowing slash commands into their local filter.
- `/credentials` and `/connect` now open the active provider profile directly.
- Narrow screens now prioritize the transcript, active panel, and composer over
  decorative rails, borders, and idle telemetry.

### Fixed

- Fixed commands becoming trapped in Provider Studio filters.
- Fixed ordinary active-task follow-ups being queued without a visible choice.
- Fixed side-question failures incorrectly changing the main task phase.

## 0.5.0-alpha.18

### Added

- Added a unified native Provider Studio for inspecting, configuring, testing, activating, and removing provider profiles.
- Added named OpenAI-compatible provider profiles with custom endpoints, paths, timeout, headers, organisation/project IDs, authentication format, and TLS controls.
- Added `/provider-test`, `/provider-add`, and `/provider-remove` commands.
- Added live model catalogue metadata including source, context length, and capabilities.
- Added semantic live stages for thinking, reading, planning, editing, running, verification, recovery, and reporting.
- Added state-linked stage animation that remains still while idle.
- Added provider-profile and live-catalogue regression tests using a local HTTP service.

### Changed

- `/providers`, `/provider`, `/connect`, and `/credentials` now converge on one provider-management workflow.
- Provider lists now use display names and explicit readiness states rather than raw connected/not-connected text.
- Model selection shows catalogue source and capabilities where available.
- Provider adapters now honour configurable chat paths, model paths, headers, authentication header/prefix, request timeout, and TLS verification.
- Python fallback commands now recognise provider profile creation, removal, testing, and model selection without dead commands.

### Security

- Reject secret-bearing values from ordinary custom headers; credentials remain in the restricted credential store.
- Validate endpoint URL, path, timeout, header, and authentication settings before persistence.
- Restrict profile deletion to custom providers.


## 0.5.0-alpha.14

- Added exact core/native release, protocol, command-schema, and component-contract verification.
- Blocked mixed installations before the interface opens instead of exposing commands with missing handlers.
- Coupled the native Go binary to the versioned Python runtime so upgrades and rollbacks switch both components together.
- Added native command-handler coverage validation before TUI startup.
- Added `nexus components` and component integrity to `nexus health`.
- Preserved the Agent Hub, official authentication boundaries, external session mapping, and delegated-agent routing from alpha.13.

## 0.5.0-alpha.12

- Added real bounded multi-turn conversation context.
- Added adaptive fast chat and full engineering-agent routing.
- Added native session history restoration, browse/resume/fork pickers, and automatic session titles.
- Added live prompt queueing for ordinary, plan, and specialist turns.
- Added searchable `@` workspace context attachment and approved `!` shell input.
- Added concise notice-based feedback and typed workspace/input/session/tool/provider failures.
- Fixed duplicate assistant placeholders, stale startup identity, and advertised-but-unimplemented shortcuts.
- Added Python RPC and Go UI regression coverage for the complete interaction contract.
- Fixed standalone `Esc` consuming the next typed character on raw terminals.
- Ranked exact shallow `@file` matches ahead of generated or hidden files and excluded common tooling caches.
- Removed internal specialist labels from direct conversation replies.
- Fixed offline upgrade dependency reuse by resolving the previous runtime behind the active symlink.

## 0.5.0-alpha.11

- Added health reports with actionable repair hints.
- Added safe local repair and quarantine for unreadable sessions, damaged credential stores, and corrupt memory databases.
- Added redacted local crash reports and private support bundles.
- Added resilient configuration recovery and atomic configuration saves with backups.
- Added provider setup warnings before live task submission.
- Added tiny-terminal rendering that respects actual width and height.
- Added staged, rollback-aware Termux installation.
- Added Python, RPC, Go, privacy, path-traversal, and recovery regression tests.

## 0.5.0-alpha.10

- Added atomic multi-file transactions and content-addressed checkpoints.
- Added checkpoint restore/undo, session resume/fork, and model capability detection.
- Added native commands and JSON-RPC methods for reliability workflows.

## 0.5.0-alpha.9

- Added typed task classification and specialist routing.
- Added adaptive iteration and context budgets.
- Added context shaping, evidence ledgers, completion gates, and bounded recovery planning.

## 0.5.0-alpha.8

- Replaced idle telemetry prose with a task launchpad.
- Compressed the header and hid idle activity history.
- Preserved rich message, approval, recovery, and boot systems.

## 0.5.0-alpha.7

- Introduced the single-accent Forge Graphite hierarchy.
- Removed coloured background selections and reverse-video rows.

## 0.5.0-alpha.6

- Added the real state-backed pixel NEXUS boot sequence.

## 0.5.0-alpha.5

- Rebuilt the presentation layer around a balanced mobile console.

## 0.5.0-alpha.4

- Added labelled event rendering, provider recovery, evidence gates, and defensive tools.

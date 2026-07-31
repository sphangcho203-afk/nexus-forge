<p align="center">
  <img src="docs/assets/logo-mark.svg" width="92" alt="NEXUS FORGE pixel N mark">
  <img src="docs/assets/nexi-operator-source.png" width="188" alt="NEXI, the NEXUS operator mascot">
</p>

<p align="center">
  <img src="docs/assets/hero-alpha32.png" width="100%" alt="NEXUS FORGE Alpha.32 brand and actual Termux mission surface">
</p>

<p align="center">
  <strong>Provider-independent engineering intelligence for the terminal.</strong><br>
  Plan, execute, verify, recover, and report through one governed runtime.
</p>

<p align="center">
  <a href="#quick-start"><strong>Quick start</strong></a>
  · <a href="#system-architecture">Architecture</a>
  · <a href="#cognitive-kernel-v4">Cognitive core</a>
  · <a href="#provider-and-agent-bridges">Providers</a>
  · <a href="#command-deck">Commands</a>
  · <a href="RELEASE_NOTES.md">Release notes</a>
</p>

<p align="center">
  <img alt="Release" src="https://img.shields.io/badge/release-0.5.0--alpha.32-A970FF?style=for-the-badge&labelColor=0B0A10">
  <img alt="Python core" src="https://img.shields.io/badge/core-Python-22D3EE?style=for-the-badge&labelColor=0B0A10">
  <img alt="Go interface" src="https://img.shields.io/badge/interface-Go-67E8F9?style=for-the-badge&labelColor=0B0A10">
  <img alt="License" src="https://img.shields.io/badge/license-Apache--2.0-4ADE80?style=for-the-badge&labelColor=0B0A10">
</p>

> **Models propose. NEXUS governs. Tools execute. Evidence decides.**

NEXUS FORGE is an open-source terminal engineering agent for **Android/Termux, Linux, macOS, and Windows**. It connects cloud APIs, official coding-agent CLIs, local runtimes, typed tools, permissions, memory, checkpoints, and verification into one structured system.

It is not another chat wrapper with a shell button attached. NEXUS owns the execution loop around the model: task decomposition, action criticism, tool routing, approval boundaries, evidence collection, failure recovery, and completion gates.

---

## Why NEXUS exists

Most agent systems hand a model a prompt and hope the next tool call is sensible. NEXUS treats the model as one component inside a larger engineering runtime.

| Ordinary agent wrapper | NEXUS FORGE |
|---|---|
| Provider-specific workflow | One provider-independent task contract |
| Model decides when it is done | Evidence and verification gates decide completion |
| Repeats failed actions | Detects no-progress loops and materially replans |
| Raw tool access | Typed tools, permissions, checkpoints, and rollback |
| Hidden state | Visible focus, progress, observations, and recovery |
| Provider setup scattered across files | Branded Provider Control with test-before-activate |
| Interface features may drift from the core | Core/native command-contract verification at launch |

### Alpha.32 — honest product surface

Alpha.32 closes the gap between the public repository and the program people actually run:

- **Termux-first Mission Home** — portrait terminals now open the designed mission surface rather than falling into the sparse desktop transcript.
- **NEXI operator identity** — the pixel operator appears as a compact, stateful terminal presence and repository sticker, not as an unrelated reactor badge.
- **Semantic live work** — active missions show the request, current focus, todos, evidence, control state, and recent signals in one readable flow.
- **Distinct product states** — boot, idle, work, approval, recovery, and completion have separate layouts and language.
- **Honest repository media** — the screenshots below are rendered by the same Go UI package shipped in the release. Concept art is labelled as brand art and never presented as a literal terminal capture.
- **Live time and truthful telemetry** — timestamps redraw while idle; counts and state labels come from canonical mission state rather than decorative placeholders.

Cognitive Kernel v4, durable workflows, provider health, skills, memory, scoped authorization, and supervised native recovery remain part of the foundation. See [`RELEASE_NOTES.md`](RELEASE_NOTES.md).

### The product promise

- **One operating system for engineering agents.** Connect a provider without rebuilding the workflow around it.
- **Serious change control.** Strict, balanced, and autonomous modes define how workspace mutations are governed.
- **Proof before confidence.** A persuasive answer is not completion. NEXUS requires observed evidence.
- **Recovery as a system feature.** Failures are classified, recorded, and routed into targeted recovery instead of blind retry loops.
- **Local-first control.** Credentials stay with their provider or official CLI; NEXUS stores only the configuration required to operate.

---

## The interface you actually receive

These captures are produced from the **Alpha.32 Go renderer included in this repository**. They are not hand-drawn dashboard concepts.

<table>
<tr>
<td width="50%" valign="top"><strong>Boot sequence</strong><br><img src="docs/assets/actual/terminal-boot.png" alt="Actual NEXUS Alpha.32 boot sequence"></td>
<td width="50%" valign="top"><strong>Mission Home</strong><br><img src="docs/assets/actual/terminal-idle.png" alt="Actual NEXUS Alpha.32 Mission Home"></td>
</tr>
<tr>
<td width="50%" valign="top"><strong>Live mission</strong><br><img src="docs/assets/actual/terminal-working.png" alt="Actual NEXUS Alpha.32 live mission surface"></td>
<td width="50%" valign="top"><strong>Scoped approval</strong><br><img src="docs/assets/actual/terminal-approval.png" alt="Actual NEXUS Alpha.32 approval checkpoint"></td>
</tr>
</table>

The larger mascot artwork is the **brand identity**. The terminal uses a restrained text/pixel rendition so the product remains fast and legible on real phones. The same mission state drives both narrow Termux and wider desktop layouts.

---

## System architecture

<p align="center">
  <img src="docs/assets/architecture.svg" width="100%" alt="NEXUS FORGE architecture">
</p>

NEXUS is split into explicit layers so the provider never becomes the entire product:

1. **Native control surface** — the Go interface owns setup, provider control, permissions, activity, recovery, and operator interaction.
2. **Cognitive runtime** — the Python core owns task graphs, focus, critics, evidence, reflection, recovery, and reporting.
3. **Provider mesh** — cloud APIs, official coding-agent CLIs, local models, and the offline mock all receive the same governed task state.
4. **Typed tool fabric** — repository, file, Git, shell, HTTP, archive, system, and defensive-analysis tools execute through registered schemas.
5. **Control plane** — sessions, memory, credentials, permissions, checkpoints, and evidence persist independently of any single model.

The native interface and cognitive core communicate through newline-delimited JSON-RPC. At startup, NEXUS verifies that every advertised command has a real handler. A decorative command is treated as a component defect, not a feature.

Read the deeper design documents:

- [`docs/architecture-v0.5.md`](docs/architecture-v0.5.md)
- [`docs/cognitive-core-alpha22.md`](docs/cognitive-core-alpha22.md)
- [`docs/protocol-v0.5.md`](docs/protocol-v0.5.md)
- [`docs/permissions.md`](docs/permissions.md)
- [`docs/tools.md`](docs/tools.md)
- [`docs/LAUNCH_SURFACE_ALPHA29.md`](docs/LAUNCH_SURFACE_ALPHA29.md)
- [`docs/EXPERIENCE_ALPHA32.md`](docs/EXPERIENCE_ALPHA32.md)

---

## Canonical Mission Runtime + Cognitive Kernel v4

<p align="center">
  <img src="docs/assets/cognitive-loop.svg" width="100%" alt="NEXUS Cognitive Kernel v4 loop">
</p>

Alpha.26 introduced the hash-chained, append-only mission ledger. Alpha.28 builds Cognitive Kernel v4 and the durable workflow platform on top of that canonical state. The native interface, provider adapters, recovery system, and reports now consume one deterministic `MissionState` instead of reconstructing progress from transcript fragments. A mission can be replayed after restart and audited event by event.

Every connected provider receives the same structured state:

- task contract and observable done conditions
- dependency-aware work graph
- current focus and progress
- specialist doctrine
- workspace and repository context
- typed tool schemas
- observed tool results
- evidence ledger
- permission and checkpoint state
- recovery history
- completion requirements

The provider proposes one candidate action. NEXUS then:

1. validates the action and tool schema;
2. applies permission and approval policy;
3. creates a rollback checkpoint when required;
4. executes through the typed registry;
5. records the observation and evidence;
6. detects repetition or lack of progress;
7. requires fresh verification after workspace changes;
8. reflects, recovers, replans, or reports.

### Structured specialist system

NEXUS includes thirteen specialist manifests rather than a pile of renamed generic prompts:

`orchestrator` · `architect` · `repository explorer` · `implementation engineer` · `debugging engineer` · `test engineer` · `reviewer` · `security engineer` · `integration engineer` · `performance engineer` · `documentation engineer` · `release manager` · `research engineer`

Each specialist defines a mission, operating doctrine, preferred tools, evidence requirements, and expected deliverables.

---

## Product capabilities

### Cognitive kernel

- Typed task contracts, world models, proof obligations, and evidence-backed reports
- Fast, Standard, and Deep strategy profiles
- Durable dependency workflows with retries and write-scope locks
- Dependency-aware planning and focus selection
- Action critic for malformed, repeated, unsupported, or unsafe decisions
- Explicit observations, progress, reflection, and recovery
- Evidence IDs and independent completion gates
- Material replanning after failed strategies
- Ephemeral side questions with `/btw` without abandoning the active task

### Provider Control

- Protocol-first provider setup
- Endpoint, credential, model, test, and activation stages
- Test-before-activate enforcement
- Automatic quarantine of broken custom routes
- Safe fallback to the offline NEXUS Mock
- Unified `/connect`, `/credentials`, and `/providers` control centre

### Tool fabric

- Repository mapping and indexed context
- File reads, writes, patches, and atomic multi-file edits
- Shell, Git, archives, HTTP/search, and system inspection
- Dependency, permission, process, port, binary, and APK metadata
- Defensive security analysis scoped to authorized workspaces
- Checkpoints and rollback before meaningful changes

### Skills, memory, and extension

- Versioned skill manifests with declared steps and permissions
- Built-in repository-audit and release-readiness skills
- Working, episodic, semantic, procedural, and preference memory classes
- Provenance, source references, confidence, visibility, editing, and deletion

### Reliability

- Canonical mission state reconstructed from a versioned event ledger
- SHA-256 hash chaining detects tampered or truncated mission history
- Mission RPC endpoints for state, summaries, and event inspection
- Native mission surface for status, focus, progress, provider health, and ledger revision
- Versioned runtime installation and atomic upgrades
- Core/native compatibility verification
- Session ledger and crash-report quarantine
- Health, repair, support bundle, and component diagnostics
- Provider quota, authentication, timeout, permission, environment, and execution failure classification
- Offline mock path for testing the system without provider usage
- Launch-readiness gates through `nexus launch-check`

---

## Provider and agent bridges

NEXUS is provider-independent, not provider-hostile. It uses the right boundary for each engine.

| Engine type | Examples | Authentication ownership | NEXUS role |
|---|---|---|---|
| Compatible APIs | OpenAI-compatible, Anthropic, Gemini, OpenRouter-style endpoints | Provider API credential | Govern task state, tools, evidence, recovery, and reporting |
| Official coding-agent CLIs | Codex, Claude Code, Cursor, Hermes | Official CLI/account flow | Supply governed contracts, preserve bridge state, and record outcomes |
| Local runtimes | Ollama and compatible local backends | Local machine | Route local models through the same cognitive contract |
| Offline diagnostics | NEXUS Mock | None | Test interface, planner, tools, evidence, and reporting without paid usage |

External account passwords, OAuth cookies, and private model reasoning are not copied into NEXUS. Official CLI authentication remains owned by the official CLI.

> Provider names describe compatibility and do not imply partnership or endorsement.

---

## Quick start

### Android / Termux

```bash
pkg update -y
pkg install -y git python

git clone https://github.com/sphangcho203-afk/nexus-forge.git
cd nexus-forge
bash install-termux.sh

hash -r
nexus health
nexus
```

The installer performs package staging and component verification only. It does **not** demand a typed agreement. First launch opens the native **NEXUS Initialization** interface for safe-use review, permission mode, and engine selection.

### Linux and macOS

```bash
git clone https://github.com/sphangcho203-afk/nexus-forge.git
cd nexus-forge
bash install.sh

nexus health
nexus
```

### Windows PowerShell

```powershell
git clone https://github.com/sphangcho203-afk/nexus-forge.git
cd nexus-forge
.\install.ps1

nexus health
nexus
```

### Verify the cognitive system without provider usage

```bash
nexus run \
  "Inspect this repository, identify its architecture, and produce an evidence-backed report" \
  --provider mock \
  --model nexus-mock \
  --auto-approve \
  --json
```

---

## First-run flow

```text
PACKAGE VERIFIED
       ↓
NEXUS INITIALIZATION
       ↓
SAFE-USE REVIEW
       ↓
CHANGE CONTROL
  strict / balanced / autonomous
       ↓
ENGINE PATH
  offline / API provider / coding-agent CLI
       ↓
WORKSPACE READY
```

Reopen the guided system setup later with:

```text
/setup
```

---

## Command deck

Commands are presented alphabetically in the interface and documentation.

| Command | Purpose |
|---|---|
| `/activity` | Structured execution timeline |
| `/brain` | Cognitive loop, gates, specialists, and recovery policy |
| `/btw QUESTION` | Ask an ephemeral side question without interrupting the task |
| `/connect` | Open Provider Control |
| `/connections` | Official accounts, MCP tools, and service APIs |
| `/credentials` | Manage provider credentials through the secure control flow |
| `/debug TASK` | Root-cause debugging workflow |
| `/health` | Local reliability and component diagnostics |
| `/help` | Search the complete command system |
| `/changes` | Mission change surface and modified workspace state |
| `/evidence` | Evidence and verification records for the active mission |
| `/hub` | Select NEXUS Native, Codex, Claude Code, Cursor, or Hermes |
| `/mission` | Canonical mission status, strategy, focus, and blockers |
| `/models` | Live model selector |
| `/plan TASK` | Create or inspect a dependency-aware task graph |
| `/provider` | Inspect or switch the active engine |
| `/providers` | Add, test, activate, quarantine, restore, or delete providers |
| `/repair` | Safe local repair and quarantine workflow |
| `/review TASK` | Evidence-first review workflow |
| `/run TASK` | Execute the full governed engineering loop |
| `/setup` | Guided initialization and system configuration |
| `/skill SKILL` | Review and run a registered skill |
| `/skills` | Inspect registered skill manifests |
| `/team` | Specialist assignments and handoff state |
| `/test TARGET` | Focused testing and regression workflow |
| `/world` | Observed facts, unknowns, risks, and constraints |

CLI diagnostics:

```bash
nexus version
nexus components
nexus health
nexus brain
nexus evaluate
nexus auth status
nexus bridge list --json
```

---

## Repository map

```text
nexus-forge/
├── nexus/                  Python cognitive and execution core
├── ui-go/                  Native terminal interface
├── tests/                  Core and integration regressions
├── docs/                   Architecture, security, providers, and protocols
├── examples/               Provider and configuration examples
├── scripts/                Release, rendering, and smoke-test tooling
├── bin/                    Cross-platform native binaries
├── wheels/                 Bundled Python release wheel
├── install-termux.sh       Android / Termux installer
├── install.sh              Linux / macOS installer
└── install.ps1             Windows installer
```

---

## Security and change boundary

NEXUS security tooling is **local, defensive, authorized, and workspace-scoped**.

- Workspace-changing tools remain permission-gated unless autonomous mode is selected.
- Atomic edits create rollback checkpoints before commit.
- Credentials are stored with restrictive file permissions and redacted from reports.
- Broken provider profiles can be quarantined without deleting unrelated credentials.
- NEXUS does not provide credential theft, malware, persistence, evasion, authentication bypass, or attacks against third-party systems.

Read [`SECURITY.md`](SECURITY.md), [`docs/security.md`](docs/security.md), and [`docs/defensive-security.md`](docs/defensive-security.md).

---

## Release engineering

Each release is expected to pass:

- Python test suite
- Go test suite
- Go race detector and vet
- Core/native contract checks
- Native protocol smoke tests
- Wheel creation and isolated installation
- Cross-platform native compilation
- Archive integrity and checksum verification
- Secret and prohibited-file scanning

Exact alpha.31 verification results are recorded in [`BUILD_REPORT.md`](BUILD_REPORT.md).

---

## Current status

NEXUS FORGE is an **active alpha**. The architecture is real, the cross-platform package is installable, and the system is being hardened through physical Termux testing. It is not yet presented as production-stable.

### Honest alpha boundaries

- No orchestration system makes a model infallible. Review important changes.
- Provider quotas and account restrictions remain controlled by the provider.
- External coding-agent bridges retain private internal execution that NEXUS cannot fully inspect.
- Checkpoints cover named workspace files, not arbitrary external shell effects.
- Literal multiline editing in the native composer is still limited.
- Physical devices remain the final interaction checkpoint for every platform.

---

## Roadmap

- [x] Provider-independent cognitive contract
- [x] Native terminal interface and first-run experience
- [x] Provider quarantine and test-before-activate flow
- [x] Typed tools, permissions, checkpoints, and evidence gates
- [x] Termux, Linux, macOS, and Windows release packages
- [ ] Public CI and automated release attestations
- [x] Initial skill manifest and runner foundation
- [ ] Public plugin and tool SDK
- [ ] Rich task-graph and evidence viewers
- [ ] Expanded local-model lifecycle management
- [ ] Remote workspace and team mode
- [ ] Branded landing page and documentation portal
- [ ] Public beta stability milestone

---

## About NEXUS FORGE

NEXUS FORGE is an independent open-source project created to answer a simple question:

> What happens when the model is not treated as the whole agent, but as one reasoning engine inside a disciplined engineering system?

The project was built **from Android/Termux outward**, forcing portability, explicit dependencies, visible state, and honest handling of constrained environments from the beginning. The long-term goal is a serious open engineering runtime that can connect different providers without surrendering the product architecture to any one of them.

Created and maintained by [@sphangcho203-afk](https://github.com/sphangcho203-afk) and future contributors.

---

## Contributing

NEXUS is early enough that thoughtful contributions can still shape the architecture rather than merely decorate it.

- Read [`CONTRIBUTING.md`](CONTRIBUTING.md)
- Review [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md)
- Report security issues through [`SECURITY.md`](SECURITY.md)
- Start with architecture, provider, installer, testing, or documentation issues

When contributing, preserve the central rule: **do not advertise a command, provider, or tool unless the shipped implementation works and is tested.**

---

## License

Licensed under the [Apache License 2.0](LICENSE).

<p align="center">
  <img src="docs/assets/logo-mark.svg" width="54" alt="NEXUS FORGE">
</p>

<p align="center">
  <strong>NEXUS FORGE</strong><br>
  Engineering intelligence. Governed by evidence.
</p>

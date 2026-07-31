# NEXUS v0.5.0-alpha.25

NEXUS is an open-source, provider-independent terminal engineering agent for
Android Termux, Linux, macOS, and Windows. The native Go interface connects to
a Python cognitive, provider, tool, permission, memory, session, checkpoint,
bridge, and reliability core over newline-delimited JSON-RPC.

## Alpha.25: Native Product Flow

Alpha.25 replaces shell-script ceremony with a coherent installation and
first-run experience. Installers now verify and activate software only. They do
not accept an agreement, configure an account, or demand a typed magic word.
The first launch opens the native **NEXUS Initialization** interface for safe-use
review, permission mode, and engine selection. Existing users can reopen it
with `/setup`.

The release also retains **Cognitive Core v3**, where providers propose actions
and NEXUS owns execution intelligence.

```text
ORIENT → DECOMPOSE → DECIDE → ACT → OBSERVE
       → VERIFY → REFLECT → RECOVER → REPORT
```

The release adds:

- a dependency-aware task graph with active focus and observable done conditions
- a provider-independent cognitive state supplied to every connected model
- an action critic that rejects unknown tools, malformed actions, repeated
  failed decisions, unsupported completion, and missing verification
- evidence IDs, progress tracking, independent completion gates, and explicit
  modified-workspace state
- failure classification for permissions, timeouts, environment problems,
  authentication, quota, execution, and tool errors
- material replanning rather than blind repetition
- thirteen structured specialist manifests with missions, doctrine, tool
  priorities, and deliverables
- governed execution contracts for Codex, Claude Code, Cursor, and Hermes
- a Termux bridge fix that preserves Android/proot runtime variables
- a bridge stream fix that no longer discards alternating structured events
- `/brain` and `nexus brain` for inspecting the live cognitive policy
- native UI events for brain initialization, focus, critic decisions,
  observation, reflection, progress, recovery, and completion

First-run and installer behaviour is documented in `RELEASE_NOTES.md`.
The cognitive architecture remains documented in
[`docs/cognitive-core-alpha22.md`](docs/cognitive-core-alpha22.md).

## What “provider-independent brain” means

An OpenAI, Anthropic, Gemini, compatible API, or local model receives the same:

- task contract
- specialist doctrine
- work graph
- current focus
- workspace context
- tool schemas
- observed tool results
- evidence ledger
- recovery state
- completion requirements

The model returns one proposed action. NEXUS validates it, requests any required
approval, executes it through the typed registry, records the observation, and
decides whether another cycle, verification, recovery, or reporting is allowed.

## Install from the release archive

### Termux / Linux / macOS

```bash
unzip nexus-agent-v0.5.0-alpha.25.zip
cd nexus-agent
./install.sh
```

Direct Termux installer:

```bash
bash install-termux.sh
```

Using `bash` explicitly also works when Android mounts the Downloads folder with
execution disabled.

### Windows PowerShell

```powershell
Expand-Archive nexus-agent-v0.5.0-alpha.25.zip
cd nexus-agent
.\install.ps1
```

The installer stages a versioned Python runtime and matching native binary,
verifies the component contract, and preserves existing NEXUS data. It does
not accept terms or configure accounts. First launch opens the native NEXUS
Initialization interface for safe-use review, permission mode, and engine route.

```bash
hash -r
nexus version
nexus components
nexus health
nexus brain
nexus
```

## Main commands

```text
/brain          cognitive loop, gates, recovery policy, specialist structure
/setup          guided first-run and system configuration
/provider       official agent account, local model, API, or offline engine
/connections    official accounts, MCP tools, and service APIs
/providers      inspect and configure provider profiles
/models         live model selector
/hub            NEXUS Native, Codex, Claude Code, Cursor, or Hermes
/run TASK       full governed engineering loop
/plan TASK      dependency-aware task graph
/review TASK    evidence-first review
/debug TASK     root-cause workflow
/test TARGET    focused test and regression workflow
/btw QUESTION   ephemeral side question without interrupting the task
/activity       structured execution timeline
/health         local reliability and component checks
/repair         safe local recovery and quarantine
/help           searchable complete command system
```

The offline mock provider remains available for testing the interface and
agent pipeline without consuming provider usage.

## Tool and change boundary

NEXUS exposes typed tools for repository mapping, file reads and writes, atomic
multi-file edits, shell commands, Git state, archives, HTTP/search, system
information, defensive analysis, dependency inventory, permissions, ports,
binary/APK metadata, and checkpoints.

Workspace-changing tools remain permission-gated unless the operator selects
autonomous mode. Atomic edits create rollback checkpoints before commit.

## Official coding-agent bridges

External coding-agent authentication remains owned by each official CLI.
NEXUS does not copy account passwords, OAuth cookies, or private reasoning.

```bash
nexus auth status
nexus auth login codex --device-code
nexus auth login claude
nexus bridge list --json
```

Codex on native Termux may require the Linux ARM64 runtime package and a proot
resolver wrapper because upstream targets conventional Linux. Alpha.22 ensures
that a working wrapper remains executable from inside NEXUS rather than being
broken by a stripped subprocess environment.

## Reliability

```text
REQUEST
  → CONTRACT
  → WORK GRAPH
  → FOCUS
  → CANDIDATE ACTION
  → COGNITIVE CRITIC
  → APPROVAL
  → CHECKPOINT
  → TOOL EXECUTION
  → OBSERVATION
  → VERIFICATION
  → REFLECTION / RECOVERY
  → EVIDENCE-BACKED REPORT
```

Python tests, Go tests, race checks, static checks, smoke tests, wheel creation,
native cross-compilation, archive integrity, and checksums are run by the
release workflow. Exact results are recorded in `BUILD_REPORT.md`.

## Security boundary

Security tooling is local, defensive, and workspace-scoped. NEXUS does not
provide credential theft, malware, persistence, evasion, authentication bypass,
or attacks against third-party systems.

## Honest alpha limitations

- No model is made infallible by orchestration; review important changes.
- Provider quotas and account restrictions remain controlled by the provider.
- External bridges use their own tool systems; NEXUS governs the task prompt and
  records bridge state but cannot intercept every private internal decision.
- Checkpoints cover named workspace files, not arbitrary external shell effects.
- The native composer does not yet support literal multiline editing.
- Physical devices remain the final interaction checkpoint for each platform.

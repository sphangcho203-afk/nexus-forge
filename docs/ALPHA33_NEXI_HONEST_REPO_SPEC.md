# NEXUS FORGE Alpha.33 — NEXI Identity + Honest Repository

**Status:** implementation specification  
**Target release:** `0.5.0-alpha.33`  
**Branch:** `spec/alpha33-nexi-honest-repo`  
**Primary objective:** make the NEXUS character, logo, terminal experience, public repository, screenshots, language, and release claims describe one real product.

---

## 1. Why Alpha.33 exists

Alpha.32 established an honest product surface: public screenshots must be reproducible from the shipped renderer, compact terminals must open Mission Home, mission state must be semantic rather than transcript-only, and approvals must be scoped.

Alpha.33 finishes the identity and explanation layer.

The current product has five visible problems:

1. **NEXI is not yet a strong character system.** The compact terminal mascot is readable, but its silhouette, proportions, expression, and emotional presence are not distinctive enough to serve as the face of the project.
2. **The logo and mascot compete.** The geometric mark, terminal glyph, repository character, hero artwork, and sticker do not yet behave as a designed family with clear usage rules.
3. **The README is informative but front-loaded and dense.** It explains the architecture, yet a new user must work too hard to understand the product, the first-run journey, the trust model, and the real limitations.
4. **The terminal has correct information but inconsistent feeling.** Some states feel alive and mission-first, while others still resemble status dumps arranged around empty space.
5. **Truthfulness is documented but not fully automated.** Screenshots can be rendered from the real interface, but release gates do not yet fail automatically when documentation references stale version strings, missing captures, or concept art presented without labels.

Alpha.33 is therefore not a cosmetic mascot patch. It is an **identity, information architecture, terminal composition, and documentation integrity release**.

The governing rule is:

> **One identity. One renderer. One product story. Every public claim reproducible.**

---

## 2. Product outcomes

Alpha.33 succeeds when a person landing on the repository can understand the product within one minute, install it without interpreting internal architecture, recognize NEXI and the NEXUS mark at small sizes, and see screenshots that match the application they launch.

### 2.1 User-facing outcomes

A new visitor should immediately understand:

- what NEXUS is;
- who it is for;
- how it differs from a provider CLI or chat wrapper;
- what it does before, during, and after a mission;
- how permissions and provider credentials are governed;
- which screenshots are actual captures;
- what Alpha.33 can and cannot do;
- how to install, test, recover, and contribute.

A terminal user should experience:

- a calm, recognizable Mission Home;
- a NEXI presence that feels deliberate rather than decorative;
- a compact layout that remains readable with the software keyboard open;
- clear current state, next action, trust state, and available controls;
- approval and recovery flows that preserve emotional continuity;
- no giant unused black region caused by poor vertical composition;
- no hard-coded or stale timestamps;
- no mascot that becomes deformed at narrow widths.

### 2.2 Engineering outcomes

The release must provide:

- a versioned identity asset manifest;
- deterministic actual-screenshot generation;
- layout snapshots for supported terminal size classes;
- README integrity tests;
- asset ownership and licensing notes;
- explicit terminal and promotional mascot variants;
- a single semantic presentation model shared by Go and Python recovery UI;
- release gates that reject misleading or stale public media.

---

## 3. Scope boundaries

### In scope

- NEXI character system
- NEXUS product mark system
- terminal mascot rendition
- Mission Home visual composition
- live mission composition refinements
- approval, recovery, and completion presentation
- Command Deck refinement
- README rewrite and information architecture
- real screenshot pipeline
- public brand asset organization
- documentation integrity tests
- GitHub avatar, social preview, sticker, and monochrome assets
- responsive terminal-size rules
- accessibility and reduced-motion behaviour

### Out of scope

- inventing new model capabilities
- exposing private chain-of-thought
- adding providers merely for badge count
- replacing the mission runtime
- changing the core permission model unless required for presentation correctness
- copying Claude Code, Codex, or another product's exact character, wording, layout, or interaction design
- presenting concept renders as actual screenshots
- declaring stable `1.0`

Alpha.33 may refine how existing state is displayed. It must not fabricate state that the runtime does not own.

---

## 4. Identity architecture

NEXUS needs a hierarchy, not one image stretched into every context.

### 4.1 Primary product mark

The product mark represents the runtime, repository, binary, and project itself.

**Required properties:**

- recognizable at 16, 24, 32, 48, 96, and 256 pixels;
- readable in full colour and one colour;
- no glow required for recognition;
- no nuclear, explosive, hazard, or reactor silhouette;
- simple enough for a GitHub avatar and terminal header;
- visually compatible with the pixel wordmark without being a miniature illustration;
- must not depend on tiny internal lines that disappear on mobile.

**Required variants:**

- `logo-mark.svg` — primary vector mark;
- `logo-mark-mono.svg` — monochrome vector mark;
- `logo-mark-16.png`;
- `logo-mark-32.png`;
- `logo-mark-96.png`;
- `logo-mark-256.png`;
- `logo-mark-terminal.txt` — tiny terminal-safe representation;
- `social-avatar.png` — padded square avatar.

### 4.2 NEXI character

NEXI is the operator identity, not the product logo.

**Character role:**

- calm mission companion;
- observant and competent;
- warm without becoming childish;
- visually quiet during serious work;
- expressive through small state changes rather than constant animation.

**Canonical appearance:**

- anime-inspired pixel operator;
- violet hair or violet light accents;
- dark operator hoodie or compact suit;
- cyan signal details;
- simple headset, hood fins, or antenna shapes that form a distinctive silhouette;
- readable eyes and mouth at medium size;
- small NEXUS mark on clothing, not a giant chest billboard;
- no exaggerated body proportions in the terminal version;
- no resemblance to an existing copyrighted character.

**Character states:**

1. `ready` — calm, attentive, slight smile;
2. `orient` — eyes focused, small scanning indicator;
3. `plan` — thoughtful, plan glyph or subtle side panel;
4. `act` — confident, active signal lights;
5. `verify` — focused, evidence/check motif;
6. `approval` — neutral, waiting for operator decision;
7. `recover` — concerned but composed, recovery indicator;
8. `complete` — modest success expression, not confetti overload;
9. `offline` — dimmed, still recognizable;
10. `error` — clear fault state without panic imagery.

**Required variants:**

- `nexi-hero.png` — repository and landing-page art;
- `nexi-bust.png` — medium UI/promotional art;
- `nexi-sticker.png` — transparent sticker asset;
- `nexi-avatar.png` — compact profile image;
- `nexi-terminal-wide.txt` — wide terminal rendition;
- `nexi-terminal-compact.txt` — compact rendition;
- `nexi-terminal-micro.txt` — very narrow rendition;
- state files or a data-driven sprite map for the ten states above.

### 4.3 Pixel wordmark

The wordmark carries the public brand name.

**Required text:** `NEXUS FORGE`

**Rules:**

- structured pixel letterforms;
- strong `NEXUS`, quieter `FORGE`;
- violet primary with cyan secondary accent;
- legible without gradient;
- supplied in horizontal and stacked forms;
- no fake terminal screenshot embedded behind it;
- wordmark artwork must never replace the actual executable screenshot section.

### 4.4 Usage hierarchy

- GitHub avatar: primary product mark
- README hero: wordmark + NEXI + clearly labelled product screenshot
- terminal header: text name + tiny product mark only when width permits
- Mission Home: compact NEXI state
- live mission: NEXI appears only as a small state marker or is omitted when information density is high
- approvals: no large mascot; use a small neutral `approval` state
- crash/recovery: small `recover` state
- stickers/community art: NEXI sticker and pixel wordmark

The mascot must never displace operational information.

---

## 5. Terminal experience specification

### 5.1 Supported size classes

The renderer must explicitly classify terminal dimensions:

| Class | Width | Height | Behaviour |
|---|---:|---:|---|
| micro | `< 54` | any | text-first, micro NEXI, one-column summaries |
| compact | `54–79` | `< 32` | keyboard-aware Mission Home, reduced secondary telemetry |
| portrait | `54–79` | `>= 32` | full Mission Home with compact NEXI and two-column status rows where safe |
| standard | `80–119` | any | expanded mission timeline and side telemetry |
| wide | `>= 120` | any | full control surface with panels |

Width alone is not sufficient. The renderer must adapt when the software keyboard reduces height.

### 5.2 Mission Home composition

The Mission Home hierarchy must be:

1. **top status rail** — mission, engine, access, route, progress;
2. **welcome and readiness** — short, human, current;
3. **NEXI operator state** — compact and centered only when adequate height exists;
4. **starter actions** — BUILD, INSPECT, DEBUG;
5. **workspace and engine** — truthful current values;
6. **trust and loaded context** — compact summaries;
7. **recent activity** — visible only when space permits;
8. **Command Deck** — always reachable.

**Required behaviour:**

- clock redraws every second;
- status rail must not wrap into unreadable fragments;
- keyboard-open mode removes secondary telemetry before shrinking the input area;
- NEXI scales by state class rather than being clipped;
- the input cursor remains visible;
- the primary prompt never moves off-screen;
- active provider and workspace are never hidden behind decorative art;
- all displayed counts come from runtime state.

### 5.3 Live mission composition

The live surface prioritizes:

1. original mission objective;
2. current phase and focus;
3. plan/todo progression;
4. active tool or provider operation;
5. evidence and verification;
6. blocker or approval state;
7. recent signals;
8. next operator action.

**Presentation rules:**

- no private chain-of-thought;
- no endless raw provider stream by default;
- concise operational summaries only;
- tool actions use semantic verbs: `Read`, `Search`, `Patch`, `Run`, `Verify`, `Recover`;
- every ongoing operation has an interrupt path;
- elapsed time updates while the action is live;
- completed actions collapse into one readable line;
- repeated identical actions are grouped;
- large outputs show a summary and expandable detail path;
- success requires evidence, not a green colour alone.

### 5.4 Approval surface

An approval must show:

- exact requested operation;
- reason permission is required;
- scope: paths, command, host, provider, or mission;
- checkpoint availability;
- whether approval is one-time, mission-scoped, or repository-scoped;
- safe denial and redirect options;
- confirmation that no action occurred before approval.

NEXI uses the neutral `approval` state and remains visually secondary.

### 5.5 Recovery surface

Recovery must show:

- what failed;
- failure classification;
- what state was preserved;
- whether the workspace changed;
- available recovery paths;
- provider and route status;
- support-bundle path when created.

The surface must not dump a language runtime stack unless the operator explicitly requests details.

### 5.6 Completion surface

Completion must contain:

- requested outcome;
- what changed;
- verification performed;
- evidence summary;
- unresolved uncertainty;
- files or artifacts produced;
- rollback/checkpoint status;
- suggested next action only when meaningful.

NEXI may use the `complete` state, but the report remains the focus.

### 5.7 Command Deck

The Command Deck must be visually stable across states.

**Always available:**

- send;
- edit previous;
- command palette;
- file context;
- side question;
- interrupt/stop.

**State-specific hints:**

- idle: `/run`, `/providers`, `/mission`, `/help`;
- active: `/plan`, `/evidence`, `/activity`, `/pause`, `/btw`;
- approval: approve, deny, redirect;
- recovery: retry, switch route, restore checkpoint, support bundle;
- complete: report, diff, evidence, new mission.

Commands shown in the interface must exist in the command contract. Decorative commands remain release blockers.

---

## 6. Animation and motion rules

Terminal motion should create presence without wasting battery or causing flicker.

### Allowed motion

- live clock tick;
- subtle one-character status pulse;
- small scanning indicator during orient;
- todo selection movement;
- progress bar updates from real state;
- compact NEXI eye blink at low frequency when idle;
- state transition of two to four frames;
- boot sequence progress tied to actual modules.

### Prohibited motion

- continuous full-screen redraw solely for decoration;
- fake progress;
- random telemetry movement;
- long unskippable boot animation;
- mascot bounce during approvals or errors;
- rapid colour flashing;
- motion that delays access to the prompt.

### Reduced motion

`NEXUS_REDUCED_MOTION=1` and a settings toggle must disable nonessential animation while preserving live state and clock updates.

---

## 7. README information architecture

The Alpha.33 README must be rewritten into progressive disclosure.

### 7.1 Above the fold

Order:

1. primary product mark;
2. NEXUS FORGE wordmark;
3. one-line value proposition;
4. one honest actual terminal capture;
5. quick links;
6. release, platforms, licence, and status badges;
7. thirty-second explanation.

The hero may include NEXI, but the actual screenshot must be clearly identifiable and not composited in a way that implies fictional terminal features.

### 7.2 Required README sections

1. **What NEXUS is**
2. **What happens during a mission**
3. **The interface you actually receive**
4. **Why NEXUS exists**
5. **Core capabilities**
6. **Permissions and trust**
7. **Provider and coding-agent bridges**
8. **Quick start**
9. **First-run journey**
10. **Command Deck**
11. **Architecture**
12. **Failure and recovery**
13. **Privacy and credential boundaries**
14. **Supported platforms**
15. **Current limitations**
16. **Roadmap**
17. **Contributing**
18. **Security**
19. **Licence and attribution**

### 7.3 Writing rules

- explain terms before using them repeatedly;
- lead with outcomes, then architecture;
- avoid claims such as “does anything” or “most intelligent”;
- avoid unexplained internal protocol names above the fold;
- keep paragraphs under six lines where possible;
- use diagrams only when they clarify an actual system boundary;
- label provider compatibility without implying partnership;
- distinguish shipped, experimental, planned, and unsupported capability;
- include exact recovery commands for common failure paths;
- preserve honest alpha limitations.

### 7.4 Screenshot rules

Actual screenshots must:

- be generated from the packaged renderer;
- include the current release version;
- use deterministic fixture state;
- cover boot, idle, work, approval, recovery, and completion;
- be regenerated for every public release;
- be stored under `docs/assets/actual/<version>/` or updated atomically;
- include a machine-readable manifest with renderer commit and dimensions.

Concept and promotional art must:

- live under `docs/assets/brand/`;
- be labelled “brand art” or “concept illustration”;
- never appear beneath a heading claiming “actual interface”.

---

## 8. Repository asset structure

Target structure:

```text
docs/assets/
├── actual/
│   └── alpha33/
│       ├── terminal-boot.png
│       ├── terminal-idle-micro.png
│       ├── terminal-idle-portrait.png
│       ├── terminal-working.png
│       ├── terminal-approval.png
│       ├── terminal-recovery.png
│       ├── terminal-complete.png
│       └── manifest.json
├── brand/
│   ├── logo-mark.svg
│   ├── logo-mark-mono.svg
│   ├── wordmark-horizontal.svg
│   ├── wordmark-stacked.svg
│   ├── nexi-hero.png
│   ├── nexi-bust.png
│   ├── nexi-sticker.png
│   ├── nexi-avatar.png
│   ├── social-preview.png
│   └── LICENSE-ASSETS.md
├── terminal/
│   ├── nexi-wide.txt
│   ├── nexi-compact.txt
│   ├── nexi-micro.txt
│   └── states.json
└── diagrams/
    ├── architecture.svg
    ├── cognitive-loop.svg
    └── mission-lifecycle.svg
```

Legacy assets may remain for release history but must not remain the default README identity after Alpha.33.

---

## 9. Screenshot and documentation integrity system

### 9.1 Screenshot manifest

Each generated capture must record:

- release version;
- Git commit;
- renderer package version;
- fixture name;
- terminal dimensions;
- colour mode;
- reduced-motion setting;
- SHA-256 hash;
- generation timestamp;
- whether the capture is actual or promotional.

### 9.2 Automated checks

Add a release test that fails when:

- README release badge does not match package version;
- an actual screenshot is missing from the manifest;
- screenshot hashes do not match files;
- actual screenshots contain an older release string;
- README references missing assets;
- promotional artwork is located under `actual/`;
- an asset lacks licence/ownership metadata;
- a displayed command is absent from the command contract;
- the terminal fixture cannot render at micro, portrait, and standard sizes;
- generated screenshots differ unexpectedly from approved golden files.

### 9.3 Reproducible command

The repository must expose one command such as:

```bash
nexus-render release-media --version 0.5.0-alpha.33
```

or an equivalent script that generates all actual captures and the manifest without requiring provider credentials.

---

## 10. Accessibility and readability

### Colour

- critical status cannot rely only on colour;
- violet and cyan accents must meet usable contrast against the background;
- green success states include text or glyph confirmation;
- red failure states include explicit labels;
- monochrome mode remains functional.

### Text

- compact layouts avoid sentences longer than terminal width;
- headers do not truncate the state they name;
- terminal art never interrupts screen-reader-oriented text output mode;
- plain mode is available through an environment variable or setting;
- keyboard hints remain readable with custom Termux fonts.

### Motion

- reduced-motion support is mandatory;
- blinking is slow and optional;
- no rapid flashing.

---

## 11. Privacy, safety, and brand boundaries

- NEXI must be an original character and must not imitate a named existing character.
- Source prompts, design notes, and asset ownership should be recorded privately or in project documentation where appropriate.
- No user credential, provider account detail, personal email, token, or private repository name appears in public screenshots.
- Fixture data uses fictional workspaces and non-sensitive provider labels.
- Public art must not include third-party logos without need and attribution.
- Provider compatibility does not imply sponsorship.
- The character cannot be used to soften or obscure a dangerous approval. Risk language remains direct.

---

## 12. Implementation workstreams

### Workstream A — identity system

- finalize primary mark;
- design NEXI canonical character sheet;
- produce ten state expressions;
- produce terminal wide/compact/micro forms;
- create wordmark variants;
- create avatar, sticker, hero, and social-preview assets;
- write asset usage and licensing guide.

### Workstream B — terminal composition

- implement size-class classifier;
- implement keyboard-aware height adaptation;
- replace current NEXI art with approved state assets;
- refine Mission Home vertical rhythm;
- refine live mission grouping and collapse rules;
- refine approval/recovery/completion surfaces;
- stabilize Command Deck;
- add reduced motion and plain mode.

### Workstream C — presentation model

- centralize semantic UI state consumed by native and fallback interfaces;
- ensure timestamps, counts, route, trust, progress, and evidence are canonical;
- remove remaining decorative or inferred telemetry;
- add state-to-NEXI mapping;
- add grouped tool-event summaries.

### Workstream D — honest repository

- rewrite README information architecture;
- add first-run and recovery documentation;
- reorganize asset folders;
- generate actual Alpha.33 captures;
- label promotional art;
- add asset manifest and licence notes;
- update release notes and architecture links.

### Workstream E — release integrity

- add screenshot manifest generator;
- add README/version/asset checks;
- add terminal golden tests for all size classes;
- add command-contract documentation check;
- run clean packaged installation;
- run real Termux interaction pass;
- publish only after physical capture comparison.

---

## 13. Test matrix

### Character and assets

- primary mark readable at 16 px;
- monochrome mark recognizable;
- NEXI silhouette recognizable at terminal micro size;
- no state exceeds its allocated terminal width;
- transparent sticker has clean edges;
- social preview remains readable on mobile;
- all assets have ownership metadata.

### Terminal renderer

- micro layout: `48x24`;
- compact keyboard-open layout: `72x20`;
- portrait layout: `72x36`;
- standard layout: `100x32`;
- wide layout: `140x42`;
- live clock advances;
- prompt remains visible;
- NEXI does not overlap text;
- Mission Home does not leave avoidable dead space;
- approval choices remain visible;
- recovery works without a stack dump;
- completion includes evidence and uncertainty.

### Documentation

- all links valid;
- install commands tested from a clean environment;
- version references synchronized;
- screenshot manifest valid;
- no secret-shaped fixture content;
- actual screenshots reproduce;
- concept art labelled;
- limitations present.

### Device acceptance

On a real Termux device:

1. install Alpha.33 from the release archive;
2. launch with keyboard closed;
3. confirm boot and Mission Home;
4. open keyboard and confirm adaptive layout;
5. submit inspection mission;
6. submit modifying mission and confirm scoped approval;
7. deny once and verify no workspace change;
8. approve once and verify mission resumes;
9. trigger provider failure and confirm recovery choices;
10. complete a mock mission;
11. exit and confirm terminal restoration;
12. compare physical screenshots with repository actual captures.

---

## 14. Release-blocking acceptance gates

Alpha.33 cannot ship unless all are true:

1. NEXI has approved hero, avatar, sticker, and three terminal variants.
2. The primary mark is recognizable at 16 px and in monochrome.
3. Mission Home works at micro, compact keyboard-open, portrait, standard, and wide sizes.
4. The clock updates while idle.
5. The prompt remains visible when the software keyboard is open.
6. NEXI never overlaps operational content.
7. Live mission state shows objective, phase, plan, active action, proof, and next checkpoint.
8. Approval shows operation, reason, scope, and safe decisions.
9. Recovery hides runtime internals by default and preserves session/workspace state.
10. Completion reports verification and unresolved uncertainty.
11. README actual screenshots are generated from the packaged renderer.
12. Screenshot manifests and hashes pass.
13. Promotional art is clearly labelled.
14. README version, package version, native version, and protocol contract agree.
15. Every visible command exists.
16. Clean installation, health, evaluation, and mock mission pass.
17. Go tests, race detector, vet, Python tests, and compile checks pass.
18. Credential and secret scans pass.
19. Real Termux keyboard-open and keyboard-closed interaction passes.
20. Public release notes state limitations honestly.

Any failed gate blocks publication. A prettier README is not permission to ship a broken interface.

---

## 15. Definition of done

Alpha.33 is done when:

- NEXUS has a coherent product mark and original NEXI character family;
- the terminal uses a polished, size-aware NEXI rendition;
- the README explains the complete product journey from first launch through recovery;
- every actual screenshot comes from the released renderer;
- concept art and actual UI cannot be confused;
- the repository feels designed without becoming dishonest;
- the terminal feels alive without hiding technical truth;
- a real Termux user sees substantially the same product represented on GitHub;
- all release gates pass from the packaged artifact.

The intended feeling is:

> **NEXUS is calm, intelligent, alive, and governed. NEXI gives the system a face; evidence gives it credibility.**

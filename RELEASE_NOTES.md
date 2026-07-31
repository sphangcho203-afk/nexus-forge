# NEXUS 0.5.0-alpha.25 — Native First Run

Alpha.25 turns installation and first launch into one coherent product flow.
The installer now installs and verifies software only. It does not ask the user
to type a magic word and it does not record agreement acceptance on the user's
behalf.

## Product flow

```text
INSTALL
  → VERIFY PACKAGE
  → STAGE CORE + NATIVE UI
  → VERIFY COMPONENT CONTRACT
  → ACTIVATE ATOMICALLY
  → LAUNCH NEXUS
  → NATIVE INITIALIZATION
```

The first launch opens a four-stage full-screen interface:

1. **Welcome** — explains what setup will configure.
2. **Safe use** — reviews repository, account, review, and permission boundaries.
3. **Change control** — selects strict, balanced, or autonomous permissions.
4. **Engine path** — starts offline, opens Provider Control, or opens Agent Hub.

Navigation uses the same interface grammar as the rest of NEXUS: arrows,
Enter, and Escape. No shell-only agreement ceremony remains.

## Setup integrity

- Agreement acceptance and setup completion are separate persisted states.
- The installer never writes either state.
- Setup state is stored privately and atomically.
- `/setup` reopens the guided configuration later.
- Headless environments retain an explicit yes/no fallback through
  `nexus setup`; ordinary `nexus` launches the native experience.

## No decorative commands

The core/native command contract now includes `/setup`. Startup is blocked if
the Python core advertises any command the compiled interface cannot execute,
or if the interface expects a command the core does not advertise.

## Compatibility

- Cognitive Core: `NEXUS_COGNITIVE_CORE_V3`
- RPC protocol: `0.7`
- Component contract: `nexus-component-contract-v2`
- Existing credentials, provider profiles, sessions, memory, permissions,
  checkpoints, and bridge logins are preserved.

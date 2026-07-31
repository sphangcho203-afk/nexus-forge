# Clarity contract in alpha.17

Alpha.17 defines one user-facing grammar for conversation, failures, provider settings, help, and terminal labels.

## Message roles

- **Request**: text submitted by the user.
- **NEXUS**: direct or agent-assisted response.
- **System**: concise state change that affects the next action.
- **Tool**: bounded workspace action with a visible result.

Internal orchestration events do not become chat messages.

## Provider failures

A provider failure is shown once, inside the failed response card. The interface does not open another panel automatically.

```text
Provider unavailable

The selected provider could not complete this request.

/provider      switch provider or model
/credentials   edit key, endpoint, or model
/retry         repeat the request
/help          browse commands
```

## Provider controls

`/provider` chooses the active route. `/credentials` manages provider configuration. `/recovery` is an optional advanced deck.

## Help

`/help` opens a filterable command guide. Each row includes the command, argument hint, description, and category. Enter inserts the selected command into the composer; it does not execute it.

## Visual hierarchy

The ordinary interface uses neutral terminal colours plus one identity accent. Green, amber, and red are reserved for success, attention, and failure. Selection uses a marker and spacing rather than filled colour blocks.

Termux owns the installed font family. NEXUS does not overwrite user terminal configuration.

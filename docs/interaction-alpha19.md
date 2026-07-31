# Interaction Reset in alpha.19

Alpha.19 defines one input-routing contract for the native Termux interface.

## Global routing

- `/` belongs to the command composer. In a searchable deck it closes the deck
  and opens command search. Secret and free-text editors keep literal slashes.
- Enter sends while idle.
- Enter during active work stops the current turn and runs the correction next.
- Tab during active work leaves the current turn alone and queues a later turn.
- Ctrl+C explicitly cancels active work.

## Quick side questions

`/btw QUESTION` sends a bounded copy of the current conversation to the active
provider with a tool-free, concise side-question system prompt. The request:

- does not cancel, pause, or mutate the active task;
- does not emit task lifecycle events;
- does not append its question or answer to session history;
- appears in a dismissible panel marked `ephemeral · not saved`;
- can be reopened with bare `/btw`;
- can also be invoked with `/side QUESTION`.

## Narrow-terminal layout

At normal phone widths the UI renders:

1. one state and route header;
2. the raw Request/NEXUS transcript;
3. at most one active command, provider, or side-question panel;
4. one composer line and a context-sensitive shortcut footer.

The desktop stage rail remains available on wider screens and in details mode.

## Provider flow

- `/providers` opens the complete profile list.
- `/credentials` and `/connect` open settings for the active provider.
- `/models` opens the model selector for the active provider.
- Pressing `/` from a provider list returns directly to command search.

## Regression coverage

The Python RPC tests prove that side questions are discoverable, return an
ephemeral response, use the public RPC method, and leave resumed session history
unchanged. Go tests cover slash escape, side-panel transcript isolation, compact
rendering, steer priority, command integrity, and the full existing UI suite.

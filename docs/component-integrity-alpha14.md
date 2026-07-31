# Component integrity in alpha.14

## Failure prevented

A NEXUS installation previously had two independently replaceable executables:

1. the Python package under `~/.nexus/venv`;
2. the native interface under `~/.nexus/bin/nexus-ui`.

A partial upgrade could replace only the Python package. The newer core then advertised commands unknown to the older interface. The interface remained usable enough to open, but failed when those commands were selected.

## New release contract

The native client sends the following during `initialize`:

- `protocolVersion`;
- client release version;
- command-schema SHA-256;
- component-contract identifier.

The core requires exact equality. The native client independently validates the values returned by the core. The interface also verifies that every command returned by `commands.list` has a compiled handler.

## Runtime coupling

The installer stores the authoritative native interface at:

```text
~/.nexus/venv/libexec/nexus-ui
```

`~/.nexus/venv` is an atomic symlink to a versioned runtime. The native interface and Python package therefore move as one unit. A compatibility copy remains at `~/.nexus/bin/nexus-ui`, but launcher precedence always favours the runtime-coupled component.

## User recovery

```text
nexus components
nexus health
```

When only a stale native component is available, plain `nexus` exits before full-screen mode with a concise reinstall instruction. Headless diagnostic commands remain available.

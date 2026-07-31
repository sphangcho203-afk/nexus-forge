# ADR 0001: Go UI with Python core

Status: accepted for v0.5.

## Context

The v0.4 prompt-toolkit UI proved provider and Termux installation flows, but mobile keyboard behaviour and interface evolution were tightly coupled to Python UI internals. The provider/tool core itself remained useful.

## Decision

Use a native Go terminal UI and retain the Python core. Connect them with versioned JSON-RPC over stdio.

## Consequences

- Stable Python functionality is reused.
- UI and core can be tested separately.
- Native binaries are platform-specific and must be selected by the installer.
- Protocol compatibility becomes an explicit product contract.

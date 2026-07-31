# Provider Studio and Live Stages in alpha.18

## Goal

Provider configuration must be discoverable from the terminal, reversible, and testable before a developer entrusts work to it. Runtime activity must communicate meaning rather than decorate the screen.

## Provider profile model

Each profile may define:

- provider protocol type;
- display name;
- API base URL;
- credential environment name;
- default model;
- model-catalogue and chat paths;
- timeout from 5 to 600 seconds;
- non-secret HTTP headers;
- organisation and project IDs;
- TLS verification;
- authentication header and prefix.

Credentials remain in the credential store. Secret-bearing headers such as `Authorization` and `x-api-key` are rejected from the ordinary headers map.

## Native workflow

`/providers`, `/provider`, and `/credentials` open Provider Studio. `/provider-add`, `/provider-remove`, and `/provider-test` support direct command workflows.

A connection test checks the configured model catalogue and reports state, category, model count, latency, and timestamp. Tests do not silently activate a profile.

## Live models

Gemini, OpenAI-compatible providers, OpenRouter-compatible gateways, Anthropic-compatible endpoints, Ollama, and LM Studio are queried through their configured catalogue surface. When a provider does not expose a catalogue, NEXUS keeps the configured model selectable and marks its source as configured rather than pretending it was discovered live.

## Semantic live stages

The native renderer maps structured core events to user-facing stages:

| Stage | Purpose |
|---|---|
| THINK | provider/model reasoning request |
| READ | repository context and file inspection |
| PLAN | task classification, contracts, and strategy |
| EDIT | atomic file changes |
| RUN | shell, Git, build, and execution tools |
| VERIFY | tests, checks, and evidence gates |
| RECOVER | bounded strategy revision after failure |
| REPORT | final evidence-backed response |

Animations are state-linked. Idle interfaces remain still.

# Providers

Use `/connect` inside the full-screen interface to add a provider credential. The key is entered through a masked field, saved locally, tested through model discovery and never printed intentionally.

NEXUS checks credentials in this order:

1. `~/.config/nexus/auth.json`
2. conventional environment variable

Live catalogue support is implemented for Gemini, Ollama and OpenAI-compatible `/models` endpoints. Anthropic uses a configured/default model identifier.

# NEXUS Alpha.6 Boot System

The alpha.9 startup sequence is rendered by the native Go interface and uses factual initialization data collected before the main console opens.

## Visual phases

1. **Pixel assembly** — the original five-row NEXUS wordmark is revealed column by column.
2. **Scan pass** — a restrained highlight traverses the completed mark.
3. **Startup trace** — real measured initialization stages are revealed.
4. **Ready handoff** — the active provider/model is displayed and the screen collapses into the normal console.

## Recorded stages

- Core process linkage.
- JSON-RPC protocol negotiation.
- Provider route loading.
- Session creation.
- Command-registry loading.
- Workspace probing.
- Capability-map loading.

Each row records its actual duration and status. No synthetic percentage is shown.

## Controls

- `Esc` or `Enter`: skip the remaining animation.
- `Ctrl+C`: exit safely.
- `/boot`: replay the same trace after launch.

## Motion profiles

- `full`: complete assembly, scan, staged trace, and ready pulse.
- `reduced`: shortened assembly and faster trace.
- `off`: no boot animation.

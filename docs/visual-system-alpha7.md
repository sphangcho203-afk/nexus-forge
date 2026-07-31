# Alpha.8 visual system

## Principle

Ordinary state should never compete with task content. NEXUS uses one identity accent and neutral structure. Green, amber, and red are semantic signals rather than decoration.

## Default palette

- Primary: warm neutral white.
- Secondary: graphite grey.
- Border: dark graphite.
- Accent: muted metal/gold.
- Success: muted green, only when success is factual.
- Warning: muted amber, only when attention is required.
- Failure: muted red, only when a failure exists.

## Forbidden patterns

- Coloured background boxes.
- Reverse-video selection blocks.
- Multiple decorative accents on one line.
- Different colours for ordinary shortcut keys.
- Colour as the only indicator of state.
- Unlabelled numbers or identifiers in the normal view.

## Selection

Selected rows use:

1. A visible `▸` marker.
2. Primary text weight.
3. Stable alignment.

No background fill is used.

## Font ownership

The terminal emulator owns the font family. NEXUS must remain premium and readable through hierarchy, spacing, glyph choice, and ANSI weight rather than assuming it can install or switch fonts.

package ui

import (
	"fmt"
	"strings"
)

type terminalSizeClass string

const (
	sizeMicro    terminalSizeClass = "micro"
	sizeCompact  terminalSizeClass = "compact"
	sizePortrait terminalSizeClass = "portrait"
	sizeStandard terminalSizeClass = "standard"
	sizeWide     terminalSizeClass = "wide"
)

func classifyTerminal(width, height int) terminalSizeClass {
	switch {
	case width < 54 || height < 18:
		return sizeMicro
	case height < 38:
		// Android's software keyboard often leaves a normal column count while
		// sharply reducing rows. Height therefore wins over width here.
		return sizeCompact
	case width < 80:
		return sizePortrait
	case width < 120:
		return sizeStandard
	default:
		return sizeWide
	}
}

func nexiState(m *Model) (label, glyph string, color uint8) {
	status := strings.ToUpper(defaultText(m.MissionStatus, "READY"))
	phase := strings.ToUpper(strings.TrimSpace(m.Phase))
	switch {
	case m.LastFailure != nil || strings.Contains(status, "FAILED") || strings.Contains(phase, "ERROR"):
		return "RECOVERY", "↻", 203
	case strings.Contains(phase, "APPROVAL") || strings.Contains(phase, "WAIT") || status == "PAUSED":
		return "OPERATOR DECISION", "?", 214
	case status == "COMPLETED" || phase == "DONE" || strings.Contains(phase, "REPORT"):
		return "VERIFIED", "✓", 84
	case strings.Contains(phase, "VERIFY") || strings.Contains(phase, "TEST"):
		return "VERIFYING", "✓", 84
	case strings.Contains(phase, "ACT") || strings.Contains(phase, "TOOL"):
		return "EXECUTING", "◆", 214
	case strings.Contains(phase, "PLAN") || strings.Contains(phase, "THINK"):
		return "PLANNING", "◇", 141
	case strings.Contains(phase, "ORIENT") || strings.Contains(phase, "CONTEXT"):
		return "ORIENTING", "◌", 45
	case strings.Contains(strings.ToUpper(m.ProviderHealth), "OFFLINE"):
		return "OFFLINE", "○", 245
	default:
		return "READY", "●", 84
	}
}

func xtermForeground(index uint8) string {
	return fmt.Sprintf("\x1b[38;5;%dm", index)
}

func xtermBackground(index uint8) string {
	return fmt.Sprintf("\x1b[48;5;%dm", index)
}

func nexiPixelCell(top, bottom uint8, scale int) string {
	if scale < 1 {
		scale = 1
	}
	if top == 0 && bottom == 0 {
		return strings.Repeat(" ", scale)
	}
	if top == 0 {
		return xtermForeground(bottom) + strings.Repeat("▄", scale) + reset
	}
	if bottom == 0 {
		return xtermForeground(top) + strings.Repeat("▀", scale) + reset
	}
	return xtermForeground(top) + xtermBackground(bottom) + strings.Repeat("▀", scale) + reset
}

func nexiPixelPortrait(scale int) []string {
	rows := make([]string, 0, len(nexiPixelMatrix)/2)
	for y := 0; y < len(nexiPixelMatrix); y += 2 {
		top := nexiPixelMatrix[y]
		bottom := [16]uint8{}
		if y+1 < len(nexiPixelMatrix) {
			bottom = nexiPixelMatrix[y+1]
		}
		var line strings.Builder
		for x := range top {
			line.WriteString(nexiPixelCell(top[x], bottom[x], scale))
		}
		rows = append(rows, line.String())
	}
	return rows
}

func nexiMicroPortrait(m *Model, frame int, p palette) []string {
	label, glyph, _ := nexiState(m)
	pulse := "◇"
	if m.Motion == "full" && frame%4 == 1 {
		pulse = "◆"
	}
	return []string{
		p.info + "      " + pulse + reset,
		p.brand + bold + "   ╭╲╭───╮╱╮" + reset,
		p.primary + bold + "   │  ◕ ◕  │" + reset,
		p.brand + bold + "   ╰── ᴗ ──╯" + reset,
		p.info + bold + "   " + glyph + " NEXI // " + label + reset,
	}
}

func nexiTerminalLines(m *Model, width, height, frame int, p palette) []string {
	class := classifyTerminal(width, height)
	if class == sizeMicro || width < 44 || height < 12 {
		rows := nexiMicroPortrait(m, frame, p)
		for index := range rows {
			rows[index] = centerANSI(rows[index], width)
		}
		return rows
	}

	scale := 1
	if width >= 68 && height >= 28 {
		scale = 2
	}
	rows := nexiPixelPortrait(scale)
	for index := range rows {
		rows[index] = centerANSI(rows[index], width)
	}
	label, glyph, accent := nexiState(m)
	pulse := glyph
	if m.Motion == "full" && m.Busy && frame%4 == 1 {
		pulse = "◇"
	}
	stateLine := centerANSI(
		xtermForeground(accent)+bold+pulse+reset+p.info+bold+" NEXI"+reset+p.ghost+" // "+label+reset,
		width,
	)
	return append(rows, stateLine)
}

func nexiSignalLines(width int, label, glyph string, accent uint8, p palette) []string {
	rows := []string{
		p.info + "◇" + reset,
		p.brand + bold + "◢ " + reset + p.primary + "◕ ᴗ ◕" + reset + p.brand + bold + " ◣" + reset,
		xtermForeground(accent) + bold + glyph + " NEXI // " + label + reset,
	}
	for index := range rows {
		rows[index] = centerANSI(rows[index], width)
	}
	return rows
}

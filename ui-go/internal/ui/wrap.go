package ui

import (
	"strings"
	"unicode"
)

// WrapText wraps text without allowing long unbroken tokens to escape the viewport.
// Width is rune-based in the dependency-free vertical slice. The Bubble Tea renderer
// will replace this with wcwidth-aware measurement in the next component milestone.
func WrapText(text string, width int) []string {
	if width < 1 {
		width = 1
	}
	var lines []string
	for _, paragraph := range strings.Split(strings.ReplaceAll(text, "\t", "    "), "\n") {
		if paragraph == "" {
			lines = append(lines, "")
			continue
		}
		var current []rune
		lastSpace := -1
		flush := func(cut int) {
			line := strings.TrimRightFunc(string(current[:cut]), unicode.IsSpace)
			lines = append(lines, line)
			remaining := append([]rune(nil), current[cut:]...)
			for len(remaining) > 0 && unicode.IsSpace(remaining[0]) {
				remaining = remaining[1:]
			}
			current = remaining
			lastSpace = -1
			for i, rn := range current {
				if unicode.IsSpace(rn) {
					lastSpace = i
				}
			}
		}
		for _, rn := range []rune(paragraph) {
			current = append(current, rn)
			if unicode.IsSpace(rn) {
				lastSpace = len(current) - 1
			}
			for len(current) > width {
				cut := width
				if lastSpace > 0 && lastSpace <= width {
					cut = lastSpace
				}
				flush(cut)
			}
		}
		if len(current) > 0 {
			lines = append(lines, strings.TrimRightFunc(string(current), unicode.IsSpace))
		}
	}
	if len(lines) == 0 {
		return []string{""}
	}
	return lines
}

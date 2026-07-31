package ui

import (
	"strings"
	"testing"
)

func TestTinyTerminalUsesBoundedLayout(t *testing.T) {
	model := NewModel("/tmp/project", "mock", "nexus-mock", nil)
	model.SkipBoot()
	rendered := Render(model, 24, 9, 0)
	rows := strings.Split(strings.TrimSuffix(rendered, "\r\n"), "\r\n")
	if len(rows) != 9 {
		t.Fatalf("expected 9 rows, got %d", len(rows))
	}
	for _, row := range rows {
		if visibleLen(row) > 24 {
			t.Fatalf("row exceeds width: %q", stripANSI(row))
		}
	}
}

func TestHardeningCommandsAreAvailableInFallback(t *testing.T) {
	model := NewModel("/tmp/project", "mock", "nexus-mock", nil)
	for _, name := range []string{"/health", "/repair", "/support"} {
		if _, ok := model.FindCommand(name); !ok {
			t.Fatalf("missing fallback command %s", name)
		}
	}
}

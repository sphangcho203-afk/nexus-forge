package ui

import "testing"

func TestWrapTextNeverEscapesWidth(t *testing.T) {
	lines := WrapText("ThisIsAnExtremelyLongTokenWithoutSpaces and ordinary words", 12)
	if len(lines) < 3 {
		t.Fatalf("expected wrapped lines, got %v", lines)
	}
	for _, line := range lines {
		if len([]rune(line)) > 12 {
			t.Fatalf("line exceeds width: %q", line)
		}
	}
}

func TestCommandDeckNavigationWraps(t *testing.T) {
	model := NewModel("/tmp/project", "mock", "nexus-mock", nil)
	model.InsertRune('/')
	if !model.CommandOpen {
		t.Fatal("slash should open commands")
	}
	model.SelectCommand(-1)
	if model.CommandIndex != len(model.Commands)-1 {
		t.Fatalf("expected wrapped selection, got %d", model.CommandIndex)
	}
	selected, ok := model.SelectedCommand()
	if !ok || selected.Name != "/workspace" {
		t.Fatalf("unexpected selection: %#v", selected)
	}
}

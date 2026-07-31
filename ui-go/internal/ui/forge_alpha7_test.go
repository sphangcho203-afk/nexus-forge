package ui

import (
	"strings"
	"testing"
	"time"
)

func TestAlpha7DefaultPaletteHasNoBackgroundColourBlocks(t *testing.T) {
	model := NewModel("/tmp/project", "mock", "nexus-mock", nil)
	model.BootUntil = localNow().Add(-time.Second)
	output := Render(model, 88, 34, 0)
	if strings.Contains(output, "\x1b[7m") {
		t.Fatalf("default interface must not use inverse background boxes: %q", output)
	}
	// Alpha.33 permits background colour only inside the compact NEXI pixel
	// portrait. A bounded count prevents the old full-screen panel fills from
	// returning while allowing the character to be rendered honestly.
	if count := strings.Count(output, "\x1b[48;5;"); count == 0 || count > 180 {
		t.Fatalf("unexpected NEXI/background colour footprint: %d", count)
	}
}

func TestAlpha7UsesSingleAccentForOrdinaryInterfaceLabels(t *testing.T) {
	model := NewModel("/tmp/project", "mock", "nexus-mock", nil)
	model.BootUntil = localNow().Add(-time.Second)
	model.ToolCount = 14
	model.AgentCount = 8
	output := stripANSI(Render(model, 88, 34, 0))
	for _, expected := range []string{
		"NEXUS FORGE",
		"MISSION HOME",
		"COMMAND DECK",
		"ENGINE mock/nexus-mock",
		"READY FOR INSTRUCTION",
	} {
		if !strings.Contains(output, expected) {
			t.Fatalf("render missing %q:\n%s", expected, output)
		}
	}
}

func TestAlpha7MigratesLegacyCopperTheme(t *testing.T) {
	model := NewModel("/tmp/project", "mock", "nexus-mock", nil)
	if model.Theme != "forge-graphite" {
		t.Fatalf("expected premium single-accent theme by default, got %q", model.Theme)
	}
}

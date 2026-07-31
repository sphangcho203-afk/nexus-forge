package ui

import (
	"strings"
	"testing"
	"time"
)

func TestAlpha8IdleSurfaceIsVisualAndNotTelemetryProse(t *testing.T) {
	model := NewModel("/tmp/project", "mock", "nexus-mock", nil)
	model.BootUntil = localNow().Add(-time.Second)
	output := stripANSI(Render(model, 88, 34, 0))
	for _, expected := range []string{"READY FOR INSTRUCTION", "BUILD", "INSPECT", "DEBUG", "NEXI // OPERATOR CORE"} {
		if !strings.Contains(output, expected) {
			t.Fatalf("missing %q:\n%s", expected, output)
		}
	}
	for _, forbidden := range []string{"SYSTEM STATUS", "CAPABILITIES", "indexed files", "ACTIVITY BUS", "SYSTEM LATTICE"} {
		if strings.Contains(output, forbidden) {
			t.Fatalf("retired clutter %q remains:\n%s", forbidden, output)
		}
	}
}

func TestAlpha8IdleHidesActivityRailUntilUseful(t *testing.T) {
	model := NewModel("/tmp/project", "mock", "nexus-mock", nil)
	model.BootUntil = localNow().Add(-time.Second)
	model.AddActivity("SYSTEM", "boot", "READY", "linked", "")
	output := stripANSI(Render(model, 88, 34, 0))
	if strings.Contains(output, "── ACTIVITY") {
		t.Fatalf("idle activity rail should stay hidden:\n%s", output)
	}
	model.Details = true
	output = stripANSI(Render(model, 88, 34, 0))
	if !strings.Contains(output, "ACTIVITY") {
		t.Fatalf("details mode should reveal activity:\n%s", output)
	}
}

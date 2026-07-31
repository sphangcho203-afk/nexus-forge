package ui

import (
	"strings"
	"testing"
	"time"
)

func alpha6BootModel() *Model {
	model := NewModel("/tmp/project", "mock", "nexus-mock", nil)
	model.Motion = "off"
	model.SetBootTrace(time.Now(), []BootStep{
		{ID: "CORE", Label: "Core process", Detail: "python runtime linked", Status: "READY", Duration: 12 * time.Millisecond},
		{ID: "RPC", Label: "Protocol handshake", Detail: "JSON-RPC 0.5 negotiated", Status: "READY", Duration: 3 * time.Millisecond},
		{ID: "COMMAND", Label: "Command registry", Detail: "51 handlers loaded", Status: "READY", Duration: 7 * time.Millisecond},
	})
	model.BootUntil = time.Now().Add(time.Second)
	return model
}

func TestAlpha6BootHasPixelWordmarkAndRealTrace(t *testing.T) {
	model := alpha6BootModel()
	output := stripANSI(Render(model, 72, 24, 3))
	for _, expected := range []string{
		"█   █ █████ █   █ █   █ █████",
		"NEXUS FORGE  ·  native agent runtime",
		"BOOT SEQUENCE",
		"3/3 modules",
		"CORE",
		"Core process",
		"12ms",
		"NEXUS ONLINE",
	} {
		if !strings.Contains(output, expected) {
			t.Fatalf("boot render missing %q:\n%s", expected, output)
		}
	}
}

func TestAlpha6BootCanBeSkipped(t *testing.T) {
	model := alpha6BootModel()
	if !model.BootActive() {
		t.Fatal("expected boot to be active")
	}
	model.SkipBoot()
	if model.BootActive() {
		t.Fatal("boot should be skipped")
	}
}

func TestAlpha6BootAnimationChangesAcrossFrames(t *testing.T) {
	model := NewModel("/tmp/project", "mock", "nexus-mock", nil)
	model.Motion = "full"
	model.BootSteps = []BootStep{{ID: "CORE", Label: "Core process", Detail: "linked", Status: "READY", Duration: time.Millisecond}}
	model.Started = time.Now().Add(-120 * time.Millisecond)
	model.BootUntil = time.Now().Add(time.Second)
	first := Render(model, 72, 24, 0)
	second := Render(model, 72, 24, 4)
	if first == second {
		t.Fatal("expected pixel scan frame to animate")
	}
}

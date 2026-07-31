package ui

import (
	"strings"
	"testing"
)

func TestAlpha25FirstRunLivesInsideNativeInterface(t *testing.T) {
	model := NewModel("/tmp/project", "mock", "nexus-mock", nil)
	model.AgreementLines = []string{"Use authorised repositories.", "Review important changes."}
	model.OpenOnboardingWelcome()
	if model.Overlay == nil || model.Overlay.Action != "onboarding_welcome" {
		t.Fatal("first-run interface did not open")
	}
	rendered := Render(model, 72, 40, 0)
	for _, expected := range []string{"NEXUS // INITIALIZATION", "FIRST RUN", "Begin system setup"} {
		if !strings.Contains(rendered, expected) {
			t.Fatalf("first-run render missing %q", expected)
		}
	}
	if strings.Contains(rendered, "Type ACCEPT") {
		t.Fatal("native first-run must never require a magic shell word")
	}
}

func TestAlpha25SetupCommandHasRealHandler(t *testing.T) {
	model := NewModel("/tmp/project", "mock", "nexus-mock", nil)
	command, ok := model.FindCommand("/setup")
	if !ok || command.Description == "" {
		t.Fatal("/setup is not available")
	}
	if _, ok := handledCommandNames["/setup"]; !ok {
		t.Fatal("/setup is advertised without a native handler")
	}
}

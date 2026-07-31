package ui

import (
	"strings"
	"testing"
	"time"

	"nexus.local/forge/ui/internal/protocol"
)

func TestCoreCommandCatalogueReplacesFallback(t *testing.T) {
	model := NewModel("/tmp/project", "mock", "nexus-mock", []protocol.CommandSpec{
		{Name: "/connect", Description: "Connect"},
		{Name: "/models", Description: "Models"},
		{Name: "/run", Description: "Run", TakesArgument: true, ArgumentHint: "TASK"},
	})
	if len(model.Commands) != 3 {
		t.Fatalf("expected 3 core commands, got %d", len(model.Commands))
	}
	model.SetComposer("/ru")
	matches := model.FilteredCommands()
	if len(matches) != 1 || matches[0].Name != "/run" {
		t.Fatalf("unexpected matches: %#v", matches)
	}
	model.ChooseCommand(matches[0])
	if model.ComposerText() != "/run " {
		t.Fatalf("argument command should remain in composer, got %q", model.ComposerText())
	}
}

func TestOverlayDeckUsesOneNavigationGrammar(t *testing.T) {
	model := NewModel("/tmp/project", "mock", "nexus-mock", nil)
	model.OpenDeck("PROVIDERS", "hint", "select_provider", []OverlayItem{
		{ID: "mock", Label: "mock"},
		{ID: "gemini", Label: "gemini"},
		{ID: "openrouter", Label: "openrouter"},
	}, true)
	model.Overlay.Move(1)
	selected, ok := model.Overlay.Selected()
	if !ok || selected.ID != "gemini" {
		t.Fatalf("unexpected selected item: %#v", selected)
	}
	model.Overlay.Query = []rune("open")
	model.Overlay.Index = 0
	selected, ok = model.Overlay.Selected()
	if !ok || selected.ID != "openrouter" {
		t.Fatalf("filter did not select openrouter: %#v", selected)
	}
}

func TestForgeRenderHasLabelledArchitectureAndActivity(t *testing.T) {
	model := NewModel("/tmp/project", "mock", "nexus-mock", nil)
	model.Started = model.Started.Add(-4 * time.Second)
	model.BootUntil = model.Started
	model.AddActivity("TOOL", "security_audit", "DONE", "No high-signal findings", "task_1")
	model.Details = true
	output := stripANSI(Render(model, 80, 30, 0))
	for _, expected := range []string{"NEXUS FORGE", "ORIENT", "PLAN", "VERIFY", "COMPOSE", "security_aud"} {
		if !strings.Contains(output, expected) {
			t.Fatalf("render missing %q:\n%s", expected, output)
		}
	}
}

func TestThemeAndMotionPreferencesRoundTrip(t *testing.T) {
	t.Setenv("XDG_CONFIG_HOME", t.TempDir())
	model := NewModel("/tmp/project", "mock", "nexus-mock", nil)
	model.Theme = "high-contrast"
	model.Motion = "reduced"
	if err := SavePreferences(model); err != nil {
		t.Fatal(err)
	}
	reloaded := NewModel("/tmp/project", "mock", "nexus-mock", nil)
	LoadPreferences(reloaded)
	if reloaded.Theme != "high-contrast" || reloaded.Motion != "reduced" {
		t.Fatalf("preferences not restored: %#v", reloaded)
	}
}

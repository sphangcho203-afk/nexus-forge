package ui

import (
	"strings"
	"testing"
	"time"
)

func TestAlpha24CommandDeckIsGloballyAlphabetical(t *testing.T) {
	model := NewModel("/tmp/project", "mock", "nexus-mock", nil)
	for i := 1; i < len(model.Commands); i++ {
		if strings.ToLower(model.Commands[i-1].Name) > strings.ToLower(model.Commands[i].Name) {
			t.Fatalf("commands are not A-Z at %d: %s then %s", i, model.Commands[i-1].Name, model.Commands[i].Name)
		}
	}
	if len(model.Commands) == 0 || model.Commands[0].Name != "/about" {
		t.Fatalf("unexpected first command: %#v", model.Commands)
	}
}

func TestAlpha24CredentialOverlayIsBrandedAndExplainsSafety(t *testing.T) {
	model := NewModel("/tmp/project", "mock", "nexus-mock", nil)
	model.BootUntil = localNow().Add(-time.Second)
	model.OpenSecret("openrouter")
	output := stripANSI(Render(model, 86, 28, 0))
	for _, expected := range []string{
		"NEXUS // PROVIDER CONTROL // CREDENTIAL",
		"SECURE CREDENTIAL CHANNEL",
		"OPENROUTER",
		"Failed verification is not saved",
	} {
		if !strings.Contains(output, expected) {
			t.Fatalf("missing %q:\n%s", expected, output)
		}
	}
}

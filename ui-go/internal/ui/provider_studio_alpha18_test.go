package ui

import (
	"strings"
	"testing"
	"time"
)

func TestAlpha18ProviderCommandsAreNativeAndDiscoverable(t *testing.T) {
	model := NewModel("/tmp/project", "mock", "nexus-mock", nil)
	for _, name := range []string{"/provider-test", "/provider-add", "/provider-remove", "/credentials", "/models"} {
		if _, ok := model.FindCommand(name); !ok {
			t.Fatalf("missing provider command %s", name)
		}
		if _, ok := handledCommandNames[name]; !ok {
			t.Fatalf("provider command has no native handler: %s", name)
		}
	}
}

func TestAlpha18LiveStagesUseSemanticDesignInsteadOfRawGlyphSoup(t *testing.T) {
	model := NewModel("/tmp/project", "mock", "nexus-mock", nil)
	model.BootUntil = localNow().Add(-time.Second)
	model.Activities = nil
	model.Busy = true
	model.Details = true
	model.AddActivity("MODEL", "Provider request", "RUNNING", "Choosing a response path", "task-1")
	model.AddActivity("TOOL", "read_file", "RUNNING", "Reading provider registry", "task-1")
	model.AddActivity("TOOL", "atomic_edit", "RUNNING", "Updating the provider profile", "task-1")
	model.AddActivity("VERIFY", "Evidence gate", "DONE", "Provider tests passed", "task-1")
	output := stripANSI(Render(model, 96, 32, 1))
	for _, expected := range []string{"ACTIVITY · LIVE STAGES", "THINK", "READ", "EDIT", "VERIFY", "▰"} {
		if !strings.Contains(output, expected) {
			t.Fatalf("missing semantic stage %q:\n%s", expected, output)
		}
	}
	for _, forbidden := range []string{" ^ ", " ° ", " • "} {
		if strings.Contains(output, forbidden) {
			t.Fatalf("raw stage glyph leaked: %q\n%s", forbidden, output)
		}
	}
}

func TestAlpha18HeaderEditorRejectsSecretHeaders(t *testing.T) {
	headers, err := parseProviderHeaders("X-Profile=forge; X-Region=ap-south")
	if err != nil || len(headers) != 2 {
		t.Fatalf("valid headers rejected: %#v %v", headers, err)
	}
	if _, err := parseProviderHeaders("Authorization=Bearer secret"); err == nil {
		t.Fatal("secret header was accepted")
	}
}

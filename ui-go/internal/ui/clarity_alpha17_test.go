package ui

import (
	"strings"
	"testing"
	"time"

	"nexus.local/forge/ui/internal/protocol"
)

func TestAlpha17ProviderFailureIsConciseAndInline(t *testing.T) {
	model := NewModel("/tmp/project", "gemini", "gemini-test", nil)
	model.BootUntil = localNow().Add(-time.Second)
	model.AddUser("hello")
	model.ApplyEvent(protocol.Event{
		Type:   "provider.failed",
		TaskID: "task_1",
		Data: map[string]any{
			"provider": "gemini", "model": "gemini-test", "category": "authentication",
			"message": "Gemini rejected authentication", "requestSent": true, "retryable": false,
		},
	})
	if model.Overlay != nil {
		t.Fatalf("failure unexpectedly opened overlay: %#v", model.Overlay)
	}
	output := stripANSI(Render(model, 84, 32, 0))
	for _, expected := range []string{"REQUEST", "NEXUS", "Gemini rejected", "/credentials", "/provider", "/retry", "/help"} {
		if !strings.Contains(output, expected) {
			t.Fatalf("missing %q:\n%s", expected, output)
		}
	}
	for _, forbidden := range []string{"RECOVERY //", "YOU", "recovery:", "ACTIVITY"} {
		if strings.Contains(output, forbidden) {
			t.Fatalf("unexpected %q:\n%s", forbidden, output)
		}
	}
}

func TestAlpha17MessageCardsAndSideRailsStayWithinWidth(t *testing.T) {
	const width = 72
	model := NewModel("/tmp/project", "mock", "nexus-mock", nil)
	model.BootUntil = localNow().Add(-time.Second)
	model.AddUser("Explain the architecture without flooding the screen with duplicate labels.")
	model.ApplyEvent(protocol.Event{Type: "model.delta", TaskID: "task_1", Data: map[string]any{"text": "A concise answer with structured labels."}})
	output := stripANSI(Render(model, width, 28, 0))
	for _, line := range strings.Split(strings.TrimSuffix(output, "\r\n"), "\r\n") {
		if len([]rune(line)) > width {
			t.Fatalf("line exceeds width %d: %q", width, line)
		}
	}
	if !strings.Contains(output, "REQUEST // SENT") || !strings.Contains(output, "NEXUS // STREAMING") {
		t.Fatalf("message labels are not structured:\n%s", output)
	}
}

func TestAlpha17TextEditorKeepsEndpointVisible(t *testing.T) {
	model := NewModel("/tmp/project", "openai", "gpt-test", nil)
	model.BootUntil = localNow().Add(-time.Second)
	model.OpenText("EDIT ENDPOINT · OPENAI", "Enter save · Esc cancel", "save_provider_endpoint", "openai", "https://example.test/v1")
	output := stripANSI(Render(model, 84, 26, 0))
	for _, expected := range []string{"EDIT ENDPOINT", "https://example.test/v1", "Enter save", "Esc cancel"} {
		if !strings.Contains(output, expected) {
			t.Fatalf("missing %q:\n%s", expected, output)
		}
	}
}

func TestAlpha17HelpOpensSearchableGuideInsteadOfConversationDump(t *testing.T) {
	model := NewModel("/tmp/project", "mock", "nexus-mock", nil)
	model.BootUntil = localNow().Add(-time.Second)
	model.OpenHelp()
	if model.Overlay == nil || model.Overlay.Title != "HELP · COMMANDS" || !model.Overlay.Filterable {
		t.Fatalf("help overlay not configured: %#v", model.Overlay)
	}
	model.Overlay.Query = []rune("credentials")
	output := stripANSI(Render(model, 84, 30, 0))
	for _, expected := range []string{"HELP · COMMANDS", "/credentials", "Open NEXUS Provider Control", "Type to search"} {
		if !strings.Contains(output, expected) {
			t.Fatalf("missing %q:\n%s", expected, output)
		}
	}
	if len(model.Messages) != 0 {
		t.Fatalf("help polluted conversation with %d messages", len(model.Messages))
	}
}

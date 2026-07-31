package ui

import (
	"strings"
	"testing"
	"time"

	"nexus.local/forge/ui/internal/protocol"
)

func TestProviderFailureStaysInlineAndDoesNotOpenRecoveryDeck(t *testing.T) {
	model := NewModel("/tmp/project", "gemini", "gemini-test", nil)
	model.BootUntil = localNow().Add(-time.Second)
	model.AddUser("inspect repository")
	model.ApplyEvent(protocol.Event{
		Type:   "provider.failed",
		TaskID: "task_1",
		Data: map[string]any{
			"provider":    "gemini",
			"model":       "gemini-test",
			"category":    "quota",
			"message":     "rate limit reached",
			"requestSent": true,
			"retryable":   true,
		},
	})
	if model.Overlay != nil {
		t.Fatalf("provider failure must stay inline, got overlay %#v", model.Overlay)
	}
	output := stripANSI(Render(model, 88, 34, 0))
	for _, expected := range []string{"REQUEST", "NEXUS", "/provider", "/credentials", "/retry", "/help"} {
		if !strings.Contains(output, expected) {
			t.Fatalf("inline recovery card missing %q:\n%s", expected, output)
		}
	}
	if model.LastFailure == nil || model.LastFailure.Category != "quota" {
		t.Fatalf("failure metadata missing: %#v", model.LastFailure)
	}
}

func TestBlacksiteRenderHasTelemetryAndLabels(t *testing.T) {
	model := NewModel("/tmp/project", "mock", "nexus-mock", nil)
	model.BootUntil = localNow().Add(-time.Second)
	output := stripANSI(Render(model, 88, 34, 3))
	for _, expected := range []string{
		"NEXUS FORGE",
		"ORIENT",
		"PLAN",
		"MISSION HOME",
		"COMMAND DECK",
		"READY FOR INSTRUCTION",
	} {
		if !strings.Contains(output, expected) {
			t.Fatalf("render missing %q:\n%s", expected, output)
		}
	}
}

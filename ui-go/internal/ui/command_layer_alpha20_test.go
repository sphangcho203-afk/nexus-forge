package ui

import (
	"strings"
	"testing"

	"nexus.local/forge/ui/internal/protocol"
)

func TestCommandLayerMobileEngineMatchesLockedDirection(t *testing.T) {
	model := NewModel("/tmp/nexus-agent", "mock", "nexus-mock", nil)
	model.Version = "0.5.0-alpha.33"
	model.GitBranch = "main"
	model.SkipBoot()
	model.OpenDeck("ENGINE  choose how NEXUS thinks", "Enter use/sign in · t test · e details · Esc close", "select_engine", []OverlayItem{
		{ID: "bridge:codex", Label: "Codex", Description: "ChatGPT account", Meta: "CONNECTED"},
		{ID: "bridge:claude", Label: "Claude Code", Description: "official account", Meta: "SIGN IN"},
		{ID: "local:ollama", Label: "Local model", Description: "Ollama · local runtime", Meta: "OFFLINE"},
	}, false)

	rendered := Render(model, 72, 40, 0)
	for _, expected := range []string{
		"NEXUS FORGE // MISSION α.33", "nexus-agent/main", "ACCESS", "BALANCED",
		"ENGINE  choose how NEXUS thinks", "ChatGPT account", "Enter use/sign in",
		"NEXUS may be wrong", "\x1b[1;97;48;5;24m",
	} {
		if !strings.Contains(rendered, expected) {
			t.Fatalf("render missing %q", expected)
		}
	}
	if !strings.Contains(rendered, "NEXUS FORGE") {
		t.Fatal("mobile Command Layer must retain the NEXUS FORGE identity")
	}
}

func TestPermissionEventOpensScopedDecisionLayer(t *testing.T) {
	model := NewModel("/tmp/nexus-agent", "mock", "nexus-mock", nil)
	model.SkipBoot()
	model.ApplyEvent(protocol.Event{
		Type:   "permission.requested",
		TaskID: "task_1",
		Data: map[string]any{
			"approvalId":        "approval_1",
			"tool":              "write_file",
			"risk":              "workspace_write",
			"summary":           "Write src/main.go",
			"persistentAllowed": true,
		},
	})

	if model.Overlay == nil || model.Overlay.Action != "respond_permission" {
		t.Fatal("permission decision layer was not opened")
	}
	if model.Overlay.Value != "approval_1" {
		t.Fatalf("approval id not preserved: %q", model.Overlay.Value)
	}
	labels := make([]string, 0, len(model.Overlay.Items))
	for _, item := range model.Overlay.Items {
		labels = append(labels, item.Label)
	}
	joined := strings.Join(labels, " ")
	for _, expected := range []string{"Allow once", "Always for this repository", "Deny", "Deny and say why"} {
		if !strings.Contains(joined, expected) {
			t.Fatalf("approval layer missing %q", expected)
		}
	}
}

func TestAgreementIsInformationalInsideTheWorkspace(t *testing.T) {
	model := NewModel("/tmp/nexus-agent", "mock", "nexus-mock", nil)
	model.OpenTerms("terms_back")
	if model.Overlay == nil || model.Overlay.Action != "terms_back" {
		t.Fatal("terms reference did not open")
	}
	for _, item := range model.Overlay.Items {
		if strings.Contains(strings.ToLower(item.Label), "accept") {
			t.Fatal("the workspace must not contain an agreement acceptance gate")
		}
	}
}

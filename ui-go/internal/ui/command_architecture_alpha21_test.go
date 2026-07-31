package ui

import (
	"strings"
	"testing"
	"time"

	"nexus.local/forge/ui/internal/protocol"
)

func TestMobileWorkspaceKeepsTheBrandedArchitectureVisible(t *testing.T) {
	model := NewModel("/tmp/nexus-agent", "mock", "nexus-mock", nil)
	model.Version = "0.5.0-alpha.25"
	model.GitBranch = "main"
	model.FileCount = 217
	model.SkipBoot()

	rendered := Render(model, 72, 60, 0)
	for _, expected := range []string{
		"◆ NEXUS // COMMAND",
		"SPACE",
		"nexus-agent/main",
		"ENGINE",
		"ACCESS",
		"SYSTEM MAP",
		"REPOSITORY",
		"CHANGE CONTROL",
		"ACCOUNT BOUNDARY",
		"SESSION SYSTEMS",
		"/provider",
		"/btw",
		"NEXUS may be wrong",
	} {
		if !strings.Contains(rendered, expected) {
			t.Fatalf("mobile architecture missing %q:\n%s", expected, rendered)
		}
	}
	if got := strings.Count(rendered, "\n"); got != 60 {
		t.Fatalf("mobile renderer wrote %d rows, want 60", got)
	}
}

func TestMobileWorkingStateShowsLabeledExecutionInsteadOfGenericWorking(t *testing.T) {
	model := NewModel("/tmp/nexus-agent", "mock", "nexus-mock", nil)
	model.SkipBoot()
	model.GitBranch = "main"
	model.Messages = []Message{
		{Role: "YOU", Status: "SENT", Text: "Refactor the provider authorization flow", Time: time.Now()},
		{Role: "NEXUS", Status: "THINKING", TaskID: "task_1", Time: time.Now()},
	}
	model.Busy = true
	model.TaskID = "task_1"
	model.Phase = "ACTING"
	model.Activities = []Activity{
		{Kind: "CONTEXT", Label: "Repository map", Status: "LOADED", Detail: "217 files indexed", TaskID: "task_1"},
		{Kind: "PLAN", Label: "Execution contract", Status: "READY", Detail: "4 implementation slices", TaskID: "task_1"},
		{Kind: "TOOL", Label: "atomic_edit", Status: "RUNNING", Detail: "Updating auth broker", TaskID: "task_1"},
	}

	rendered := Render(model, 72, 60, 1)
	for _, expected := range []string{
		"EXECUTION // ACTIVE",
		"01 ORIENT",
		"02 PLAN",
		"03 ACT",
		"04 VERIFY",
		"Repository map",
		"Updating auth broker",
		"TASK FIELD // CONTROLLED",
		"AUTHORIZATION",
		"CHANGE POLICY",
		"Enter steer",
		"Tab queue",
	} {
		if !strings.Contains(rendered, expected) {
			t.Fatalf("working architecture missing %q:\n%s", expected, rendered)
		}
	}
	if strings.Contains(rendered, "Working…") {
		t.Fatalf("generic working placeholder leaked into labeled execution:\n%s", rendered)
	}
	if strings.Contains(rendered, "\n\n\n") {
		t.Fatalf("working architecture contains an unstructured blank field:\n%s", rendered)
	}
}

func TestCancelledEmptyTurnIsCollapsedAsSuperseded(t *testing.T) {
	model := NewModel("/tmp/nexus-agent", "mock", "nexus-mock", nil)
	model.SkipBoot()
	model.Messages = []Message{
		{Role: "NEXUS", Status: "CANCELLED", TaskID: "task_old", Time: time.Now()},
	}

	rendered := Render(model, 72, 40, 0)
	if !strings.Contains(rendered, "Superseded by newer instruction") {
		t.Fatalf("cancelled turn was not explained:\n%s", rendered)
	}
	if strings.Contains(rendered, "Working…") {
		t.Fatalf("cancelled turn still claims it is working:\n%s", rendered)
	}
}

func TestProviderDeckDoesNotCreateAnEmptyMobileField(t *testing.T) {
	model := NewModel("/tmp/nexus-agent", "bridge", "codex", nil)
	model.SkipBoot()
	model.OpenDeck(
		"ENGINE // AUTHORIZE + ROUTE",
		"Enter open · d device code · t status · Esc close",
		"select_engine",
		[]OverlayItem{
			{ID: "bridge:codex", Label: "OpenAI Codex", Description: "Official browser account authorization", Meta: "SELECTED"},
			{ID: "bridge:claude", Label: "Claude Code", Description: "Official browser account authorization", Meta: "AUTHORIZE"},
		},
		false,
	)

	rendered := stripANSI(Render(model, 72, 60, 0))
	for _, expected := range []string{
		"SYSTEM MAP // READY",
		"ENGINE // AUTHORIZE + ROUTE",
		"OpenAI Codex",
		"AUTHORIZATION FLOW // OFFICIAL",
		"CLI opens the provider browser",
		"device-code authorization",
	} {
		if !strings.Contains(rendered, expected) {
			t.Fatalf("provider architecture missing %q:\n%s", expected, rendered)
		}
	}
	if strings.Contains(rendered, "\n\n\n") {
		t.Fatalf("provider architecture contains an unstructured blank field:\n%s", rendered)
	}
}

func TestApprovalLayerNamesEveryScopedDecision(t *testing.T) {
	model := NewModel("/tmp/nexus-agent", "mock", "nexus-mock", nil)
	model.SkipBoot()
	model.ApplyEvent(protocol.Event{
		Type:   "permission.requested",
		TaskID: "task_1",
		Data: map[string]any{
			"approvalId":        "approval_1",
			"tool":              "write_file",
			"risk":              "workspace_write",
			"summary":           "Update nexus/bridges/manager.py",
			"persistentAllowed": true,
		},
	})

	rendered := stripANSI(Render(model, 72, 60, 0))
	for _, expected := range []string{
		"CHANGE CONTROL",
		"Update nexus/bridges/manager.py",
		"Allow once",
		"Always for this repository",
		"Deny",
		"Deny and say why",
	} {
		if !strings.Contains(rendered, expected) {
			t.Fatalf("approval architecture missing %q:\n%s", expected, rendered)
		}
	}
}

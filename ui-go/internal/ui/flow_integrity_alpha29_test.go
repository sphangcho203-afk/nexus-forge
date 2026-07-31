package ui

import (
	"strings"
	"testing"
	"time"

	"nexus.local/forge/ui/internal/protocol"
)

func TestAlpha29DesktopConversationUsesSemanticAccentsNotCheapCards(t *testing.T) {
	model := NewModel("/tmp/nexus", "mock", "nexus-mock", nil)
	model.SkipBoot()
	model.Messages = []Message{
		{Role: "YOU", Status: "SENT", Text: "Prepare a verified release", Time: localNow()},
		{Role: "NEXUS", Status: "THINKING", TaskID: "task_29", Time: localNow()},
	}
	model.Busy = true
	model.BusySince = localNow().Add(-25 * time.Second)
	model.TaskID = "task_29"
	model.Phase = "VERIFYING"
	model.Activities = append(model.Activities, Activity{Kind: "VERIFY", Label: "Proof gate", Status: "RUNNING", Detail: "Checking the result against fresh evidence", TaskID: "task_29"})

	rendered := stripANSI(Render(model, 104, 38, 1))
	for _, expected := range []string{"REQUEST // SENT", "NEXUS // THINKING", "Checking the result", "Provider latency detected", "COMMAND DECK"} {
		if !strings.Contains(rendered, expected) {
			t.Fatalf("desktop launch surface missing %q:\n%s", expected, rendered)
		}
	}
	for _, retired := range []string{"╭─", "╰─", "Working…"} {
		if strings.Contains(rendered, retired) {
			t.Fatalf("desktop launch surface contains retired chrome %q:\n%s", retired, rendered)
		}
	}
}

func TestAlpha29MissionCheckpointExplainsGuaranteesWithoutBoxChrome(t *testing.T) {
	model := NewModel("/tmp/nexus", "mock", "nexus-mock", nil)
	model.SkipBoot()
	model.ApplyEvent(protocol.Event{
		Type:   "mission.approval.requested",
		TaskID: "task_launch",
		Data: map[string]any{
			"approvalId":      "approval_launch",
			"scale":           "large",
			"risk":            "high",
			"changeSurface":   "repository, release package, and public documentation",
			"summary":         "Prepare a launch candidate and verify the full flow",
			"strictAvailable": true,
			"reasons":         []any{"Multiple systems can change.", "Fresh verification is required."},
		},
	})

	rendered := stripANSI(Render(model, 74, 64, 0))
	for _, expected := range []string{
		"OPERATOR AUTHORIZATION REQUIRED",
		"NEXUS has not contacted the provider",
		"CONTROL GUARANTEES",
		"Mission approval is scoped to this mission only",
		"Risky tools can still request separate approval",
		"Denying leaves the workspace unchanged",
		"DECISION",
	} {
		if !strings.Contains(rendered, expected) {
			t.Fatalf("mission checkpoint missing %q:\n%s", expected, rendered)
		}
	}
	for _, retired := range []string{"╭─", "╰─", "├─", "└─"} {
		if strings.Contains(rendered, retired) {
			t.Fatalf("mission checkpoint contains retired chrome %q:\n%s", retired, rendered)
		}
	}
}

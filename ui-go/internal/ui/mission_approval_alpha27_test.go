package ui

import (
	"strings"
	"testing"

	"nexus.local/forge/ui/internal/protocol"
)

func TestLargeMissionCheckpointExplainsScopeAndControl(t *testing.T) {
	model := NewModel("/tmp/nexus-agent", "mock", "nexus-mock", nil)
	model.SkipBoot()
	model.ApplyEvent(protocol.Event{
		Type:   "mission.approval.requested",
		TaskID: "task_large",
		Data: map[string]any{
			"approvalId":      "mission_approval_1",
			"scale":           "large",
			"risk":            "high",
			"changeSurface":   "multi-file or cross-system",
			"summary":         "Rebuild the permission runtime and native mission interface",
			"strictAvailable": true,
			"reasons":         []any{"The task is high complexity.", "Fresh verification is required."},
		},
	})

	rendered := stripANSI(Render(model, 74, 64, 0))
	for _, expected := range []string{
		"MISSION CHECKPOINT // LARGE",
		"OPERATOR AUTHORIZATION REQUIRED",
		"Rebuild the permission runtime",
		"multi-file or cross-system",
		"HIGH",
		"Approve mission",
		"Approve with strict controls",
		"Deny and revise",
	} {
		if !strings.Contains(rendered, expected) {
			t.Fatalf("mission approval surface missing %q:\n%s", expected, rendered)
		}
	}
	if model.MissionApproval != "pending" {
		t.Fatalf("expected pending mission approval, got %q", model.MissionApproval)
	}
}

func TestMissionStateCarriesApprovalAndScopeIntoMissionField(t *testing.T) {
	model := NewModel("/tmp/nexus-agent", "mock", "nexus-mock", nil)
	model.SkipBoot()
	model.ApplyEvent(protocol.Event{
		Type:   "mission.state",
		TaskID: "task_large",
		Data: map[string]any{
			"missionId":       "task_large",
			"status":          "running",
			"phase":           "ORIENT",
			"permissionMode":  "strict",
			"progressPercent": 12,
			"revision":        4,
			"scopeAssessment": map[string]any{
				"scale":         "large",
				"risk":          "high",
				"changeSurface": "multi-file or cross-system",
			},
			"missionApproval": map[string]any{"status": "approved"},
		},
	})

	rendered := stripANSI(Render(model, 74, 64, 0))
	for _, expected := range []string{
		"MISSION CLASS",
		"LARGE · HIGH RISK",
		"CHANGE SURFACE",
		"multi-file or cross-system",
		"STRICT · APPROVED",
	} {
		if !strings.Contains(rendered, expected) {
			t.Fatalf("canonical mission field missing %q:\n%s", expected, rendered)
		}
	}
}

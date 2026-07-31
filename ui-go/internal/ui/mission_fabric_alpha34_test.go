package ui

import (
	"strings"
	"testing"

	"nexus.local/forge/ui/internal/protocol"
)

func TestMissionFabricStateShowsBudgetAndTeam(t *testing.T) {
	model := NewModel("/tmp/project", "mock", "nexus-mock", nil)
	model.Version = "0.5.0-alpha.34"
	model.SkipBoot()
	model.ApplyEvent(protocol.Event{Type: "mission.state", Data: map[string]any{
		"missionId":       "mission_fabric",
		"status":          "running",
		"progressPercent": 35.0,
		"team": map[string]any{
			"assignments": []any{
				map[string]any{"node_id": "W01", "agent": "explorer"},
				map[string]any{"node_id": "W02", "agent": "reviewer"},
			},
		},
		"missionBudget": map[string]any{
			"utilisation": 0.42,
			"remaining": map[string]any{
				"tool_calls":       18.0,
				"workspace_writes": 5.0,
			},
		},
	}})
	if model.MissionTeamCount != 2 {
		t.Fatalf("expected 2 team assignments, got %d", model.MissionTeamCount)
	}
	if model.MissionBudgetPct != 42 || model.MissionBudgetTools != 18 || model.MissionBudgetWrites != 5 {
		t.Fatalf("budget state not applied: pct=%d tools=%d writes=%d", model.MissionBudgetPct, model.MissionBudgetTools, model.MissionBudgetWrites)
	}
	rendered := stripANSI(Render(model, 78, 44, 0))
	if !strings.Contains(rendered, "BUDGET") || !strings.Contains(rendered, "42%") {
		t.Fatalf("mission fabric budget missing from rendered surface: %s", rendered)
	}
}

func TestFabricCommandIsHandled(t *testing.T) {
	if _, ok := handledCommandNames["/fabric"]; !ok {
		t.Fatal("/fabric must be handled by the native command registry")
	}
}

package ui

import (
	"strings"
	"testing"

	"nexus.local/forge/ui/internal/protocol"
)

func TestMissionControlHeaderShowsStrategyAndEvidence(t *testing.T) {
	model := NewModel("/tmp/project", "mock", "nexus-mock", nil)
	model.BootUntil = localNow()
	model.ApplyEvent(protocol.Event{Type: "mission.state", Data: map[string]any{
		"missionId":       "turn_alpha28",
		"status":          "running",
		"phase":           "ACT",
		"progressPercent": 42,
		"providerHealth":  "active",
		"strategy":        map[string]any{"mode": "deep"},
		"workflow":        map[string]any{"nodes": []any{map[string]any{"id": "W01"}, map[string]any{"id": "W02"}}},
		"evidenceCount":   4,
		"blockerCount":    1,
	}})
	rendered := stripANSI(Render(model, 72, 42, 0))
	for _, expected := range []string{"STRATEGY DEEP", "WORK 2", "EVIDENCE 4", "BLOCKERS 1"} {
		if !strings.Contains(rendered, expected) {
			t.Fatalf("mission control header missing %q:\n%s", expected, rendered)
		}
	}
}

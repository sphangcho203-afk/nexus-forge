package ui

import (
	"strings"
	"testing"

	"nexus.local/forge/ui/internal/protocol"
)

func TestCanonicalMissionStateDrivesNativeSurface(t *testing.T) {
	model := NewModel("/tmp/nexus-agent", "mock", "nexus-mock", nil)
	model.SkipBoot()
	model.ApplyEvent(protocol.Event{
		Type:   "mission.state",
		TaskID: "turn_alpha26",
		Data: map[string]any{
			"missionId":       "turn_alpha26",
			"taskId":          "turn_alpha26",
			"status":          "running",
			"phase":           "ACT",
			"provider":        "mock",
			"model":           "nexus-mock",
			"providerHealth":  "active",
			"agent":           "architect",
			"progressPercent": float64(42),
			"focusId":         "W02",
			"focus":           "Implement the deterministic reducer",
			"revision":        float64(17),
		},
	})

	if model.MissionID != "turn_alpha26" || model.MissionProgress != 42 {
		t.Fatalf("mission state not applied: %#v", model)
	}
	if model.MissionFocusID != "W02" || model.MissionRevision != 17 {
		t.Fatalf("mission focus/revision not applied: %#v", model)
	}
	if !model.Busy || model.Phase != "ACT" {
		t.Fatalf("mission lifecycle did not drive UI state: busy=%v phase=%s", model.Busy, model.Phase)
	}

	rendered := stripANSI(Render(model, 72, 38, 0))
	for _, expected := range []string{
		"NEXUS FORGE // MISSION",
		"turn_alpha26",
		"42%",
		"MISSION FIELD // CANONICAL",
		"Implement the deterministic reducer",
		"revision 17",
	} {
		if !strings.Contains(rendered, expected) {
			t.Fatalf("canonical mission surface missing %q:\n%s", expected, rendered)
		}
	}
}

func TestTerminalMissionStateStopsBusyIndicator(t *testing.T) {
	model := NewModel("/tmp/nexus-agent", "mock", "nexus-mock", nil)
	model.Busy = true
	model.ApplyEvent(protocol.Event{Type: "mission.state", Data: map[string]any{
		"missionId": "turn_done", "status": "completed", "phase": "DONE", "progressPercent": float64(100),
	}})
	if model.Busy {
		t.Fatal("completed canonical mission remained busy")
	}
	if model.MissionStatus != "completed" || model.MissionProgress != 100 {
		t.Fatalf("terminal mission state not applied: status=%s progress=%d", model.MissionStatus, model.MissionProgress)
	}
}

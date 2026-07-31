package ui

import (
	"strings"
	"testing"
	"time"
)

func TestForgeAlpha5KeepsRichSystemWithoutDecorativeLattice(t *testing.T) {
	model := NewModel("/tmp/project", "mock", "nexus-mock", nil)
	model.BootUntil = localNow().Add(-time.Second)
	model.SessionID = "session_alpha5"
	model.ToolCount = 14
	model.AgentCount = 8
	output := stripANSI(Render(model, 88, 34, 0))

	required := []string{
		"NEXUS FORGE",
		"ROUTE mock/nexus-mock",
		"SPACE FOLDER",
		"READY FOR INSTRUCTION",
		"CONVERSATION",
		"session ready",
		"COMPOSE",
	}
	for _, value := range required {
		if !strings.Contains(output, value) {
			t.Fatalf("render missing %q:\n%s", value, output)
		}
	}
	forbidden := []string{"SYSTEM LATTICE", "ACTIVITY BUS", "BLACKSITE", "SIGNAL", "TACTICAL"}
	for _, value := range forbidden {
		if strings.Contains(output, value) {
			t.Fatalf("render still contains retired surface %q:\n%s", value, output)
		}
	}
}

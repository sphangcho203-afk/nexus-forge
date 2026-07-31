package ui

import (
	"strings"
	"testing"
	"time"
)

func TestAlpha29MobileSurfaceUsesSemanticHierarchyWithoutCheapBoxes(t *testing.T) {
	model := NewModel("/tmp/nexus", "mock", "nexus-mock", nil)
	model.SkipBoot()
	model.Messages = []Message{
		{Role: "YOU", Status: "SENT", Text: "Polish the mission interface", Time: localNow()},
		{Role: "NEXUS", Status: "THINKING", TaskID: "task_29", Time: localNow()},
	}
	model.Busy = true
	model.BusySince = localNow().Add(-30 * time.Second)
	model.TaskID = "task_29"
	model.Phase = "PLANNING"
	model.MissionFocus = "Design the launch-grade control surface"
	model.MissionProgress = 18

	rendered := stripANSI(Render(model, 72, 48, 1))
	for _, expected := range []string{
		"NEXUS FORGE // MISSION", "DESIGNING EXECUTION", "REQUEST // SENT",
		"NEXUS // THINKING", "EXECUTION // ACTIVE", "FOCUS", "PROOF",
		"Taking longer than usual", "COMMAND DECK // STEER",
	} {
		if !strings.Contains(rendered, expected) {
			t.Fatalf("alpha.29 surface missing %q:\n%s", expected, rendered)
		}
	}
	for _, retired := range []string{"╭─", "╰─", "Working…"} {
		if strings.Contains(rendered, retired) {
			t.Fatalf("alpha.29 surface kept retired chrome %q:\n%s", retired, rendered)
		}
	}
}

func TestAlpha29MobileLinesRespectTerminalWidth(t *testing.T) {
	const width = 72
	model := NewModel("/tmp/nexus", "mock", "nexus-mock", nil)
	model.SkipBoot()
	model.AddUser("A long mission request that should wrap without breaking the physical terminal width or hiding the command deck.")
	output := stripANSI(Render(model, width, 40, 0))
	for _, line := range strings.Split(strings.TrimSuffix(output, "\r\n"), "\r\n") {
		if len([]rune(line)) > width {
			t.Fatalf("line exceeds width %d: %q", width, line)
		}
	}
}

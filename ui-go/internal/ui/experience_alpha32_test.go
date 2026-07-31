package ui

import (
	"strings"
	"testing"
	"time"
)

func TestAlpha32PortraitTermuxUsesMissionHomeNotDesktopTranscript(t *testing.T) {
	model := NewModel("/tmp/nexus-forge", "mock", "nexus-mock", nil)
	model.Version = "0.5.0-alpha.32"
	model.SkipBoot()
	rendered := stripANSI(Render(model, 88, 74, 0))
	for _, expected := range []string{
		"NEXUS FORGE // MISSION", "MISSION HOME", "NEXI // OPERATOR CORE",
		"START A MISSION", "Terminal intelligence that gets things done.",
		"COMMAND DECK // SEND",
	} {
		if !strings.Contains(rendered, expected) {
			t.Fatalf("alpha.32 portrait surface missing %q:\n%s", expected, rendered)
		}
	}
	for _, retired := range []string{"CONVERSATION", "CHAT / OUTPUT", "READY FOR INSTRUCTION\n\n\n\n\n"} {
		if strings.Contains(rendered, retired) {
			t.Fatalf("alpha.32 portrait surface retained retired state %q:\n%s", retired, rendered)
		}
	}
}

func TestAlpha32LiveMissionMatchesDocumentedSemanticSurface(t *testing.T) {
	model := NewModel("/tmp/nexus-forge", "mock", "nexus-mock", nil)
	model.Version = "0.5.0-alpha.32"
	model.SkipBoot()
	model.Messages = []Message{
		{Role: "YOU", Status: "SENT", Text: "Harden the API gateway", Time: localNow()},
		{Role: "NEXUS", Status: "THINKING", TaskID: "mission_32", Time: localNow()},
	}
	model.Busy = true
	model.BusySince = localNow().Add(-3 * time.Second)
	model.TaskID = "mission_32"
	model.MissionID = "mission_32"
	model.Phase = "ACT"
	model.MissionProgress = 52
	model.MissionFocus = "Apply rate limits and audit logging"
	model.MissionEvidence = 2
	model.Activities = []Activity{
		{Kind: "PLAN", Label: "Execution graph", Status: "READY", Detail: "4 governed steps", TaskID: model.TaskID},
		{Kind: "TOOL", Label: "atomic_edit", Status: "RUNNING", Detail: "Applying rate limits", TaskID: model.TaskID},
		{Kind: "VERIFY", Label: "Policy test", Status: "READY", Detail: "2 evidence records", TaskID: model.TaskID},
	}
	rendered := stripANSI(Render(model, 88, 74, 2))
	for _, expected := range []string{
		"SEMANTIC TIMELINE // MISSION EVENTS", "UPDATE TODOS",
		"PROOF & CONTROL // CURRENT GATE", "RECENT SIGNALS // LIVE WORK LOG",
		"Applying rate limits", "52%", "COMMAND DECK // STEER",
	} {
		if !strings.Contains(rendered, expected) {
			t.Fatalf("alpha.32 live mission missing %q:\n%s", expected, rendered)
		}
	}
}

func TestAlpha32BootIsCenteredAndReportsRealProgress(t *testing.T) {
	model := alpha6BootModel()
	model.Version = "0.5.0-alpha.32"
	rendered := stripANSI(Render(model, 88, 30, 3))
	for _, expected := range []string{"NEXUS FORGE α.32", "F  O  R  G  E", "100%", "NEXUS ONLINE"} {
		if !strings.Contains(rendered, expected) {
			t.Fatalf("alpha.32 boot missing %q:\n%s", expected, rendered)
		}
	}
	for _, line := range strings.Split(rendered, "\n") {
		if strings.Contains(line, "█████") && len(line) > 0 && line[0] != ' ' {
			t.Fatalf("pixel wordmark is not centered: %q", line)
		}
	}
}

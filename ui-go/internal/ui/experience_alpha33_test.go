package ui

import (
	"strings"
	"testing"
	"time"
)

func alpha33IdleModel() *Model {
	model := NewModel("/tmp/nexus-forge", "mock", "nexus-mock", nil)
	model.Version = "0.5.0-alpha.34"
	model.GitBranch = "main"
	model.ProviderHealth = "ready"
	model.FileCount = 217
	model.ToolCount = 21
	model.AgentCount = 13
	model.SkipBoot()
	return model
}

func TestAlpha33TerminalSizeClassesTreatKeyboardHeightAsFirstClass(t *testing.T) {
	cases := []struct {
		width, height int
		want          terminalSizeClass
	}{
		{48, 24, sizeMicro},
		{72, 36, sizeCompact},
		{72, 78, sizePortrait},
		{100, 56, sizeStandard},
		{140, 56, sizeWide},
	}
	for _, test := range cases {
		if got := classifyTerminal(test.width, test.height); got != test.want {
			t.Fatalf("classifyTerminal(%d,%d)=%s want %s", test.width, test.height, got, test.want)
		}
	}
}

func TestAlpha33KeyboardOpenKeepsNEXIAndPromptVisible(t *testing.T) {
	model := alpha33IdleModel()
	renderedANSI := Render(model, 72, 36, 0)
	rendered := stripANSI(renderedANSI)
	for _, expected := range []string{
		"NEXUS FORGE // MISSION α.34",
		"NEXI // READY",
		"START A MISSION",
		"WORKSPACE nexus-forge/main",
		"COMMAND DECK // SEND",
		"Enter send",
	} {
		if !strings.Contains(rendered, expected) {
			t.Fatalf("keyboard-open layout missing %q:\n%s", expected, rendered)
		}
	}
	if strings.Contains(rendered, "SYSTEM TRUST // READY STATE") {
		t.Fatalf("keyboard-open layout retained secondary telemetry:\n%s", rendered)
	}
	if !strings.Contains(renderedANSI, "\x1b[48;5;") {
		t.Fatal("NEXI pixel portrait did not use the generated xterm sprite")
	}
}

func TestAlpha33MissionHomeUsesGeneratedNEXIInsteadOfRetiredRobot(t *testing.T) {
	model := alpha33IdleModel()
	rendered := stripANSI(Render(model, 72, 78, 0))
	for _, expected := range []string{
		"WELCOME BACK, OPERATOR",
		"NEXI // READY",
		"OPERATOR NOTE",
		"Tell me what finished looks like.",
	} {
		if !strings.Contains(rendered, expected) {
			t.Fatalf("mission home missing %q:\n%s", expected, rendered)
		}
	}
	for _, retired := range []string{"OPERATOR CORE", "╭╲  ╭─────╮", "▐███▌", "╰───┤ N ├───╯"} {
		if strings.Contains(rendered, retired) {
			t.Fatalf("retired mascot fragment %q remains:\n%s", retired, rendered)
		}
	}
}

func TestAlpha33ApprovalUsesQuietOperatorIdentityAndScopedChoices(t *testing.T) {
	model := alpha33IdleModel()
	model.Busy = true
	model.Phase = "APPROVAL"
	model.OpenDeck(
		"CHANGE CONTROL // WORKSPACE WRITE",
		"Enter decide · Esc deny",
		"respond_permission",
		[]OverlayItem{
			{ID: "allow_once", Label: "Allow once", Description: "Apply this scoped edit only", Meta: "RECOMMENDED"},
			{ID: "allow_repository", Label: "Always for this repository", Description: "Remember this tool and risk class here", Meta: "PERSIST"},
			{ID: "deny", Label: "Deny", Description: "Stop this operation", Meta: "SAFE"},
		},
		false,
	)
	model.Overlay.Question = "Update nexus/bridges/manager.py"
	rendered := stripANSI(Render(model, 72, 64, 0))
	for _, expected := range []string{
		"NEXI // OPERATOR DECISION",
		"One request. One explicit scope.",
		"Allow once",
		"Always for this repository",
		"Deny",
	} {
		if !strings.Contains(rendered, expected) {
			t.Fatalf("approval surface missing %q:\n%s", expected, rendered)
		}
	}
	if strings.Contains(rendered, "NEXI // READY") {
		t.Fatal("approval surface used the idle mascot state")
	}
}

func TestAlpha33RecoveryAndCompletionPreserveEmotionalContinuity(t *testing.T) {
	recovery := alpha33IdleModel()
	recovery.MissionID = "mission_alpha34"
	recovery.MissionEvidence = 4
	recovery.LastFailure = &FailureInfo{Category: "provider", Message: "route interrupted", Time: time.Now()}
	recovery.Messages = []Message{{Role: "NEXUS", Status: "FAILED", Text: "The route stopped safely.", Time: time.Now()}}
	recoveryOutput := stripANSI(Render(recovery, 72, 78, 0))
	for _, expected := range []string{"NEXI // RECOVERY READY", "STATE PRESERVED // CHECKPOINT READY", "/providers", "/evidence"} {
		if !strings.Contains(recoveryOutput, expected) {
			t.Fatalf("recovery surface missing %q:\n%s", expected, recoveryOutput)
		}
	}

	complete := alpha33IdleModel()
	complete.MissionID = "mission_alpha34"
	complete.MissionStatus = "completed"
	complete.Phase = "DONE"
	complete.MissionProgress = 100
	complete.MissionEvidence = 7
	complete.Messages = []Message{{Role: "NEXUS", Status: "VERIFIED", Text: "Mission complete.", Time: time.Now()}}
	completeOutput := stripANSI(Render(complete, 72, 78, 0))
	for _, expected := range []string{"NEXI // VERIFIED COMPLETE", "MISSION COMPLETE // EVIDENCE BACKED", "/evidence", "/new"} {
		if !strings.Contains(completeOutput, expected) {
			t.Fatalf("completion surface missing %q:\n%s", expected, completeOutput)
		}
	}
}

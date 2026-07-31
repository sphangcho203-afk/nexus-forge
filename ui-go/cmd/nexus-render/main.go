package main

import (
	"flag"
	"fmt"
	"strings"
	"time"

	"nexus.local/forge/ui/internal/ui"
)

func main() {
	width := flag.Int("width", 72, "terminal columns")
	height := flag.Int("height", 78, "terminal rows")
	state := flag.String("state", "working", "preview state: boot, idle, working, provider, approval")
	flag.Parse()

	model := previewModel(strings.ToLower(strings.TrimSpace(*state)))
	fmt.Print(ui.Render(model, *width, *height, 1))
}

func previewModel(state string) *ui.Model {
	model := ui.NewModel("/data/data/com.termux/files/home/nexus-agent", "bridge", "codex", nil)
	model.Version = "0.5.0-alpha.32"
	model.GitBranch = "main"
	model.FileCount = 217
	model.ToolCount = 14
	model.AgentCount = 5
	model.Bridge = "codex"
	model.BridgeName = "OpenAI Codex"
	model.Permission = "balanced"
	model.ProviderHealth = "ready"
	model.MissionRevision = 18
	model.MissionTeamCount = 5
	model.Activities = []ui.Activity{
		{Kind: "CORE", Label: "JSON-RPC bridge", Status: "ONLINE", Detail: "Python core connected"},
		{Kind: "ROUTE", Label: "OpenAI Codex", Status: "READY", Detail: "Official CLI route healthy"},
		{Kind: "WORKSPACE", Label: "Repository map", Status: "LOADED", Detail: "217 files indexed · branch main"},
	}
	if state == "boot" {
		model.Motion = "off"
		model.SetBootTrace(time.Now(), []ui.BootStep{
			{ID: "CORE", Label: "Core process", Detail: "python runtime linked", Status: "READY", Duration: 11 * time.Millisecond},
			{ID: "RPC", Label: "Protocol handshake", Detail: "JSON-RPC 1.1 negotiated", Status: "READY", Duration: 12 * time.Millisecond},
			{ID: "ROUTE", Label: "Provider route", Detail: "codex ready", Status: "READY", Duration: 10 * time.Millisecond},
			{ID: "SESSION", Label: "Session ledger", Detail: "state recovered", Status: "READY", Duration: 8 * time.Millisecond},
			{ID: "COMMAND", Label: "Command registry", Detail: "handlers loaded", Status: "READY", Duration: 7 * time.Millisecond},
		})
		model.BootUntil = time.Now().Add(time.Second)
		return model
	}
	model.SkipBoot()

	switch state {
	case "onboarding":
		model.AgreementLines = []string{
			"Use NEXUS only with repositories, systems, and accounts you are authorised to access.",
			"Official account sign-in stays with that provider; NEXUS does not copy browser tokens.",
		}
		model.OpenOnboardingWelcome()
	case "idle":
		model.SetComposer("")
	case "provider":
		model.OpenDeck(
			"ENGINE // AUTHORIZE + ROUTE",
			"Enter open · d device code · t status · Esc close",
			"select_engine",
			[]ui.OverlayItem{
				{ID: "bridge:codex", Label: "OpenAI Codex", Description: "Official browser account authorization", Meta: "SELECTED"},
				{ID: "bridge:claude", Label: "Claude Code", Description: "Official browser account authorization", Meta: "AUTHORIZE"},
				{ID: "local:ollama", Label: "Local model", Description: "Ollama · models stay on this device", Meta: "OFFLINE"},
				{ID: "api:manage", Label: "Provider API", Description: "OpenAI · Anthropic · Gemini · compatible", Meta: "MANAGE"},
				{ID: "connections", Label: "Connected tools", Description: "MCP · speech · media · published integrations", Meta: "TOOLS"},
			},
			false,
		)
	case "approval":
		model.Busy = true
		model.TaskID = "mission_alpha32"
		model.Phase = "ACTING"
		model.MissionID = "mission_alpha32"
		model.MissionProgress = 72
		model.MissionFocus = "Apply the scoped workspace edit"
		model.MissionEvidence = 3
		model.Messages = previewMessages()
		model.OpenDeck(
			"CHANGE CONTROL // WORKSPACE WRITE",
			"Enter decide · Esc deny",
			"respond_permission",
			[]ui.OverlayItem{
				{ID: "allow_once", Label: "Allow once", Description: "Apply this scoped edit only", Meta: "RECOMMENDED"},
				{ID: "allow_repository", Label: "Always for this repository", Description: "Remember this tool and risk class here", Meta: "PERSIST"},
				{ID: "deny", Label: "Deny", Description: "Stop this operation", Meta: "SAFE"},
				{ID: "deny_note", Label: "Deny and say why", Description: "Correct the plan without losing context", Meta: "STEER"},
			},
			false,
		)
		model.Overlay.Question = "Update nexus/bridges/manager.py"
		model.Overlay.Provider = "write_file"
	default:
		model.Busy = true
		model.TaskID = "mission_alpha32"
		model.Phase = "ACTING"
		model.MissionID = "mission_alpha32"
		model.MissionProgress = 72
		model.MissionFocus = "Apply the scoped workspace edit"
		model.MissionEvidence = 3
		model.Messages = previewMessages()
		model.Activities = []ui.Activity{
			{Kind: "CONTEXT", Label: "Repository map", Status: "LOADED", Detail: "217 files indexed · branch main", TaskID: model.TaskID},
			{Kind: "PLAN", Label: "Execution contract", Status: "READY", Detail: "4 implementation slices · 6 checks", TaskID: model.TaskID},
			{Kind: "TOOL", Label: "atomic_edit", Status: "RUNNING", Detail: "Updating browser authorization broker", TaskID: model.TaskID},
		}
	}
	return model
}

func previewMessages() []ui.Message {
	now := time.Now()
	return []ui.Message{
		{Role: "YOU", Status: "SENT", Text: "Rebuild the mission interface, keep it honest, and verify the mobile flow.", Time: now},
		{Role: "NEXUS", Status: "THINKING", TaskID: "mission_alpha32", Text: "Repository mapped. I’m rebuilding the mission surface, preserving scoped approvals, and collecting fresh evidence as each slice completes.", Time: now},
	}
}

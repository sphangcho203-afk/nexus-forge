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
	state := flag.String("state", "working", "preview state: idle, working, provider, approval")
	flag.Parse()

	model := previewModel(strings.ToLower(strings.TrimSpace(*state)))
	fmt.Print(ui.Render(model, *width, *height, 1))
}

func previewModel(state string) *ui.Model {
	model := ui.NewModel("/data/data/com.termux/files/home/nexus-agent", "bridge", "codex", nil)
	model.Version = "0.5.0-alpha.25"
	model.SkipBoot()
	model.GitBranch = "main"
	model.FileCount = 217
	model.ToolCount = 14
	model.AgentCount = 5
	model.Bridge = "codex"
	model.BridgeName = "OpenAI Codex"
	model.Permission = "balanced"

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
		model.TaskID = "task_alpha21"
		model.Phase = "ACTING"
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
		model.TaskID = "task_alpha21"
		model.Phase = "ACTING"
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
		{Role: "YOU", Status: "SENT", Text: "Make provider authorization clear and verify the mobile flow.", Time: now},
		{Role: "NEXUS", Status: "THINKING", TaskID: "task_alpha21", Text: "Repository mapped. I’m rebuilding the authorization handoff and keeping account secrets inside each provider’s official CLI.", Time: now},
	}
}

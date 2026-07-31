package ui

import (
	"encoding/json"
	"fmt"
	"path"
	"sort"
	"strings"
	"time"

	"nexus.local/forge/ui/internal/protocol"
)

type Message struct {
	Role      string
	Status    string
	Text      string
	Provider  string
	Agent     string
	Time      time.Time
	Completed time.Time
	TaskID    string
	Kind      string
	Category  string
}

type BootStep struct {
	ID       string
	Label    string
	Detail   string
	Status   string
	Duration time.Duration
}

type Activity struct {
	Kind     string
	Label    string
	Status   string
	Detail   string
	Time     time.Time
	Duration time.Duration
	TaskID   string
}

type FailureInfo struct {
	Category    string
	Provider    string
	Model       string
	Message     string
	RequestSent bool
	Retryable   bool
	Time        time.Time
}

type SubmissionInfo struct {
	Text     string
	Mode     string
	Agent    string
	Priority bool
}

type Notice struct {
	Level  string
	Title  string
	Detail string
	Action string
	Time   time.Time
}

type Command struct {
	Name          string
	Description   string
	TakesArgument bool
	ArgumentHint  string
	Aliases       []string
	Category      string
}

type OverlayItem struct {
	ID          string
	Label       string
	Description string
	Meta        string
}

type Overlay struct {
	Kind       string
	Title      string
	Hint       string
	Action     string
	Items      []OverlayItem
	Index      int
	Query      []rune
	Filterable bool
	Provider   string
	Value      string
	Secret     []rune
	Loading    bool
	Question   string
	Answer     string
}

func (o *Overlay) QueryText() string  { return string(o.Query) }
func (o *Overlay) SecretText() string { return string(o.Secret) }

func (o *Overlay) FilteredItems() []OverlayItem {
	query := strings.ToLower(strings.TrimSpace(o.QueryText()))
	result := make([]OverlayItem, 0, len(o.Items))
	for _, item := range o.Items {
		if o.Filterable && query != "" {
			haystack := strings.ToLower(item.ID + " " + item.Label + " " + item.Description + " " + item.Meta)
			if !strings.Contains(haystack, query) {
				continue
			}
		}
		result = append(result, item)
	}
	if o.Action == "insert_file_mention" {
		sort.SliceStable(result, func(i, j int) bool {
			left := contextFileRank(result[i], query)
			right := contextFileRank(result[j], query)
			if left != right {
				return left < right
			}
			return strings.ToLower(result[i].Label) < strings.ToLower(result[j].Label)
		})
	}
	return result
}

func contextFileRank(item OverlayItem, query string) int {
	name := strings.ToLower(strings.TrimSpace(item.Label))
	base := path.Base(name)
	stem := strings.TrimSuffix(base, path.Ext(base))
	match := 5
	switch {
	case query == "":
		match = 4
	case base == query:
		match = 0
	case stem == query:
		match = 1
	case strings.HasPrefix(base, query):
		match = 2
	case strings.Contains(base, query):
		match = 3
	case strings.Contains(name, query):
		match = 4
	}
	depth := strings.Count(name, "/")
	hiddenPenalty := 0
	for _, part := range strings.Split(name, "/") {
		if strings.HasPrefix(part, ".") {
			hiddenPenalty += 25
		}
	}
	return match*10000 + depth*100 + hiddenPenalty + len(name)
}

func (o *Overlay) Move(delta int) {
	items := o.FilteredItems()
	if len(items) == 0 {
		o.Index = 0
		return
	}
	o.Index = (o.Index + delta) % len(items)
	if o.Index < 0 {
		o.Index += len(items)
	}
}

func (o *Overlay) Selected() (OverlayItem, bool) {
	items := o.FilteredItems()
	if len(items) == 0 {
		return OverlayItem{}, false
	}
	if o.Index >= len(items) {
		o.Index = len(items) - 1
	}
	return items[o.Index], true
}

var fallbackCommands = []Command{
	{Name: "/connect", Description: "Open NEXUS Provider Control", Category: "providers"},
	{Name: "/credentials", Description: "Open NEXUS Provider Control for credentials and routes", Aliases: []string{"/edit-provider", "/provider-settings"}, Category: "providers"},
	{Name: "/providers", Description: "Open NEXUS Provider Control", Category: "providers"},
	{Name: "/models", Description: "Search and select a live model", Category: "providers"},
	{Name: "/provider", Description: "Choose an account, local model, API, or offline engine", TakesArgument: true, ArgumentHint: "PROVIDER", Category: "providers"},
	{Name: "/connections", Description: "Manage official accounts, MCP tools, and service APIs", Category: "providers"},
	{Name: "/model", Description: "Open the live model selector", TakesArgument: true, ArgumentHint: "MODEL", Category: "providers"},
	{Name: "/provider-test", Description: "Test endpoint, authentication, and live models", TakesArgument: true, ArgumentHint: "PROVIDER", Category: "providers"},
	{Name: "/provider-add", Description: "Create a named compatible provider profile", TakesArgument: true, ArgumentHint: "NAME", Category: "providers"},
	{Name: "/provider-remove", Description: "Delete a custom provider profile", TakesArgument: true, ArgumentHint: "NAME", Category: "providers"},
	{Name: "/hub", Description: "Open the preferred-agent hub", Category: "bridges"},
	{Name: "/agent-use", Description: "Select NEXUS, Codex, Claude Code, Cursor, or Hermes", TakesArgument: true, ArgumentHint: "AGENT", Category: "bridges"},
	{Name: "/agent-login", Description: "Run the selected agent's official sign-in flow", TakesArgument: true, ArgumentHint: "AGENT", Category: "bridges"},
	{Name: "/agent-status", Description: "Refresh installation, version, and sign-in status", TakesArgument: true, ArgumentHint: "AGENT", Category: "bridges"},
	{Name: "/agent-open", Description: "Open an installed agent's native terminal interface", TakesArgument: true, ArgumentHint: "AGENT", Category: "bridges"},
	{Name: "/agent-update", Description: "Run an installed agent's official updater", TakesArgument: true, ArgumentHint: "AGENT", Category: "bridges"},
	{Name: "/agent-logout", Description: "Run an installed agent's official logout flow", TakesArgument: true, ArgumentHint: "AGENT", Category: "bridges"},
	{Name: "/codex-security", Description: "Open the official Codex Security handoff", Category: "bridges"},
	{Name: "/run", Description: "Run the controlled engineering agent", TakesArgument: true, ArgumentHint: "TASK", Category: "agent"},
	{Name: "/plan", Description: "Create a structured execution plan", TakesArgument: true, ArgumentHint: "TASK", Category: "agent"},
	{Name: "/review", Description: "Review code without modifying files", TakesArgument: true, ArgumentHint: "TASK", Category: "agent"},
	{Name: "/debug", Description: "Investigate a failure and propose a verified fix", TakesArgument: true, ArgumentHint: "TASK", Category: "agent"},
	{Name: "/security", Description: "Run an authorised defensive security audit", TakesArgument: true, ArgumentHint: "SCOPE", Category: "agent"},
	{Name: "/docs", Description: "Improve technical documentation", TakesArgument: true, ArgumentHint: "TASK", Category: "agent"},
	{Name: "/btw", Description: "Ask a quick context-aware question without interrupting or saving it", TakesArgument: true, ArgumentHint: "QUESTION", Aliases: []string{"/side"}, Category: "agent"},
	{Name: "/cancel", Description: "Cancel the active task", Category: "agent"},
	{Name: "/map", Description: "Build and display a repository map", Category: "workspace"},
	{Name: "/index", Description: "Refresh repository context", Category: "workspace"},
	{Name: "/git", Description: "Show Git status", Category: "workspace"},
	{Name: "/diff", Description: "Show the current Git diff", Category: "workspace"},
	{Name: "/test", Description: "Run the repository test workflow through the agent", TakesArgument: true, ArgumentHint: "TARGET", Category: "workspace"},
	{Name: "/read", Description: "Read a UTF-8 workspace file", TakesArgument: true, ArgumentHint: "FILE", Category: "workspace"},
	{Name: "/search", Description: "Search workspace text with ripgrep", TakesArgument: true, ArgumentHint: "QUERY", Category: "workspace"},
	{Name: "/shell", Description: "Run an approved local workspace command", TakesArgument: true, ArgumentHint: "COMMAND", Category: "workspace"},
	{Name: "/audit", Description: "Run the local defensive source and secret audit", Category: "workspace"},
	{Name: "/hash", Description: "Calculate SHA-256 for a workspace file", TakesArgument: true, ArgumentHint: "FILE", Category: "workspace"},
	{Name: "/inspect", Description: "Inspect metadata for an authorised local binary", TakesArgument: true, ArgumentHint: "FILE", Category: "workspace"},
	{Name: "/deps", Description: "Inventory local dependency manifests", Category: "workspace"},
	{Name: "/perm-audit", Description: "Audit workspace file permissions", Category: "workspace"},
	{Name: "/ports", Description: "List local listening sockets without external scanning", Category: "workspace"},
	{Name: "/apk", Description: "Inspect metadata for an authorised local APK", TakesArgument: true, ArgumentHint: "FILE", Category: "workspace"},
	{Name: "/tools", Description: "Inspect tools, schemas, and risk levels", Category: "workspace"},
	{Name: "/agents", Description: "Inspect specialist agents", Category: "workspace"},
	{Name: "/brain", Description: "Inspect the cognitive core, loop, gates, and recovery policy", Category: "workspace"},
	{Name: "/fabric", Description: "Inspect mission budgets, agent teams, provider circuits, and skill contracts", Category: "mission"},
	{Name: "/memory", Description: "Inspect persistent memory records", Category: "workspace"},
	{Name: "/mission", Description: "Open the canonical mission control summary", Category: "mission"},
	{Name: "/evidence", Description: "Inspect evidence and verification records for the active mission", Category: "mission"},
	{Name: "/changes", Description: "Inspect workspace-changing tool activity for the active mission", Category: "mission"},
	{Name: "/team", Description: "Inspect specialist assignments and workflow ownership", Category: "mission"},
	{Name: "/world", Description: "Inspect observed facts, unknowns, constraints, and risks", Category: "mission"},
	{Name: "/skills", Description: "Inspect installed NEXUS skills", Category: "skills"},
	{Name: "/skill", Description: "Run an installed skill through the permission system", TakesArgument: true, ArgumentHint: "SKILL", Category: "skills"},
	{Name: "/sessions", Description: "Browse recent sessions", Category: "session"},
	{Name: "/resume", Description: "Resume a saved session", Category: "session"},
	{Name: "/fork", Description: "Fork a saved session into a new branch", Category: "session"},
	{Name: "/checkpoints", Description: "List rollback checkpoints", Category: "session"},
	{Name: "/checkpoint", Description: "Create a checkpoint for selected files", TakesArgument: true, ArgumentHint: "FILES", Category: "session"},
	{Name: "/undo", Description: "Restore a rollback checkpoint", TakesArgument: true, ArgumentHint: "CHECKPOINT", Category: "session"},
	{Name: "/new", Description: "Start a fresh conversation", Category: "session"},
	{Name: "/compact", Description: "Compact the visible thread while preserving the saved session", Category: "session"},
	{Name: "/clear", Description: "Clear the visible conversation", Category: "session"},
	{Name: "/setup", Description: "Open the guided NEXUS first-run and system setup", Category: "system"},
	{Name: "/status", Description: "Show runtime, provider, workspace, and task status", Category: "system"},
	{Name: "/doctor", Description: "Show runtime diagnostics", Category: "system"},
	{Name: "/health", Description: "Run the full local reliability check", Category: "system"},
	{Name: "/repair", Description: "Repair safe local state and quarantine damaged sessions", Category: "system"},
	{Name: "/support", Description: "Create a privacy-preserving support bundle", Category: "system"},
	{Name: "/activity", Description: "Show recent structured activity events", Category: "system"},
	{Name: "/permissions", Description: "Choose strict, balanced, or autonomous mode", Category: "system"},
	{Name: "/theme", Description: "Select a restrained visual theme", Category: "interface"},
	{Name: "/motion", Description: "Choose full, reduced, or disabled motion", Category: "interface"},
	{Name: "/about", Description: "Show NEXUS architecture and safety boundaries", Category: "interface"},
	{Name: "/terms", Description: "Review NEXUS terms, privacy, and safe-use boundaries", Category: "interface"},
	{Name: "/font", Description: "Show the optional, reversible Termux font controls", Category: "interface"},
	{Name: "/workspace", Description: "Show workspace classification and file telemetry", Category: "system"},
	{Name: "/route", Description: "Show provider route and fallback state", Category: "providers"},
	{Name: "/usage", Description: "Show local session activity and elapsed time", Category: "system"},
	{Name: "/recovery", Description: "Show recovery options for the last failed request", Category: "system"},
	{Name: "/retry", Description: "Retry the last submitted task", Category: "agent"},
	{Name: "/keymap", Description: "Show the universal keyboard control map", Category: "interface"},
	{Name: "/layout", Description: "Choose system, expanded, or compact layout", Category: "interface"},
	{Name: "/details", Description: "Toggle expanded activity details", Category: "interface"},
	{Name: "/boot", Description: "Replay the FORGE startup sequence", Category: "interface"},
	{Name: "/help", Description: "Show commands and keyboard controls", Category: "interface"},
	{Name: "/exit", Description: "Close NEXUS cleanly", Category: "interface"},
}

type Model struct {
	Version             string
	Workspace           string
	WorkspaceKind       string
	GitBranch           string
	FileCount           int
	Provider            string
	ProviderModel       string
	Bridge              string
	BridgeName          string
	Permission          string
	SessionID           string
	TaskID              string
	MissionID           string
	MissionStatus       string
	MissionProgress     int
	MissionFocusID      string
	MissionFocus        string
	MissionRevision     int
	MissionScale        string
	MissionRisk         string
	MissionSurface      string
	MissionApproval     string
	MissionStrategy     string
	MissionWorkCount    int
	MissionEvidence     int
	MissionBlockers     int
	MissionTeamCount    int
	MissionBudgetPct    int
	MissionBudgetTools  int
	MissionBudgetWrites int
	ProviderHealth      string
	Phase               string
	Agent               string
	Theme               string
	Motion              string
	Layout              string
	Details             bool
	Composer            []rune
	Cursor              int
	Messages            []Message
	Activities          []Activity
	Commands            []Command
	Busy                bool
	CommandOpen         bool
	CommandIndex        int
	Overlay             *Overlay
	Scroll              int
	Started             time.Time
	BootUntil           time.Time
	BootSteps           []BootStep
	PhaseChanged        time.Time
	LastCoreEvent       time.Time
	BusySince           time.Time
	LastError           string
	LastFailure         *FailureInfo
	LastSubmit          SubmissionInfo
	LastSideQuestion    string
	LastSideAnswer      string
	Notice              *Notice
	PendingExternal     *protocol.BridgeAction
	Queue               []SubmissionInfo
	PendingSteerCancel  bool
	ToolCount           int
	AgentCount          int
	AgreementLines      []string
	SetupComplete       bool
	Quit                bool
}

func NewModel(workspace, provider, providerModel string, commandSpecs []protocol.CommandSpec) *Model {
	commands := append([]Command(nil), fallbackCommands...)
	if len(commandSpecs) > 0 {
		commands = make([]Command, 0, len(commandSpecs))
		for _, spec := range commandSpecs {
			commands = append(commands, Command{
				Name:          spec.Name,
				Description:   spec.Description,
				TakesArgument: spec.TakesArgument,
				ArgumentHint:  spec.ArgumentHint,
				Aliases:       append([]string(nil), spec.Aliases...),
				Category:      spec.Category,
			})
		}
	}
	sort.SliceStable(commands, func(i, j int) bool {
		return strings.ToLower(commands[i].Name) < strings.ToLower(commands[j].Name)
	})
	now := localNow()
	probe := ProbeWorkspace(workspace)
	model := &Model{
		Version:        protocol.ReleaseVersion,
		Workspace:      workspace,
		WorkspaceKind:  probe.Kind,
		GitBranch:      probe.Branch,
		FileCount:      probe.FileCount,
		Provider:       provider,
		ProviderModel:  providerModel,
		Bridge:         "native",
		BridgeName:     "NEXUS Native",
		Permission:     "balanced",
		Phase:          "READY",
		MissionStatus:  "idle",
		ProviderHealth: "ready",
		Agent:          "orchestrator",
		Theme:          "forge-graphite",
		Motion:         "full",
		Layout:         "system",
		Started:        now,
		BootUntil:      now.Add(4200 * time.Millisecond),
		PhaseChanged:   now,
		LastCoreEvent:  now,
		Commands:       commands,
		Messages:       nil,
	}
	model.AddActivity("CORE", "JSON-RPC bridge", "ONLINE", "Python core connected", "")
	model.AddActivity("UI", "FORGE renderer", "READY", "System console active", "")
	workspaceKind := probe.Kind
	if workspaceKind == "RAW" {
		workspaceKind = "FOLDER"
	}
	model.AddActivity("WORKSPACE", workspaceKind, "READY", fmt.Sprintf("%d files · %s", probe.FileCount, probe.Root), "")
	return model
}

func (m *Model) SetNotice(level, title, detail, action string) {
	m.Notice = &Notice{Level: level, Title: title, Detail: detail, Action: action, Time: localNow()}
}

func (m *Model) ClearNotice() { m.Notice = nil }

func (m *Model) QueueSubmission(info SubmissionInfo, displayText string) {
	if strings.TrimSpace(info.Agent) == "" {
		info.Agent = "orchestrator"
	}
	if strings.TrimSpace(info.Mode) == "" {
		info.Mode = "agent"
	}
	m.Queue = append(m.Queue, info)
	m.Messages = append(m.Messages, Message{Role: "YOU", Status: "QUEUED", Text: displayText, Kind: "user", Time: localNow()})
	m.LastSubmit = info
	m.Scroll = 0
	m.SetNotice("info", "Request queued", fmt.Sprintf("%d request(s) waiting", len(m.Queue)), "Ctrl+C cancels the active task")
}

func (m *Model) QueueUser(text string) {
	m.QueueSubmission(SubmissionInfo{Text: text, Mode: "auto", Agent: "orchestrator"}, text)
}

func (m *Model) QueueSteer(text string) {
	info := SubmissionInfo{Text: text, Mode: "auto", Agent: "orchestrator", Priority: true}
	m.Queue = append([]SubmissionInfo{info}, m.Queue...)
	m.Messages = append(m.Messages, Message{Role: "YOU", Status: "STEER", Text: text, Kind: "user", Time: localNow()})
	m.LastSubmit = info
	m.Scroll = 0
	m.SetNotice("info", "Steering active work", "The current turn is stopping; your correction will run next.", "Tab queues without interrupting")
}

func (m *Model) ActivateNextQueued() (SubmissionInfo, bool) {
	if len(m.Queue) == 0 {
		return SubmissionInfo{}, false
	}
	info := m.Queue[0]
	m.Queue = append([]SubmissionInfo(nil), m.Queue[1:]...)
	pendingStatus := "QUEUED"
	if info.Priority {
		pendingStatus = "STEER"
	}
	for index := range m.Messages {
		if m.Messages[index].Role == "YOU" &&
			m.Messages[index].Status == pendingStatus {
			m.Messages[index].Status = "SENT"
			break
		}
	}
	visibleAgent := info.Agent
	if info.Mode == "auto" {
		visibleAgent = ""
	}
	m.Messages = append(m.Messages, Message{
		Role: "NEXUS", Status: "THINKING", Provider: m.Provider + "/" + m.ProviderModel, Agent: visibleAgent, Kind: "assistant", Time: localNow(),
	})
	m.LastSubmit = info
	m.Busy = true
	m.Phase = "SENT"
	m.TaskID = ""
	m.LastFailure = nil
	m.ClearNotice()
	m.AddActivity("MESSAGE", "Queued request started", "SENT", truncatePlain(info.Text, 80), "")
	return info, true
}

func (m *Model) LoadHistory(messages []protocol.HistoryMessage) {
	m.Messages = nil
	now := localNow()
	for _, item := range messages {
		role := strings.ToUpper(strings.TrimSpace(item.Role))
		switch role {
		case "USER":
			m.Messages = append(m.Messages, Message{Role: "YOU", Status: "SENT", Text: item.Content, Kind: "user", Time: now})
		case "ASSISTANT":
			m.Messages = append(m.Messages, Message{Role: "NEXUS", Status: "DONE", Text: item.Content, Kind: "assistant", Agent: m.Agent, Time: now, Completed: now})
		}
	}
	m.Scroll = 0
}

func (m *Model) LastUserText() string {
	for index := len(m.Messages) - 1; index >= 0; index-- {
		if m.Messages[index].Role == "YOU" {
			return m.Messages[index].Text
		}
	}
	return ""
}

func (m *Model) CompactConversation() int {
	const keep = 12
	if len(m.Messages) <= keep {
		return 0
	}
	removed := len(m.Messages) - keep
	m.Messages = append([]Message(nil), m.Messages[removed:]...)
	if len(m.Activities) > 24 {
		m.Activities = append([]Activity(nil), m.Activities[len(m.Activities)-24:]...)
	}
	m.Scroll = 0
	return removed
}

func (m *Model) ComposerText() string { return string(m.Composer) }

func (m *Model) InsertRune(r rune) {
	if m.Cursor < 0 || m.Cursor > len(m.Composer) {
		m.Cursor = len(m.Composer)
	}
	m.Composer = append(m.Composer, 0)
	copy(m.Composer[m.Cursor+1:], m.Composer[m.Cursor:])
	m.Composer[m.Cursor] = r
	m.Cursor++
	m.updateCommandState()
}

func (m *Model) Backspace() {
	if m.Cursor <= 0 || len(m.Composer) == 0 {
		return
	}
	copy(m.Composer[m.Cursor-1:], m.Composer[m.Cursor:])
	m.Composer = m.Composer[:len(m.Composer)-1]
	m.Cursor--
	m.updateCommandState()
}

func (m *Model) MoveCursor(delta int) {
	m.Cursor += delta
	if m.Cursor < 0 {
		m.Cursor = 0
	}
	if m.Cursor > len(m.Composer) {
		m.Cursor = len(m.Composer)
	}
}

func (m *Model) SetComposer(text string) {
	m.Composer = []rune(text)
	m.Cursor = len(m.Composer)
	m.updateCommandState()
}

func (m *Model) ClearComposer() {
	m.Composer = nil
	m.Cursor = 0
	m.CommandOpen = false
	m.CommandIndex = 0
}

func (m *Model) updateCommandState() {
	text := m.ComposerText()
	m.CommandOpen = m.Overlay == nil && strings.HasPrefix(text, "/") && !strings.ContainsAny(text, " \n\t")
	if !m.CommandOpen {
		m.CommandIndex = 0
		return
	}
	filtered := m.FilteredCommands()
	if len(filtered) == 0 {
		m.CommandIndex = 0
	} else if m.CommandIndex >= len(filtered) {
		m.CommandIndex = len(filtered) - 1
	}
}

func (m *Model) FilteredCommands() []Command {
	query := strings.ToLower(strings.TrimPrefix(m.ComposerText(), "/"))
	if query == "" {
		return append([]Command(nil), m.Commands...)
	}
	var result []Command
	for _, command := range m.Commands {
		if strings.Contains(strings.ToLower(strings.TrimPrefix(command.Name, "/")), query) ||
			strings.Contains(strings.ToLower(command.Description), query) ||
			strings.Contains(strings.ToLower(command.Category), query) {
			result = append(result, command)
		}
	}
	return result
}

func (m *Model) FindCommand(name string) (Command, bool) {
	name = strings.ToLower(name)
	for _, command := range m.Commands {
		if strings.ToLower(command.Name) == name {
			return command, true
		}
		for _, alias := range command.Aliases {
			if strings.ToLower(alias) == name {
				return command, true
			}
		}
	}
	return Command{}, false
}

func (m *Model) SelectCommand(delta int) {
	commands := m.FilteredCommands()
	if len(commands) == 0 {
		return
	}
	m.CommandIndex = (m.CommandIndex + delta) % len(commands)
	if m.CommandIndex < 0 {
		m.CommandIndex += len(commands)
	}
}

func (m *Model) SelectedCommand() (Command, bool) {
	commands := m.FilteredCommands()
	if len(commands) == 0 || m.CommandIndex >= len(commands) {
		return Command{}, false
	}
	return commands[m.CommandIndex], true
}

func (m *Model) ChooseCommand(command Command) {
	if command.TakesArgument {
		m.SetComposer(command.Name + " ")
		m.CommandOpen = false
		return
	}
	m.ClearComposer()
}

func (m *Model) AddSystem(status, text string) {
	m.Messages = append(m.Messages, Message{Role: "SYSTEM", Status: status, Text: text, Kind: "system", Time: localNow()})
	m.Scroll = 0
}

func (m *Model) AddError(status, text string) {
	m.Messages = append(m.Messages, Message{Role: "ERROR", Status: status, Text: text, Kind: "error", Time: localNow()})
	m.Scroll = 0
}

func (m *Model) FailActive(title, detail, action string) {
	m.Busy = false
	m.SetPhase("FAILED")
	m.SetNotice("error", title, detail, action)
	if index := m.assistantIndex(m.TaskID); index >= 0 {
		m.Messages[index].Status = "FAILED"
		m.Messages[index].Completed = localNow()
		if strings.TrimSpace(m.Messages[index].Text) == "" {
			m.Messages[index].Text = detail
		}
	}
}

func (m *Model) AddActivity(kind, label, status, detail, taskID string) {
	m.Activities = append(m.Activities, Activity{Kind: kind, Label: label, Status: status, Detail: detail, Time: localNow(), TaskID: taskID})
	if len(m.Activities) > 120 {
		m.Activities = append([]Activity(nil), m.Activities[len(m.Activities)-120:]...)
	}
}

func (m *Model) ActiveRoute() string {
	if m.Bridge != "" && m.Bridge != "native" {
		name := strings.TrimSpace(m.BridgeName)
		if name == "" {
			name = strings.ToUpper(m.Bridge)
		}
		return name
	}
	return m.Provider + "/" + m.ProviderModel
}

func (m *Model) AddUser(text string) {
	m.LastSubmit = SubmissionInfo{Text: text, Mode: "auto", Agent: "orchestrator"}
	m.LastFailure = nil
	m.ClearNotice()
	m.Messages = append(m.Messages, Message{Role: "YOU", Status: "SENT", Text: text, Kind: "user", Time: localNow()})
	m.Messages = append(m.Messages, Message{
		Role: "NEXUS", Status: "THINKING", Provider: m.ActiveRoute(), Kind: "assistant", Time: localNow(),
	})
	m.Phase = "SENT"
	m.Busy = true
	m.Scroll = 0
	m.AddActivity("MESSAGE", "Request accepted", "SENT", truncatePlain(text, 80), "")
}

func (m *Model) AddTaskUser(prefix, text string) {
	mode := strings.TrimPrefix(prefix, "/")
	m.LastSubmit = SubmissionInfo{Text: text, Mode: mode, Agent: m.Agent}
	m.Messages = append(m.Messages, Message{Role: "YOU", Status: "QUEUED", Text: prefix + " " + text, Kind: "user", Time: localNow()})
	m.Messages = append(m.Messages, Message{
		Role: "NEXUS", Status: "THINKING", Provider: m.ActiveRoute(), Agent: m.Agent, Kind: "assistant", Time: localNow(),
	})
	m.Busy = true
	m.Scroll = 0
	m.AddActivity("AGENT", prefix, "QUEUED", truncatePlain(text, 80), "")
}

func truncatePlain(text string, limit int) string {
	runes := []rune(strings.TrimSpace(text))
	if len(runes) <= limit {
		return string(runes)
	}
	return string(runes[:limit-1]) + "…"
}

func (m *Model) assistantIndex(taskID string) int {
	for index := len(m.Messages) - 1; index >= 0; index-- {
		message := m.Messages[index]
		if message.Role == "NEXUS" && (message.TaskID == "" || message.TaskID == taskID) {
			return index
		}
	}
	return -1
}

func numericInt(value any) int {
	switch typed := value.(type) {
	case int:
		return typed
	case int64:
		return int(typed)
	case float64:
		return int(typed)
	case json.Number:
		parsed, _ := typed.Int64()
		return int(parsed)
	default:
		return 0
	}
}

func numericFloat(value any) float64 {
	switch typed := value.(type) {
	case float64:
		return typed
	case float32:
		return float64(typed)
	case int:
		return float64(typed)
	case int64:
		return float64(typed)
	case json.Number:
		parsed, _ := typed.Float64()
		return parsed
	default:
		return 0
	}
}

func (m *Model) ApplyEvent(event protocol.Event) {
	now := localNow()
	wasBusy := m.Busy
	m.LastCoreEvent = now
	defer func() {
		if m.Busy && (!wasBusy || m.BusySince.IsZero()) {
			m.BusySince = now
		}
		if !m.Busy {
			m.BusySince = time.Time{}
		}
	}()
	data := event.Data
	switch event.Type {
	case "mission.state":
		m.MissionID = stringValue(data["missionId"])
		if taskID := stringValue(data["taskId"]); taskID != "" {
			m.TaskID = taskID
		}
		if status := stringValue(data["status"]); status != "" {
			m.MissionStatus = status
			switch strings.ToLower(status) {
			case "running", "waiting", "recovering", "created":
				m.Busy = true
			case "completed", "failed", "cancelled", "paused":
				m.Busy = false
			}
		}
		if phase := stringValue(data["phase"]); phase != "" {
			m.SetPhase(phase)
		}
		if provider := stringValue(data["provider"]); provider != "" {
			m.Provider = provider
		}
		if providerModel := stringValue(data["model"]); providerModel != "" {
			m.ProviderModel = providerModel
		}
		if agent := stringValue(data["agent"]); agent != "" {
			m.Agent = agent
		}
		if permission := stringValue(data["permissionMode"]); permission != "" {
			m.Permission = permission
		}
		m.ProviderHealth = stringValue(data["providerHealth"])
		m.MissionFocusID = stringValue(data["focusId"])
		m.MissionFocus = stringValue(data["focus"])
		m.MissionProgress = numericInt(data["progressPercent"])
		m.MissionRevision = numericInt(data["revision"])
		if scope, ok := data["scopeAssessment"].(map[string]any); ok {
			m.MissionScale = stringValue(scope["scale"])
			m.MissionRisk = stringValue(scope["risk"])
			m.MissionSurface = stringValue(scope["changeSurface"])
		}
		if approval, ok := data["missionApproval"].(map[string]any); ok {
			m.MissionApproval = stringValue(approval["status"])
		}
		if strategy, ok := data["strategy"].(map[string]any); ok {
			m.MissionStrategy = stringValue(strategy["mode"])
		}
		if workflow, ok := data["workflow"].(map[string]any); ok {
			if nodes, ok := workflow["nodes"].([]any); ok {
				m.MissionWorkCount = len(nodes)
			}
		}
		m.MissionEvidence = numericInt(data["evidenceCount"])
		m.MissionBlockers = numericInt(data["blockerCount"])
		if team, ok := data["team"].(map[string]any); ok {
			switch assignments := team["assignments"].(type) {
			case map[string]any:
				m.MissionTeamCount = len(assignments)
			case []any:
				m.MissionTeamCount = len(assignments)
			}
		}
		if budget, ok := data["missionBudget"].(map[string]any); ok {
			m.MissionBudgetPct = int(numericFloat(budget["utilisation"])*100 + 0.5)
			if remaining, ok := budget["remaining"].(map[string]any); ok {
				m.MissionBudgetTools = numericInt(remaining["tool_calls"])
				m.MissionBudgetWrites = numericInt(remaining["workspace_writes"])
			}
		}
	case "phase.changed":
		if phase, ok := data["phase"].(string); ok {
			m.SetPhase(phase)
		}
	case "bridge.selected":
		if bridge, ok := data["bridge"].(string); ok && bridge != "" {
			m.Bridge = bridge
		}
		if name, ok := data["name"].(string); ok && name != "" {
			m.BridgeName = name
		}
		m.AddActivity("AGENT", m.BridgeName, "SELECTED", "Preferred execution agent updated", event.TaskID)
	case "bridge.started":
		bridge := stringValue(data["bridge"])
		if bridge != "" {
			m.Bridge = bridge
			m.Agent = bridge
		}
		m.AddActivity("AGENT", strings.ToUpper(bridge), "DELEGATED", truncatePlain(stringValue(data["task"]), 100), event.TaskID)
	case "bridge.activity":
		m.AddActivity("TOOL", stringValue(data["label"]), strings.ToUpper(stringValue(data["status"])), stringValue(data["event"]), event.TaskID)
	case "provider.selected":
		if provider, ok := data["provider"].(string); ok {
			m.Provider = provider
		}
		if model, ok := data["model"].(string); ok {
			m.ProviderModel = model
		}
	case "provider.tested":
		status := "FAILED"
		if ok, exists := data["ok"].(bool); exists && ok {
			status = "READY"
		}
		detail := stringValue(data["detail"])
		if count, exists := data["modelCount"]; exists {
			detail = fmt.Sprintf("%s · %v model(s)", detail, count)
		}
		m.AddActivity("LINK", stringValue(data["provider"]), status, detail, event.TaskID)
	case "model.selected":
		if provider, ok := data["provider"].(string); ok {
			m.Provider = provider
		}
		if model, ok := data["model"].(string); ok {
			m.ProviderModel = model
		}
	case "task.classified":
		agent := stringValue(data["agent"])
		route := stringValue(data["route"])
		if index := m.assistantIndex(event.TaskID); index >= 0 {
			if route == "direct" {
				m.Messages[index].Agent = ""
			} else if agent != "" {
				m.Messages[index].Agent = agent
			}
		}
		if route != "direct" {
			if agent != "" {
				m.Agent = agent
			}
			detail := fmt.Sprintf("%s · %s complexity · %v-step budget", stringValue(data["kind"]), stringValue(data["complexity"]), data["iterationBudget"])
			m.AddActivity("INTELLIGENCE", m.Agent, "ROUTED", detail, event.TaskID)
		}
	case "contract.created":
		m.AddActivity("CONTRACT", stringValue(data["agent"]), "LOCKED", truncatePlain(stringValue(data["goal"]), 100), event.TaskID)
	case "brain.initialized":
		m.AddActivity("BRAIN", stringValue(data["protocol"]), "ONLINE", fmt.Sprintf("%v workstreams · %v invariants", data["workstreams"], data["invariants"]), event.TaskID)
	case "brain.cycle.started":
		phase := stringValue(data["phase"])
		if phase != "" {
			m.SetPhase(phase)
		}
		m.AddActivity("LOOP", fmt.Sprintf("Cycle %v", data["cycle"]), "RUNNING", fmt.Sprintf("%v%% · focus %s", data["progressPercent"], stringValue(data["focusId"])), event.TaskID)
	case "brain.focus":
		m.AddActivity("FOCUS", stringValue(data["focusId"]), "LOCKED", truncatePlain(stringValue(data["focus"]), 100), event.TaskID)
	case "brain.action.accepted":
		m.SetPhase("ACT")
		m.AddActivity("CRITIC", stringValue(data["focusId"]), "READY", "Next action passed cognitive gates", event.TaskID)
	case "brain.action.rejected":
		m.SetPhase("REFLECT")
		m.AddActivity("CRITIC", stringValue(data["focusId"]), "REJECTED", "Action violated the task or evidence contract", event.TaskID)
	case "brain.observation":
		status := "DONE"
		if ok, exists := data["ok"].(bool); exists && !ok {
			status = "FAILED"
		}
		m.SetPhase("OBSERVE")
		m.AddActivity("OBSERVE", stringValue(data["tool"]), status, fmt.Sprintf("%v%% complete", data["progressPercent"]), event.TaskID)
	case "brain.reflection":
		m.SetPhase("REFLECT")
		status := "REVISED"
		if progress, _ := data["progress"].(bool); progress {
			status = "READY"
		}
		m.AddActivity("REFLECT", stringValue(data["focusId"]), status, truncatePlain(stringValue(data["strategy"]), 100), event.TaskID)
	case "brain.progress":
		m.AddActivity("PROGRESS", stringValue(data["focusId"]), "TRACKED", fmt.Sprintf("%v%% · verified %v", data["progressPercent"], data["verificationObserved"]), event.TaskID)
	case "brain.completed":
		m.SetPhase("REPORT")
		m.AddActivity("BRAIN", "Completion gate", "DONE", fmt.Sprintf("%v cycles · %v%%", data["cycles"], data["progressPercent"]), event.TaskID)
	case "recovery.started":
		m.SetPhase("PLANNING")
		m.AddActivity("RECOVERY", stringValue(data["failedTool"]), "REPLAN", stringValue(data["message"]), event.TaskID)
	case "plan.revised":
		m.AddActivity("PLAN", "Execution strategy", "REVISED", "A materially different plan was generated", event.TaskID)
	case "verification.started":
		m.SetPhase("VERIFYING")
		m.AddActivity("VERIFY", "Evidence gate", "RUNNING", stringValue(data["message"]), event.TaskID)
	case "verification.completed":
		m.AddActivity("VERIFY", "Evidence gate", "DONE", stringValue(data["message"]), event.TaskID)
	case "agent.started":
		m.TaskID = event.TaskID
		if agent, ok := data["agent"].(string); ok && agent != "" {
			m.Agent = agent
		}
		m.AddActivity("AGENT", m.Agent, "STARTED", stringValue(data["task"]), event.TaskID)
	case "context.loaded":
		m.AddActivity("CONTEXT", "Workspace context", "LOADED", fmt.Sprintf("%v files", data["files"]), event.TaskID)
	case "context.mentioned":
		files, _ := data["files"].([]any)
		m.AddActivity("CONTEXT", "Attached files", "LOADED", fmt.Sprintf("%d explicit mention(s)", len(files)), event.TaskID)
	case "model.request.started":
		m.TaskID = event.TaskID
		if index := m.assistantIndex(event.TaskID); index >= 0 {
			m.Messages[index].TaskID = event.TaskID
			m.Messages[index].Status = "THINKING"
			provider, _ := data["provider"].(string)
			model, _ := data["model"].(string)
			m.Messages[index].Provider = provider + "/" + model
		}
		m.AddActivity("MODEL", "Provider request", "STARTED", m.Provider+"/"+m.ProviderModel, event.TaskID)
	case "model.delta":
		if index := m.assistantIndex(event.TaskID); index >= 0 {
			text, _ := data["text"].(string)
			m.Messages[index].TaskID = event.TaskID
			m.Messages[index].Status = "STREAMING"
			m.Messages[index].Text += text
		}
	case "model.request.completed":
		if index := m.assistantIndex(event.TaskID); index >= 0 {
			m.Messages[index].Status = "DONE"
			m.Messages[index].Completed = localNow()
		}
		m.AddActivity("MODEL", "Provider request", "DONE", fmt.Sprintf("%v characters", data["characters"]), event.TaskID)
	case "plan.created":
		if index := m.assistantIndex(event.TaskID); index >= 0 {
			encoded, _ := json.MarshalIndent(data["plan"], "", "  ")
			m.Messages[index].TaskID = event.TaskID
			m.Messages[index].Status = "PLAN READY"
			m.Messages[index].Text = string(encoded)
		}
		m.AddActivity("PLAN", "Execution plan", "READY", "Structured plan created", event.TaskID)
	case "step.started":
		message, _ := data["message"].(string)
		m.SetPhase("ACTING")
		m.AddActivity("STEP", "Agent step", "RUNNING", message, event.TaskID)
	case "tool.started":
		m.SetPhase("TOOL")
		m.AddActivity("TOOL", stringValue(data["name"]), "RUNNING", stringValue(data["summary"]), event.TaskID)
	case "mission.scope.assessed":
		m.MissionScale = stringValue(data["scale"])
		m.MissionRisk = stringValue(data["risk"])
		m.MissionSurface = stringValue(data["changeSurface"])
		m.AddActivity("SCOPE", strings.ToUpper(m.MissionScale), "ASSESSED", m.MissionSurface+" · "+m.MissionRisk+" risk", event.TaskID)
	case "mission.approval.requested":
		approvalID := stringValue(data["approvalId"])
		scale := strings.ToUpper(stringValue(data["scale"]))
		risk := strings.ToUpper(stringValue(data["risk"]))
		surface := stringValue(data["changeSurface"])
		summary := stringValue(data["summary"])
		reasons := make([]string, 0)
		if values, ok := data["reasons"].([]any); ok {
			for _, value := range values {
				if text := strings.TrimSpace(fmt.Sprint(value)); text != "" {
					reasons = append(reasons, "• "+text)
				}
			}
		}
		question := "OUTCOME\n" + summary + "\n\nCHANGE SURFACE  " + surface + "\nRISK  " + risk
		if len(reasons) > 0 {
			question += "\n\nWHY THIS CHECKPOINT\n" + strings.Join(reasons, "\n")
		}
		items := []OverlayItem{
			{ID: "approve", Label: "Approve mission", Description: "Begin under current controls", Meta: "ONE MISSION"},
		}
		if strictAvailable, _ := data["strictAvailable"].(bool); strictAvailable {
			items = append(items, OverlayItem{ID: "approve_strict", Label: "Approve with strict controls", Description: "Ask before each risky action", Meta: "MAX CONTROL"})
		}
		items = append(items, OverlayItem{ID: "deny", Label: "Deny and revise", Description: "Cancel before execution", Meta: "SAFE"})
		m.OpenDeck("MISSION CHECKPOINT // "+scale, "Enter decide · Esc keeps mission paused", "respond_mission_approval", items, false)
		m.Overlay.Value = approvalID
		m.Overlay.Question = question
		m.MissionScale = strings.ToLower(scale)
		m.MissionRisk = strings.ToLower(risk)
		m.MissionSurface = surface
		m.MissionApproval = "pending"
		m.MissionStatus = "waiting"
		m.Busy = true
		if m.MissionID == "" {
			m.MissionID = event.TaskID
		}
		if m.TaskID == "" {
			m.TaskID = event.TaskID
		}
		m.SetPhase("MISSION APPROVAL")
		m.AddActivity("CONTROL", "Large mission checkpoint", "WAITING", scale+" · "+risk+" risk", event.TaskID)
	case "mission.approval.resolved":
		decision := stringValue(data["decision"])
		if accepted, _ := data["accepted"].(bool); accepted {
			m.MissionApproval = "approved"
		} else {
			m.MissionApproval = "denied"
		}
		if mode := stringValue(data["permissionMode"]); mode != "" {
			m.Permission = mode
		}
		m.AddActivity("CONTROL", "Mission checkpoint", strings.ToUpper(decision), stringValue(data["risk"]), event.TaskID)
	case "permission.requested":
		approvalID := stringValue(data["approvalId"])
		tool := stringValue(data["tool"])
		risk := strings.ToUpper(strings.ReplaceAll(stringValue(data["risk"]), "_", " "))
		summary := stringValue(data["summary"])
		items := []OverlayItem{
			{ID: "allow_once", Label: "Allow once", Description: "Approve only this request", Meta: risk},
		}
		if persistent, _ := data["persistentAllowed"].(bool); persistent {
			items = append(items, OverlayItem{
				ID: "always_repo", Label: "Always for this repository",
				Description: "Remember only this tool in this repo", Meta: "SCOPED",
			})
		}
		items = append(items,
			OverlayItem{ID: "deny", Label: "Deny", Description: "Stop this operation", Meta: "SAFE"},
			OverlayItem{ID: "deny_note", Label: "Deny and say why", Description: "Send a short correction to the agent", Meta: "OPTIONAL"},
		)
		m.OpenDeck("CHANGE CONTROL // "+strings.ToUpper(tool), "Enter choose · Esc keeps request pending", "respond_permission", items, false)
		m.Overlay.Value = approvalID
		m.Overlay.Provider = tool
		m.Overlay.Question = summary
		m.SetPhase("WAITING APPROVAL")
		m.AddActivity("PERMISSION", tool, "WAITING", risk+" · repository scoped", event.TaskID)
	case "permission.resolved":
		decision := stringValue(data["decision"])
		m.AddActivity("PERMISSION", stringValue(data["tool"]), strings.ToUpper(decision), stringValue(data["risk"]), event.TaskID)
	case "tool.completed":
		status := "DONE"
		if ok, exists := data["ok"].(bool); exists && !ok {
			status = "FAILED"
		}
		m.AddActivity("TOOL", stringValue(data["name"]), status, truncatePlain(stringValue(data["output"]), 100), event.TaskID)
	case "report.ready":
		m.AddActivity("REPORT", "Final evidence", "READY", "Completion report prepared", event.TaskID)
	case "agent.completed":
		if index := m.assistantIndex(event.TaskID); index >= 0 {
			content, _ := data["content"].(string)
			m.Messages[index].TaskID = event.TaskID
			m.Messages[index].Status = "COMPLETED"
			m.Messages[index].Completed = localNow()
			m.Messages[index].Text = content
			m.Messages[index].Agent = m.Agent
		}
		m.AddActivity("AGENT", m.Agent, "DONE", "Task completed", event.TaskID)
	case "agent.failed":
		m.AddActivity("AGENT", m.Agent, "FAILED", stringValue(data["message"]), event.TaskID)
	case "task.completed":
		m.Busy = false
		m.SetPhase("DONE")
	case "task.cancelled":
		m.Busy = false
		m.SetPhase("READY")
		m.AddActivity("TASK", "Active task", "CANCELLED", "Cancelled by user", event.TaskID)
		if index := m.assistantIndex(event.TaskID); index >= 0 {
			m.Messages[index].Status = "CANCELLED"
		}
	case "task.failed":
		m.Busy = false
		m.SetPhase("FAILED")
		category := stringValue(data["category"])
		message := stringValue(data["message"])
		switch category {
		case "workspace", "session", "tool", "input", "external-agent":
			// Category-specific recovery is rendered inside the failed message card.
		}
		m.ClearNotice()
		m.AddActivity("TASK", category, "FAILED", truncatePlain(message, 100), event.TaskID)
		if index := m.assistantIndex(event.TaskID); index >= 0 {
			m.Messages[index].Status = "FAILED"
			m.Messages[index].Category = category
			m.Messages[index].Completed = localNow()
			m.Messages[index].Text = truncatePlain(message, 300)
		}
	case "provider.failed":
		m.Busy = false
		m.SetPhase("FAILED")
		message, _ := data["message"].(string)
		category, _ := data["category"].(string)
		provider, _ := data["provider"].(string)
		providerModel, _ := data["model"].(string)
		requestSent, _ := data["requestSent"].(bool)
		retryable, _ := data["retryable"].(bool)
		m.LastError = message
		m.LastFailure = &FailureInfo{
			Category: category, Provider: provider, Model: providerModel,
			Message: message, RequestSent: requestSent, Retryable: retryable, Time: localNow(),
		}
		m.ClearNotice()
		m.AddActivity("PROVIDER", provider, "FAILED", category+": "+message, event.TaskID)
		if index := m.assistantIndex(event.TaskID); index >= 0 {
			m.Messages[index].Status = "FAILED"
			m.Messages[index].Category = category
			m.Messages[index].Completed = localNow()
			m.Messages[index].Text = friendlyFailure(category, provider, message)
		} else {
			m.AddError("FAILED", message)
		}
	}
}

func friendlyFailure(category, provider, message string) string {
	name := strings.TrimSpace(provider)
	if name == "" {
		name = "The provider"
	} else {
		runes := []rune(name)
		runes[0] = []rune(strings.ToUpper(string(runes[0])))[0]
		name = string(runes)
	}
	switch category {
	case "credential_missing":
		return name + " is not connected."
	case "authentication":
		return name + " rejected the saved credential."
	case "quota":
		return name + " has no quota available for this request."
	case "permission":
		return "This action needs approval before NEXUS can continue."
	default:
		clean := strings.TrimSpace(message)
		clean = strings.TrimPrefix(clean, "All providers failed:")
		if clean == "" {
			clean = name + " could not complete the request."
		}
		return truncatePlain(clean, 220)
	}
}

func (m *Model) SetPhase(phase string) {
	if phase == "" {
		return
	}
	if m.Phase != phase {
		m.Phase = phase
		m.PhaseChanged = localNow()
	}
}

func (m *Model) SetBootTrace(started time.Time, steps []BootStep) {
	if started.IsZero() {
		started = localNow()
	}
	m.Started = started
	m.BootSteps = append([]BootStep(nil), steps...)
	m.ReplayBoot()
}

func (m *Model) BootActive() bool {
	return localNow().Before(m.BootUntil)
}

func (m *Model) SkipBoot() {
	m.BootUntil = localNow()
}

func (m *Model) ShouldAnimate() bool {
	if m.Motion == "off" {
		return false
	}
	if m.BootActive() {
		return true
	}
	if m.Busy || (m.Overlay != nil && m.Overlay.Loading) {
		return true
	}
	return localNow().Sub(m.PhaseChanged) < 1400*time.Millisecond
}

func (m *Model) ReplayBoot() {
	now := localNow()
	m.Started = now
	duration := 4200 * time.Millisecond
	if len(m.BootSteps) > 7 {
		duration += time.Duration(len(m.BootSteps)-7) * 180 * time.Millisecond
	}
	if m.Motion == "reduced" {
		duration = 2200 * time.Millisecond
	}
	if m.Motion == "off" {
		duration = 0
	}
	m.BootUntil = now.Add(duration)
}

func (m *Model) OpenRecovery() {
	if m.LastFailure == nil {
		return
	}
	failure := m.LastFailure
	title := "RECOVERY // " + strings.ToUpper(failure.Category)
	items := []OverlayItem{
		{ID: "models", Label: "Switch model", Description: "Open live models for " + failure.Provider, Meta: "RECOMMENDED"},
		{ID: "providers", Label: "Switch provider", Description: "Choose another connected provider", Meta: "SAFE"},
		{ID: "retry", Label: "Retry request", Description: "Repeat the last task with the current route", Meta: activeMeta(failure.Retryable)},
		{ID: "mock", Label: "Use local mock", Description: "Verify the UI and agent pipeline without API quota", Meta: "OFFLINE TEST"},
		{ID: "connect", Label: "Manage credential", Description: "Replace or add a provider key", Meta: "AUTH"},
		{ID: "dismiss", Label: "Dismiss", Description: "Keep the failure card and return to the composer", Meta: ""},
	}
	m.OpenDeck(title, "↑↓ select · →/Enter execute · ←/Esc dismiss", "recovery", items, false)
}

func (m *Model) OpenDeck(title, hint, action string, items []OverlayItem, filterable bool) {
	m.CommandOpen = false
	m.Overlay = &Overlay{Kind: "deck", Title: title, Hint: hint, Action: action, Items: items, Filterable: filterable}
}

func (m *Model) OpenSecret(provider string) {
	m.CommandOpen = false
	m.Overlay = &Overlay{
		Kind: "secret", Title: "NEXUS // PROVIDER CONTROL // CREDENTIAL · " + strings.ToUpper(provider),
		Hint: "Encrypted locally · live-tested before save · Enter verify · Esc cancel", Action: "connect_save", Provider: provider,
	}
}

func (m *Model) OpenText(title, hint, action, provider, initial string) {
	m.CommandOpen = false
	m.Overlay = &Overlay{
		Kind: "text", Title: title, Hint: hint, Action: action, Provider: provider, Query: []rune(initial),
	}
}

func (m *Model) OpenAside(question, answer string, loading bool) {
	m.CommandOpen = false
	m.Overlay = &Overlay{
		Kind:     "aside",
		Title:    "QUICK QUESTION",
		Hint:     "Esc/Enter close · / run a command",
		Action:   "ephemeral",
		Question: question,
		Answer:   answer,
		Loading:  loading,
	}
}

func (m *Model) OpenOnboardingWelcome() {
	m.SkipBoot()
	m.OpenDeck(
		"NEXUS // INITIALIZATION · 01/04",
		"↑↓ choose · Enter continue · Esc remains inside setup",
		"onboarding_welcome",
		[]OverlayItem{
			{ID: "begin", Label: "Begin system setup", Description: "Review boundaries, choose control mode, and select an engine path", Meta: "RECOMMENDED"},
			{ID: "exit", Label: "Exit NEXUS", Description: "No setup state or credentials will be changed", Meta: "SAFE"},
		},
		false,
	)
	m.Overlay.Question = "A guided first run. No shell prompts, copied tokens, or hidden defaults."
}

func (m *Model) OpenOnboardingTerms() {
	items := make([]OverlayItem, 0, len(m.AgreementLines)+2)
	for index, line := range m.AgreementLines {
		items = append(items, OverlayItem{
			ID: fmt.Sprintf("boundary:%d", index+1), Label: fmt.Sprintf("Boundary %02d", index+1), Description: line, Meta: "REVIEW",
		})
	}
	items = append(items,
		OverlayItem{ID: "accept", Label: "Accept and continue", Description: "Record this agreement locally and continue setup", Meta: "ENTER"},
		OverlayItem{ID: "exit", Label: "Exit without accepting", Description: "Close NEXUS without changing setup state", Meta: "SAFE"},
	)
	m.OpenDeck("NEXUS // INITIALIZATION · 02/04 · SAFE USE", "↑↓ review · Enter select · Esc returns to welcome", "onboarding_terms", items, false)
	m.Overlay.Question = "Your account and repository remain yours. Provider sign-in stays with the provider."
}

func (m *Model) OpenOnboardingPermissions() {
	m.OpenDeck(
		"NEXUS // INITIALIZATION · 03/04 · CHANGE CONTROL",
		"↑↓ choose · Enter apply · Esc returns to safe use",
		"onboarding_permission",
		[]OverlayItem{
			{ID: "strict", Label: "Strict", Description: "Ask before every write, process, or network-sensitive action", Meta: "MAX CONTROL"},
			{ID: "balanced", Label: "Balanced", Description: "Read freely; ask before meaningful workspace or system changes", Meta: "RECOMMENDED"},
			{ID: "autonomous", Label: "Autonomous", Description: "Broader execution with repository-scoped safety boundaries", Meta: "ADVANCED"},
		},
		false,
	)
	m.Overlay.Question = "This can be changed later with /permissions."
}

func (m *Model) OpenOnboardingRoute() {
	m.OpenDeck(
		"NEXUS // INITIALIZATION · 04/04 · ENGINE PATH",
		"↑↓ choose · Enter finish · Esc returns to change control",
		"onboarding_route",
		[]OverlayItem{
			{ID: "offline", Label: "Start offline", Description: "Use NEXUS Mock to verify the full interface and tool pipeline without quota", Meta: "SAFE DEFAULT"},
			{ID: "providers", Label: "Connect an API provider", Description: "Open branded Provider Control after setup", Meta: "API"},
			{ID: "agents", Label: "Connect a coding-agent CLI", Description: "Open Agent Hub for Codex, Claude Code, Cursor, or Hermes", Meta: "OFFICIAL AUTH"},
		},
		false,
	)
	m.Overlay.Question = "Nothing is activated until its route passes verification."
}

func (m *Model) CloseOverlay() { m.Overlay = nil }

func (m *Model) OpenHelp() {
	commands := append([]Command(nil), m.Commands...)
	sort.SliceStable(commands, func(i, j int) bool {
		return strings.ToLower(commands[i].Name) < strings.ToLower(commands[j].Name)
	})
	items := make([]OverlayItem, 0, len(commands))
	for _, command := range commands {
		label := command.Name
		if command.ArgumentHint != "" {
			label += " " + command.ArgumentHint
		}
		meta := strings.ToUpper(command.Category)
		items = append(items, OverlayItem{
			ID: command.Name, Label: label, Description: command.Description, Meta: meta,
		})
	}
	m.OpenDeck("HELP · COMMANDS", "Type to search · ↑↓ choose · Enter insert · Esc close", "insert_help_command", items, true)
}

func (m *Model) OpenTerms(backAction string) {
	m.OpenDeck(
		"TERMS · SAFE USE",
		"↑↓ review · Enter back · Esc back",
		backAction,
		[]OverlayItem{
			{
				ID: "repo", Label: "Your repository",
				Description: "Use only code and systems you own or are authorised to change",
				Meta:        "SCOPE",
			},
			{
				ID: "accounts", Label: "Your accounts",
				Description: "Official CLI sign-in stays with that provider; NEXUS does not copy login tokens",
				Meta:        "PRIVACY",
			},
			{
				ID: "review", Label: "Review important changes",
				Description: "NEXUS can make mistakes; inspect diffs, commands, and results",
				Meta:        "REQUIRED",
			},
			{
				ID: "permissions", Label: "You stay in control",
				Description: "Sensitive actions ask before running and remembered grants stay repo/tool scoped",
				Meta:        "CONTROL",
			},
			{ID: "back", Label: "Back", Description: "Return to the previous screen", Meta: ""},
		},
		false,
	)
}

func (m *Model) HelpText() string {
	commands := append([]Command(nil), m.Commands...)
	sort.SliceStable(commands, func(i, j int) bool {
		return strings.ToLower(commands[i].Name) < strings.ToLower(commands[j].Name)
	})
	var builder strings.Builder
	builder.WriteString(fmt.Sprintf("%d CORE COMMANDS\n", len(commands)))
	current := ""
	for _, command := range commands {
		if command.Category != current {
			current = command.Category
			builder.WriteString("\n" + strings.ToUpper(current) + "\n")
		}
		display := command.Name
		if command.ArgumentHint != "" {
			display += " " + command.ArgumentHint
		}
		builder.WriteString(fmt.Sprintf("%-23s %s\n", display, command.Description))
	}
	builder.WriteString("\n↑↓ select · →/Enter confirm · ←/Esc back · PgUp/PgDn scroll · Ctrl+C cancel/exit")
	return builder.String()
}

package ui

import (
	"fmt"
	"path/filepath"
	"strings"
	"time"
	"unicode/utf8"
)

const (
	reset = "\x1b[0m"
	bold  = "\x1b[1m"
	dim   = "\x1b[2m"
)

type palette struct {
	brand, primary, secondary, success, warning, failure, info, border, selected, input, ghost string
}

func colors(theme string) palette {
	switch theme {
	case "monochrome":
		return palette{
			brand: "\x1b[1m", primary: "\x1b[37m", secondary: "\x1b[2m", success: "\x1b[37m",
			warning: "\x1b[1m", failure: "\x1b[1m", info: "\x1b[37m", border: "\x1b[2m",
			selected: "\x1b[1m", input: "\x1b[37m", ghost: "\x1b[2m",
		}
	case "high-contrast":
		return palette{
			brand: "\x1b[1;97m", primary: "\x1b[97m", secondary: "\x1b[37m",
			success: "\x1b[1;97m", warning: "\x1b[1;97m", failure: "\x1b[1;97m",
			info: "\x1b[1;97m", border: "\x1b[37m", selected: "\x1b[1;97m",
			input: "\x1b[97m", ghost: "\x1b[2;37m",
		}
	default: // forge-graphite
		return palette{
			brand: "\x1b[38;5;141m", primary: "\x1b[38;5;255m", secondary: "\x1b[38;5;250m",
			success: "\x1b[38;5;84m", warning: "\x1b[38;5;214m", failure: "\x1b[38;5;203m",
			info: "\x1b[38;5;45m", border: "\x1b[38;5;239m", selected: "\x1b[1;97;48;5;24m",
			input: "\x1b[38;5;255m", ghost: "\x1b[38;5;245m",
		}
	}
}

var fullSpinner = []string{"◢", "◣", "◤", "◥", "◆", "◇"}
var reducedSpinner = []string{"◇", "◆"}

func Render(m *Model, width, height int, frame int) string {
	if width < 16 {
		width = 16
	}
	if height < 5 {
		height = 5
	}
	p := colors(m.Theme)
	if m.BootActive() {
		return renderBoot(m, width, height, frame, p)
	}
	if height < 16 || width < 34 {
		return renderTiny(m, width, height, frame, p)
	}
	if width <= 80 && !m.Details {
		return renderMobile(m, width, height, frame, p)
	}

	composerLines, cursorLine := renderComposer(m, width-6, p)
	maxComposer := 6
	if m.Layout == "compact" {
		maxComposer = 3
	} else if m.Layout == "expanded" {
		maxComposer = 8
	}
	composerHeight := clamp(len(composerLines)+2, 3, maxComposer)
	if len(composerLines) > composerHeight-2 {
		composerLines = composerLines[len(composerLines)-(composerHeight-2):]
		cursorLine = clamp(cursorLine, 0, len(composerLines)-1)
	}

	deckLines := renderDeckArea(m, width, frame, p)
	activityLines := renderLiveRail(m, width, frame, p)
	noticeLines := renderNotice(m, width, p)
	headerLines := 3
	footerLines := composerHeight + 3
	fixed := headerLines + footerLines + len(deckLines) + len(activityLines) + len(noticeLines)
	conversationHeight := height - fixed
	if conversationHeight < 4 {
		conversationHeight = 4
	}

	var out strings.Builder
	out.WriteString("\x1b[H")
	for _, line := range renderHeader(m, width, frame, p) {
		writeLine(&out, line, width, p)
	}
	for _, line := range noticeLines {
		writeLine(&out, line, width, p)
	}
	writeLine(&out, sectionRule("CONVERSATION", sessionLabel(m), width, p), width, p)

	conversation := conversationLines(m, width-4, p)
	if len(m.Messages) == 0 && !m.Busy && m.Layout != "compact" {
		conversation = idleLaunchpad(m, width-4, conversationHeight, p)
	}
	start := len(conversation) - conversationHeight - m.Scroll
	if start < 0 {
		start = 0
	}
	end := min(len(conversation), start+conversationHeight)
	visible := append([]string(nil), conversation[start:end]...)
	for len(visible) < conversationHeight {
		visible = append(visible, "")
	}
	for _, line := range visible {
		writeLine(&out, frameLine(line, width, p), width, p)
	}

	for _, line := range activityLines {
		writeLine(&out, line, width, p)
	}
	for _, line := range deckLines {
		writeLine(&out, line, width, p)
	}

	writeLine(&out, sectionRule("COMPOSE", inputModeLabel(m), width, p), width, p)
	for index := 0; index < composerHeight-2; index++ {
		content := ""
		if index < len(composerLines) {
			content = composerLines[index]
		}
		prefix := "  "
		if index == cursorLine {
			prefix = p.brand + "» " + reset
		}
		line := p.border + "┃" + reset + p.input + prefix + content + reset
		writeLine(&out, line, width, p)
	}
	footer := fmt.Sprintf("%s└─%s %s/btw%s aside  %sEnter%s steer  %sTab%s queue  %sCtrl+C%s stop",
		p.border, reset,
		p.brand, reset,
		p.brand, reset,
		p.brand, reset,
		p.secondary, reset,
	)
	writeLine(&out, footer, width, p)
	return out.String()
}

func renderTiny(m *Model, width, height, frame int, p palette) string {
	state := "READY"
	stateStyle := p.success
	if m.Busy {
		state = strings.ToUpper(m.Phase)
		stateStyle = p.warning
	} else if m.LastFailure != nil {
		state = "RECOVERY"
		stateStyle = p.failure
	}
	lines := make([]string, 0, height)
	lines = append(lines, joinSides(p.brand+bold+"◆ NEXUS"+reset, stateStyle+state+reset, width, p))
	lines = append(lines, truncateANSI(p.secondary+truncate(m.ActiveRoute(), width)+reset, width, p))

	bodyHeight := max(1, height-4)
	conversation := conversationLines(m, max(8, width-2), p)
	if len(conversation) == 0 {
		conversation = []string{p.secondary + "Type a task or / for commands" + reset}
	}
	start := max(0, len(conversation)-bodyHeight-m.Scroll)
	end := min(len(conversation), start+bodyHeight)
	for _, line := range conversation[start:end] {
		lines = append(lines, truncateANSI(line, width, p))
	}
	for len(lines) < height-2 {
		lines = append(lines, "")
	}

	composer, _ := renderComposer(m, max(4, width-3), p)
	input := ""
	if len(composer) > 0 {
		input = composer[len(composer)-1]
	}
	lines = append(lines, truncateANSI(p.brand+"» "+reset+p.input+input+reset, width, p))
	footer := p.secondary + "/btw aside · /help · Ctrl+C stop" + reset
	if m.Busy {
		footer = p.warning + spinnerGlyph(m, frame) + reset + p.secondary + " working · Enter steer · Tab queue" + reset
	}
	lines = append(lines, truncateANSI(footer, width, p))

	if len(lines) > height {
		lines = lines[:height]
	}
	var out strings.Builder
	out.WriteString("[H")
	for _, line := range lines {
		writeLine(&out, line, width, p)
	}
	return out.String()
}

func renderMobile(m *Model, width, height, frame int, p palette) string {
	state := "READY"
	stateStyle := p.success
	if m.MissionStatus != "" && m.MissionStatus != "idle" {
		state = strings.ToUpper(strings.ReplaceAll(m.MissionStatus, "_", " "))
	}
	if m.Busy {
		stateStyle = p.warning
	} else if strings.Contains(state, "FAILED") || m.LastFailure != nil {
		stateStyle = p.failure
	}
	project := filepath.Base(m.Workspace)
	if m.GitBranch != "" {
		project += "/" + m.GitBranch
	}
	missionLabel := "IDLE"
	if m.MissionID != "" {
		missionLabel = truncate(m.MissionID, max(8, width/3))
	}
	providerHealth := strings.ToUpper(strings.ReplaceAll(m.ProviderHealth, "_", " "))
	if providerHealth == "" {
		providerHealth = "UNKNOWN"
	}
	header := []string{
		joinSides(
			p.brand+bold+"◆ NEXUS // MISSION "+compactRelease(m.Version)+reset,
			stateStyle+bold+state+reset,
			width,
			p,
		),
		joinSides(
			p.secondary+"MISSION"+reset+" "+p.primary+missionLabel+reset+
				p.ghost+fmt.Sprintf(" · %d%%", m.MissionProgress)+reset,
			p.secondary+"ACCESS"+reset+" "+p.warning+strings.ToUpper(m.Permission)+reset,
			width,
			p,
		),
		joinSides(
			p.secondary+"ENGINE"+reset+" "+p.info+truncate(m.ActiveRoute(), max(10, width/2-9))+reset,
			p.secondary+"LINK"+reset+" "+p.primary+truncate(providerHealth, max(8, width/3))+reset,
			width,
			p,
		),
		mobilePhaseRail(m, width, frame, p),
	}

	notices := renderNotice(m, width, p)
	panel := mobilePanelLines(m, width, height, frame, p)
	conversation := mobileConversationLines(m, width, p)

	composer, _ := renderComposer(m, max(4, width-3), p)
	input := ""
	if len(composer) > 0 {
		input = composer[len(composer)-1]
	}
	commandMode := "SEND"
	controls := p.brand + "/provider" + reset + p.secondary + " engine  " + p.brand + "/btw" + reset + p.secondary + " aside  " + p.primary + "Enter" + reset + p.secondary + " send" + reset
	if m.Busy {
		commandMode = "STEER"
		controls = p.warning + spinnerGlyph(m, frame) + reset + p.secondary + " active  " + p.brand + "/btw" + reset + p.secondary + " aside  " + p.primary + "Enter steer  Tab queue" + reset
	}
	footer := []string{
		p.border + "╭─" + reset + " " + p.secondary + "COMMAND // " + commandMode + reset,
		p.border + "│" + reset + " " + p.info + "› " + reset + p.input + input + reset,
		p.border + "╰─" + reset + " " + controls,
		p.ghost + "NEXUS may be wrong · review important changes" + reset,
	}

	available := height - len(header) - len(notices) - len(footer)
	if available < 1 {
		available = 1
	}
	var execution []string
	if len(panel) == 0 && m.Busy {
		execution = mobileExecutionLines(m, width, frame, p)
		if len(execution) > max(1, available/2) {
			execution = execution[:max(1, available/2)]
		}
	}
	if len(panel) > 0 {
		panel = trimMobilePanel(panel, max(1, available-4))
	}

	bodyHeight := available - len(panel) - len(execution)
	if bodyHeight < 1 {
		bodyHeight = 1
	}
	if len(conversation) == 0 {
		if m.MissionID != "" && m.Busy {
			conversation = mobileTaskFieldLines(m, width, bodyHeight, p)
		} else {
			conversation = mobileIdleLines(m, width, bodyHeight, p)
		}
	}
	start := max(0, len(conversation)-bodyHeight-m.Scroll)
	end := min(len(conversation), start+bodyHeight)
	body := append([]string(nil), conversation[start:end]...)
	if m.Busy && m.MissionID == "" && len(body) < bodyHeight {
		body = append(body, mobileTaskFieldLines(m, width, bodyHeight-len(body), p)...)
	}
	for len(body) < bodyHeight {
		body = append(body, "")
	}

	lines := append([]string(nil), header...)
	lines = append(lines, notices...)
	lines = append(lines, body...)
	lines = append(lines, execution...)
	lines = append(lines, panel...)
	lines = append(lines, footer...)
	if len(lines) > height {
		overflow := len(lines) - height
		if overflow < len(body) {
			body = body[overflow:]
			lines = append([]string(nil), header...)
			lines = append(lines, notices...)
			lines = append(lines, body...)
			lines = append(lines, execution...)
			lines = append(lines, panel...)
			lines = append(lines, footer...)
		}
	}
	for len(lines) < height {
		lines = append(lines, "")
	}

	var out strings.Builder
	out.WriteString("\x1b[H")
	for _, line := range lines {
		writeLine(&out, line, width, p)
	}
	return out.String()
}

func mobilePhaseRail(m *Model, width, frame int, p palette) string {
	stages := []string{"ORIENT", "PLAN", "ACT", "VERIFY", "REFLECT", "REPORT"}
	active := activeStage(m.Phase)
	parts := make([]string, 0, len(stages))
	for index, stage := range stages {
		glyph, style := "◇", p.ghost
		if index < active {
			glyph, style = "✓", p.success
		} else if index == active {
			glyph, style = "◆", p.brand+bold
			if m.Busy {
				glyph, style = spinnerGlyph(m, frame), p.warning+bold
			}
		}
		parts = append(parts, style+glyph+" "+stage+reset)
	}
	return truncateANSI(strings.Join(parts, p.border+" ─ "+reset), width, p)
}

func trimMobilePanel(lines []string, limit int) []string {
	if limit <= 0 || len(lines) <= limit {
		return lines
	}
	if limit == 1 {
		return []string{lines[0]}
	}
	trimmed := append([]string(nil), lines[:limit-1]...)
	return append(trimmed, lines[len(lines)-1])
}

func compactRelease(version string) string {
	if strings.Contains(version, "-alpha.") {
		parts := strings.Split(version, "-alpha.")
		return "α." + parts[len(parts)-1]
	}
	return version
}

func mobileIdleLines(m *Model, width, height int, p palette) []string {
	project := filepath.Base(m.Workspace)
	space := project
	if m.GitBranch != "" {
		space += "/" + m.GitBranch
	}
	lines := []string{
		p.border + "╭─" + reset + " " + p.brand + bold + "SYSTEM MAP // READY" + reset,
		p.border + "│" + reset + " " + p.success + "◆" + reset + " " + p.secondary + "REPOSITORY" + reset + "      " + p.primary + truncate(fmt.Sprintf("%s · %d files", space, m.FileCount), max(8, width-23)) + reset,
		p.border + "│" + reset + " " + p.info + "◇" + reset + " " + p.secondary + "ENGINE" + reset + "          " + p.primary + truncate(m.ActiveRoute(), max(8, width-23)) + reset,
		p.border + "│" + reset + " " + p.warning + "◇" + reset + " " + p.secondary + "CHANGE CONTROL" + reset + "  " + p.primary + strings.ToUpper(m.Permission) + " · ASK BEFORE SENSITIVE ACTIONS" + reset,
		p.border + "├─" + reset + " " + p.secondary + "EXECUTION CONTRACT" + reset,
		p.border + "│" + reset + " " + p.ghost + "01 CONTEXT → 02 PLAN → 03 ACT → 04 VERIFY → 05 REPORT" + reset,
		p.border + "├─" + reset + " " + p.secondary + "COMMAND CHANNELS" + reset,
		p.border + "│" + reset + " " + p.info + "/provider" + reset + p.secondary + "  authorize an account, local model, or API" + reset,
		p.border + "│" + reset + " " + p.info + "/run" + reset + p.secondary + "       execute controlled repository work" + reset,
		p.border + "│" + reset + " " + p.info + "/btw" + reset + p.secondary + "       ask without interrupting active work" + reset,
		p.border + "├─" + reset + " " + p.secondary + "ACCOUNT BOUNDARY" + reset,
		p.border + "│" + reset + " " + p.brand + "◆" + reset + " " + p.primary + "Codex / Claude" + reset + p.secondary + "  official CLI owns browser session" + reset,
		p.border + "│" + reset + " " + p.info + "◇" + reset + " " + p.primary + "Local / API" + reset + p.secondary + "     explicit device configuration" + reset,
		p.border + "├─" + reset + " " + p.secondary + "REPOSITORY CONTROL" + reset,
		p.border + "│" + reset + " " + p.warning + "◇ WRITE" + reset + p.primary + "       sensitive changes require approval" + reset,
		p.border + "│" + reset + " " + p.warning + "◇ GRANTS" + reset + p.primary + "      repository + tool scoped" + reset,
		p.border + "│" + reset + " " + p.success + "◇ CHECKPOINT" + reset + p.primary + "  atomic recovery ledger ready" + reset,
		p.border + "├─" + reset + " " + p.secondary + "SESSION SYSTEMS" + reset,
		p.border + "│" + reset + " " + p.info + "◇ MEMORY" + reset + p.primary + "      local session ledger" + reset,
		p.border + "│" + reset + " " + p.info + "◇ CAPABILITY" + reset + p.primary + fmt.Sprintf("  %d tools · %d agents", m.ToolCount, m.AgentCount) + reset,
		p.border + "│" + reset + " " + p.success + "◇ PRIVACY" + reset + p.primary + "     no copied provider account secrets" + reset,
		p.border + "├─" + reset + " " + p.secondary + "INPUT ARCHITECTURE" + reset,
		p.border + "│" + reset + " " + p.info + "/" + reset + p.primary + " commands  " + p.info + "@" + reset + p.primary + " files  " + p.info + "!" + reset + p.primary + " approved shell" + reset,
		p.border + "│" + reset + " " + p.primary + "Enter send · Enter steer · Tab queue · Ctrl+C stop" + reset,
	}
	remaining := max(0, height-len(lines)-1)
	if remaining > 0 {
		nodes := []struct {
			label  string
			status string
		}{
			{"CONTEXT INDEX", "MOUNTED"},
			{"PROVIDER BROKER", "AWAITING ROUTE"},
			{"PERMISSION GATE", "ARMED"},
			{"EVENT LEDGER", "READY"},
			{"REPORT CHANNEL", "STANDBY"},
		}
		positions := map[int]struct {
			label  string
			status string
		}{}
		for index, node := range nodes {
			position := ((index + 1) * remaining) / (len(nodes) + 1)
			positions[position] = node
		}
		for slot := 0; slot < remaining; slot++ {
			if slot == 0 {
				lines = append(lines, p.border+"├─"+reset+" "+p.secondary+"COMMAND BUS // LOCAL"+reset)
				continue
			}
			if node, ok := positions[slot]; ok {
				lines = append(lines, truncateANSI(
					p.border+"│"+reset+"   "+p.brand+"◆"+reset+" "+p.secondary+padRight(node.label, 18)+reset+
						p.success+node.status+reset,
					width,
					p,
				))
				continue
			}
			lines = append(lines, p.border+"│"+reset+p.ghost+"   ┊"+reset)
		}
	}
	if height > 0 {
		lines = append(lines, p.border+"╰─"+reset+" "+p.brand+bold+"READY FOR INSTRUCTION"+reset)
	}
	if len(lines) > height {
		lines = lines[:height]
	}
	return lines
}

func mobileConversationLines(m *Model, width int, p palette) []string {
	var lines []string
	for _, message := range m.Messages {
		label, roleStyle, icon := "SYSTEM", p.secondary, "◇"
		switch message.Role {
		case "YOU":
			label, roleStyle, icon = "REQUEST", p.warning, "›"
		case "NEXUS":
			label, roleStyle, icon = "NEXUS", p.brand, "◆"
		case "ERROR":
			label, roleStyle, icon = "ISSUE", p.failure, "×"
		case "SYSTEM":
			label, roleStyle, icon = "SYSTEM", p.info, "◇"
		}
		status := "READY"
		if message.Status != "" {
			status = strings.ToUpper(message.Status)
		}
		lines = append(lines, p.border+"╭─"+reset+" "+roleStyle+bold+icon+" "+label+reset+p.ghost+" // "+status+reset)
		body := strings.TrimSpace(message.Text)
		if body == "" && message.Role == "NEXUS" {
			switch strings.ToUpper(message.Status) {
			case "CANCELLED", "REVISED":
				body = "Superseded by newer instruction."
			case "FAILED":
				body = "Execution stopped. Review the recovery actions below."
			default:
				body = ""
			}
		}
		for _, line := range WrapText(body, max(8, width-4)) {
			lines = append(lines, p.border+"│"+reset+" "+p.primary+line+reset)
		}
		if message.Role == "ERROR" || message.Status == "FAILED" {
			for _, action := range failureActions(message.Category) {
				lines = append(lines, p.border+"│"+reset+" "+p.brand+action.command+reset+p.secondary+"  "+action.description+reset)
			}
		}
		lines = append(lines, p.border+"╰─"+reset)
	}
	return lines
}

func mobileTaskFieldLines(m *Model, width, height int, p palette) []string {
	if height <= 0 {
		return nil
	}
	task := taskLabel(m)
	focus := strings.TrimSpace(m.MissionFocus)
	if focus == "" {
		focus = "Waiting for a mission contract"
	}
	missionStatus := strings.ToUpper(strings.ReplaceAll(m.MissionStatus, "_", " "))
	if missionStatus == "" || missionStatus == "IDLE" {
		missionStatus = "READY"
	}
	rows := []string{
		p.border + "╭─" + reset + " " + p.secondary + "MISSION FIELD // CANONICAL" + reset + p.ghost + "  " + task + reset,
		p.border + "│" + reset + " " + p.info + "STATUS" + reset + "       " + p.primary + missionStatus + fmt.Sprintf(" · %d%%", m.MissionProgress) + reset,
		p.border + "│" + reset + " " + p.info + "FOCUS" + reset + "        " + p.primary + truncate(focus, max(8, width-21)) + reset,
		p.border + "│" + reset + " " + p.info + "WORK ITEM" + reset + "    " + p.primary + firstNonEmpty(m.MissionFocusID, "UNASSIGNED") + reset,
		p.border + "│" + reset + " " + p.info + "SCOPE" + reset + "        " + p.primary + truncate(filepath.Base(m.Workspace), max(8, width-21)) + reset,
		p.border + "│" + reset + " " + p.info + "ROUTE" + reset + "        " + p.primary + truncate(m.ActiveRoute(), max(8, width-21)) + reset,
		p.border + "│" + reset + " " + p.info + "CHANGE POLICY" + reset + " " + p.primary + strings.ToUpper(m.Permission) + " · scoped approval" + reset,
		p.border + "│" + reset + " " + p.warning + "LEDGER" + reset + "       " + p.primary + fmt.Sprintf("revision %d · replayable", m.MissionRevision) + reset,
	}
	if height == 1 {
		return []string{rows[0]}
	}
	if height < len(rows)+1 {
		trimmed := append([]string(nil), rows[:height-1]...)
		return append(trimmed, p.border+"╰─"+reset)
	}
	for len(rows) < height-1 {
		glyph := "┊"
		if len(rows)%6 == 2 {
			glyph = "◇"
		}
		rows = append(rows, p.border+"│"+reset+p.ghost+"  "+glyph+reset)
	}
	return append(rows, p.border+"╰─"+reset)
}

func activityPipelineIndex(activity Activity) int {
	kind := strings.ToUpper(strings.TrimSpace(activity.Kind))
	switch kind {
	case "CONTEXT", "BRAIN", "LOOP", "FOCUS":
		return 0
	case "PLAN", "CONTRACT", "INTELLIGENCE", "CRITIC":
		return 1
	case "VERIFY":
		return 3
	case "REFLECT", "RECOVERY", "PROGRESS":
		return 4
	case "REPORT":
		return 5
	default:
		return 2
	}
}

func mobileExecutionLines(m *Model, width, frame int, p palette) []string {
	stages := []string{"ORIENT", "PLAN", "ACT", "VERIFY", "REFLECT", "REPORT"}
	active := activeStage(m.Phase)
	latest := map[int]Activity{}
	for _, activity := range m.Activities {
		if activity.TaskID != "" && m.TaskID != "" && activity.TaskID != m.TaskID {
			continue
		}
		latest[activityPipelineIndex(activity)] = activity
	}
	lines := []string{
		p.border + "╭─" + reset + " " + p.brand + bold + "EXECUTION // ACTIVE" + reset + p.ghost + "  " + strings.ToUpper(m.Phase) + reset,
	}
	for index, stage := range stages {
		glyph, style, detail := "◇", p.ghost, "queued"
		if index < active {
			glyph, style, detail = "✓", p.success, "completed"
		} else if index == active {
			glyph, style, detail = spinnerGlyph(m, frame), p.warning+bold, strings.ToLower(m.Phase)
		}
		if activity, ok := latest[index]; ok {
			detail = strings.TrimSpace(activity.Label)
			if strings.TrimSpace(activity.Detail) != "" {
				detail += " · " + strings.TrimSpace(activity.Detail)
			}
		}
		prefix := fmt.Sprintf("%02d %-7s", index+1, stage)
		lines = append(lines, truncateANSI(
			p.border+"│"+reset+" "+style+glyph+reset+" "+p.secondary+prefix+reset+"  "+p.primary+detail+reset,
			width,
			p,
		))
	}
	lines = append(lines, p.border+"╰─"+reset+" "+p.ghost+"Live stages update from verified core events"+reset)
	return lines
}

func mobilePanelLines(m *Model, width, height, frame int, p palette) []string {
	if m.Overlay == nil && !m.CommandOpen {
		return nil
	}
	if m.Overlay == nil {
		commands := m.FilteredCommands()
		lines := []string{p.brand + bold + "Commands" + reset}
		if len(commands) == 0 {
			return append(lines, p.failure+"No matching command"+reset)
		}
		limit := min(5, len(commands))
		start := max(0, m.CommandIndex-limit+1)
		for index := start; index < start+limit; index++ {
			marker := "  "
			style := p.secondary
			if index == m.CommandIndex {
				marker, style = "› ", p.primary+bold
			}
			command := commands[index]
			lines = append(lines, truncateANSI(style+marker+command.Name+"  "+command.Description+reset, width, p))
		}
		return lines
	}

	overlay := m.Overlay
	titlePrefix := "╭─ "
	if overlay.Action == "select_engine" {
		titlePrefix = ""
	}
	lines := []string{p.brand + bold + titlePrefix + overlay.Title + reset}
	if overlay.Kind == "aside" {
		lines = append(lines, p.secondary+"Q  "+overlay.Question+reset)
		if overlay.Loading {
			lines = append(lines, p.warning+spinnerGlyph(m, frame)+" answering without interrupting…"+reset)
		} else {
			for _, line := range WrapText(strings.TrimSpace(overlay.Answer), max(8, width-2)) {
				lines = append(lines, p.primary+line+reset)
			}
		}
		lines = append(lines, p.ghost+"ephemeral · not saved · Esc/Enter close · / command"+reset)
		return lines
	}
	if overlay.Kind == "secret" {
		masked := strings.Repeat("•", len(overlay.Secret))
		if masked == "" {
			masked = "paste key here"
		}
		return append(lines,
			p.brand+bold+"SECURE CREDENTIAL CHANNEL"+reset,
			p.secondary+"Provider  "+p.primary+strings.ToUpper(overlay.Provider)+reset,
			p.primary+masked+" ▏"+reset,
			p.secondary+overlay.Hint+reset,
			p.ghost+"Failed verification is not saved or activated."+reset,
		)
	}
	if overlay.Kind == "text" {
		value := overlay.QueryText()
		if value == "" {
			value = "enter value"
		}
		return append(lines, p.primary+value+" ▏"+reset, p.secondary+overlay.Hint+reset)
	}
	if overlay.Loading {
		lines = append(lines, p.warning+spinnerGlyph(m, frame)+" loading…"+reset)
	}
	if strings.HasPrefix(overlay.Action, "onboarding_") && strings.TrimSpace(overlay.Question) != "" {
		lines = append(lines, p.brand+bold+"FIRST RUN"+reset)
		for _, line := range WrapText(overlay.Question, max(8, width-2)) {
			lines = append(lines, p.secondary+line+reset)
		}
	}
	if overlay.Action == "respond_permission" && strings.TrimSpace(overlay.Question) != "" {
		for _, line := range WrapText(overlay.Question, max(8, width-2)) {
			lines = append(lines, p.secondary+line+reset)
		}
	}
	if overlay.Filterable {
		query := overlay.QueryText()
		if query == "" {
			query = "type to filter"
		}
		lines = append(lines, p.secondary+"Filter  "+p.primary+query+reset)
	}
	items := overlay.FilteredItems()
	if len(items) == 0 {
		return append(lines, p.failure+"No matching items"+reset, p.secondary+"Press / to run a command · Esc back"+reset)
	}
	limit := min(8, len(items))
	start := max(0, overlay.Index-limit+1)
	for index := start; index < start+limit; index++ {
		item := items[index]
		rowWidth, rowPrefix := width, ""
		if overlay.Action == "select_engine" {
			rowWidth, rowPrefix = max(8, width-2), " "
		}
		lines = append(lines, rowPrefix+mobileDeckRow(
			item,
			index == overlay.Index,
			rowWidth,
			overlay.Action == "respond_permission",
			p,
		))
		if overlay.Action == "select_engine" {
			lines = append(lines, "")
		}
	}
	if overlay.Action == "select_engine" {
		lines = append(lines,
			p.secondary+"AUTHORIZATION FLOW // OFFICIAL"+reset,
			p.border+"├─"+reset+" "+p.primary+"01 CLI opens the provider browser"+reset,
			p.border+"├─"+reset+" "+p.primary+"02 You choose and authorize the account there"+reset,
			p.border+"├─"+reset+" "+p.primary+"03 Official CLI keeps the account session"+reset,
			p.border+"└─"+reset+" "+p.primary+"04 NEXUS returns and refreshes route status"+reset,
			p.ghost+"Codex phone fallback: d · device-code authorization"+reset,
		)
	}
	hint := overlay.Hint
	if strings.TrimSpace(hint) == "" {
		hint = "↑↓ select · Enter open · / command · Esc back"
	}
	lines = append(lines, p.ghost+truncate(hint, width)+reset)
	return lines
}

func mobileDeckRow(item OverlayItem, selected bool, width int, wideLabel bool, p palette) string {
	inner := max(8, width)
	labelWidth := clamp(width/3, 14, 22)
	if wideLabel {
		labelWidth = clamp(width*2/5, 24, 30)
	}
	metaWidth := clamp(width/5, 9, 15)
	descriptionWidth := max(8, inner-labelWidth-metaWidth-4)
	prefix := "  "
	if selected {
		prefix = "› "
	}
	plain := prefix + padRight(item.Label, labelWidth) + " " +
		padRight(item.Description, descriptionWidth) + " " +
		padRight(item.Meta, metaWidth)
	plain = truncate(plain, inner)
	if selected {
		return p.selected + padRight(plain, inner) + reset
	}
	labelStyle := p.primary + bold
	if item.ID == "connections" || strings.Contains(item.ID, "_mcp") {
		labelStyle = p.info + bold
	} else if item.ID == "advanced" || item.ID == "connector_policy" {
		labelStyle = p.ghost
	}
	label := labelStyle + padRight(item.Label, labelWidth) + reset
	description := p.secondary + padRight(item.Description, descriptionWidth) + reset
	metaStyle := p.ghost
	upper := strings.ToUpper(item.Meta)
	switch {
	case strings.Contains(upper, "ACTIVE"), strings.Contains(upper, "READY"), strings.Contains(upper, "CONNECTED"):
		metaStyle = p.success
	case strings.Contains(upper, "SIGN"), strings.Contains(upper, "MISSING"), strings.Contains(upper, "OFFLINE"):
		metaStyle = p.warning
	case strings.Contains(upper, "FAILED"), strings.Contains(upper, "DENY"):
		metaStyle = p.failure
	}
	return truncateANSI(prefix+label+" "+description+" "+metaStyle+padRight(item.Meta, metaWidth)+reset, inner, p)
}

func renderBoot(m *Model, width, height, frame int, p palette) string {
	elapsed := localNow().Sub(m.Started)
	if elapsed < 0 {
		elapsed = 0
	}

	logoColumns := pixelLogoWidth()
	revealWindow := 900 * time.Millisecond
	if m.Motion == "reduced" {
		revealWindow = 420 * time.Millisecond
	}
	logoReveal := logoColumns
	if m.Motion != "off" && elapsed < revealWindow {
		logoReveal = int(float64(logoColumns) * float64(elapsed) / float64(revealWindow))
	}
	logoReveal = clamp(logoReveal, 0, logoColumns)
	scanColumn := -1
	if m.Motion == "full" && logoReveal < logoColumns {
		scanColumn = logoReveal
	} else if m.Motion == "full" && elapsed < 1500*time.Millisecond {
		scanColumn = (frame * 2) % max(1, logoColumns)
	}

	stepDelay := 1050 * time.Millisecond
	stepInterval := 300 * time.Millisecond
	if m.Motion == "reduced" {
		stepDelay = 500 * time.Millisecond
		stepInterval = 170 * time.Millisecond
	}
	visibleSteps := 0
	if m.Motion == "off" {
		visibleSteps = len(m.BootSteps)
	} else if elapsed >= stepDelay {
		visibleSteps = 1 + int((elapsed-stepDelay)/stepInterval)
		visibleSteps = clamp(visibleSteps, 0, len(m.BootSteps))
	}

	logo := pixelWordmark(logoReveal, scanColumn, p)
	traceRows := visibleSteps
	if height < 23 {
		traceRows = min(traceRows, 4)
	}
	traceStart := max(0, visibleSteps-traceRows)

	var content []string
	content = append(content, logo...)
	content = append(content,
		centerANSI(p.brand+bold+"NEXUS FORGE  ·  native agent runtime"+reset, width),
		"",
	)

	traceTitle := fmt.Sprintf("%sBOOT SEQUENCE%s  %s%d/%d modules%s", p.secondary+bold, reset, p.primary, visibleSteps, len(m.BootSteps), reset)
	content = append(content, centerANSI(traceTitle, width))

	if visibleSteps == 0 {
		content = append(content, centerANSI(p.warning+spinnerGlyph(m, frame)+reset+p.secondary+"  assembling native interface"+reset, width))
	} else {
		for _, step := range m.BootSteps[traceStart:visibleSteps] {
			content = append(content, centerANSI(renderBootStep(step, width-4, p), width))
		}
	}

	allVisible := visibleSteps == len(m.BootSteps) && len(m.BootSteps) > 0
	content = append(content, "")
	if allVisible {
		pulse := "◆"
		if m.Motion == "full" && frame%4 == 1 {
			pulse = "◇"
		}
		ready := fmt.Sprintf("%s%s SYSTEM READY%s  %s%s/%s%s", p.success+bold, pulse, reset, p.secondary, m.Provider, truncate(m.ProviderModel, 28), reset)
		content = append(content, centerANSI(ready, width))
	} else {
		content = append(content, centerANSI(p.ghost+"Esc skip  ·  Ctrl+C exit"+reset, width))
	}

	canvas := make([]string, height)
	startRow := max(0, height/2-len(content)/2)
	for index, line := range content {
		row := startRow + index
		if row >= 0 && row < height {
			canvas[row] = line
		}
	}

	var out strings.Builder
	out.WriteString("\x1b[H")
	for _, line := range canvas {
		writeLine(&out, line, width, p)
	}
	return out.String()
}

var pixelGlyphs = map[rune][]string{
	'N': {"█   █", "██  █", "█ █ █", "█  ██", "█   █"},
	'E': {"█████", "█    ", "████ ", "█    ", "█████"},
	'X': {"█   █", " █ █ ", "  █  ", " █ █ ", "█   █"},
	'U': {"█   █", "█   █", "█   █", "█   █", "█████"},
	'S': {"█████", "█    ", "█████", "    █", "█████"},
}

func rawPixelWordmark() []string {
	word := []rune("NEXUS")
	rows := make([]string, 5)
	for row := 0; row < 5; row++ {
		parts := make([]string, 0, len(word))
		for _, letter := range word {
			parts = append(parts, pixelGlyphs[letter][row])
		}
		rows[row] = strings.Join(parts, " ")
	}
	return rows
}

func pixelLogoWidth() int {
	rows := rawPixelWordmark()
	if len(rows) == 0 {
		return 0
	}
	return utf8.RuneCountInString(rows[0])
}

func pixelWordmark(reveal, scan int, p palette) []string {
	rows := rawPixelWordmark()
	result := make([]string, 0, len(rows))
	for _, row := range rows {
		var line strings.Builder
		for column, char := range []rune(row) {
			if char == ' ' {
				line.WriteRune(' ')
				continue
			}
			switch {
			case column > reveal:
				line.WriteString(p.ghost + "░" + reset)
			case column == scan:
				line.WriteString(p.primary + bold + string(char) + reset)
			default:
				line.WriteString(p.brand + bold + string(char) + reset)
			}
		}
		result = append(result, line.String())
	}
	return result
}

func renderBootStep(step BootStep, width int, p palette) string {
	glyph := "✓"
	statusStyle := p.success
	status := strings.ToUpper(step.Status)
	if status == "WARN" {
		glyph = "!"
		statusStyle = p.warning
	} else if status == "FAILED" || status == "ERROR" {
		glyph = "×"
		statusStyle = p.failure
	}
	duration := step.Duration.Round(time.Millisecond)
	if duration <= 0 {
		duration = time.Millisecond
	}
	left := fmt.Sprintf("%s%s%s %s%-9s%s %s%-19s%s", statusStyle+bold, glyph, reset, p.secondary, truncate(step.ID, 9), reset, p.primary, truncate(step.Label, 19), reset)
	right := fmt.Sprintf("%s%s · %s%s", p.secondary, truncate(step.Detail, max(12, width-visibleLen(left)-14)), duration, reset)
	return truncateANSI(joinSides(left, right, width, p), width, p)
}

func centerANSI(text string, width int) string {
	padding := max(0, (width-visibleLen(text))/2)
	return strings.Repeat(" ", padding) + text
}

func firstNonEmpty(values ...string) string {
	for _, value := range values {
		if strings.TrimSpace(value) != "" {
			return value
		}
	}
	return ""
}

func renderNotice(m *Model, width int, p palette) []string {
	if m.Notice == nil {
		return nil
	}
	style, glyph := p.info, "◆"
	switch strings.ToLower(m.Notice.Level) {
	case "error":
		style, glyph = p.failure, "×"
	case "warning":
		style, glyph = p.warning, "!"
	case "success":
		style, glyph = p.success, "✓"
	}
	left := fmt.Sprintf("%s%s %s%s", style+bold, glyph, m.Notice.Title, reset)
	right := p.secondary + m.Notice.Action + reset
	lines := []string{joinSides(left, right, width, p)}
	if strings.TrimSpace(m.Notice.Detail) != "" && width >= 52 {
		lines = append(lines, truncateANSI(p.border+"  "+reset+p.secondary+m.Notice.Detail+reset, width, p))
	}
	return lines
}

func renderHeader(m *Model, width, frame int, p palette) []string {
	project := filepath.Base(m.Workspace)
	state := "ONLINE"
	stateColor := p.success
	stateGlyph := "●"
	if m.Busy {
		state = strings.ToUpper(m.Phase)
		stateColor = p.warning
		stateGlyph = spinnerGlyph(m, frame)
	}
	if m.LastFailure != nil && !m.Busy {
		state = "PROVIDER ISSUE"
		stateColor = p.failure
		stateGlyph = "!"
	}
	topLeft := fmt.Sprintf("%s◆ NEXUS FORGE%s %s%s%s", p.brand+bold, reset, p.secondary, m.Version, reset)
	topRight := fmt.Sprintf("%s%s%s  %s%s %s%s", p.secondary, truncate(project, 18), reset, stateColor+bold, stateGlyph, state, reset)
	top := joinSides(topLeft, topRight, width, p)

	space := workspaceLabel(m.WorkspaceKind)
	if m.GitBranch != "" {
		space += "/" + m.GitBranch
	}
	routeLabel := "ROUTE"
	routeValue := m.Provider + "/" + truncate(m.ProviderModel, 24)
	if m.Bridge != "" && m.Bridge != "native" {
		routeLabel = "AGENT"
		routeValue = m.ActiveRoute()
	}
	route := fmt.Sprintf("%s%s%s %s%s%s", p.secondary, routeLabel, reset, p.primary, truncate(routeValue, 34), reset)
	mission := "IDLE"
	if m.MissionID != "" {
		mission = fmt.Sprintf("%s · %d%%", truncate(m.MissionID, 18), m.MissionProgress)
	}
	context := fmt.Sprintf("%sSPACE%s %s%s%s  %sMISSION%s %s  %sACCESS%s %s", p.secondary, reset, p.primary, space, reset, p.secondary, reset, mission, p.secondary, reset, m.Permission)
	meta := joinSides(route, context, width, p)

	phase := compactPhaseRail(m, width, frame, p)
	return []string{top, meta, phase}
}

func compactPhaseRail(m *Model, width, frame int, p palette) string {
	stages := []string{"ORIENT", "PLAN", "ACT", "VERIFY", "REFLECT", "REPORT"}
	active := activeStage(m.Phase)
	parts := make([]string, 0, len(stages))
	for i, stage := range stages {
		style, glyph := p.ghost, "·"
		if i < active {
			style, glyph = p.success, "✓"
		}
		if i == active {
			style, glyph = p.brand+bold, "◆"
			if m.Busy {
				glyph = spinnerGlyph(m, frame)
			}
		}
		parts = append(parts, fmt.Sprintf("%s%s %s%s", style, glyph, stage, reset))
	}
	left := strings.Join(parts, p.border+"  "+reset)
	right := p.secondary + localNow().Format("15:04") + reset
	return joinSides(left, right, width, p)
}

func renderPhaseRail(m *Model, width, frame int, p palette) string {
	phaseColor := p.success
	glyph := "◆"
	if m.Busy {
		phaseColor = p.warning
		glyph = spinnerGlyph(m, frame)
	}
	if strings.Contains(strings.ToUpper(m.Phase), "FAIL") {
		phaseColor = p.failure
		glyph = "×"
	}
	stages := []string{"ORIENT", "PLAN", "ACT", "VERIFY", "REFLECT", "REPORT"}
	active := activeStage(m.Phase)
	var parts []string
	for i, stage := range stages {
		node := "○"
		style := p.secondary
		connector := p.ghost + "──" + reset
		if i < active {
			node = "●"
			style = p.success
		} else if i == active {
			node = glyph
			style = phaseColor + bold
		}
		parts = append(parts, fmt.Sprintf("%s%s %s%s", style, node, stage, reset))
		if i != len(stages)-1 {
			parts = append(parts, connector)
		}
	}
	left := fmt.Sprintf("%s┃%s %sPHASE%s %s%s%s  ", p.border, reset, p.secondary, reset, phaseColor+bold, m.Phase, reset)
	return truncateANSI(left+strings.Join(parts, ""), width, p)
}

func renderSignalRail(m *Model, width, frame int, p palette) string {
	state := "Ready for a task"
	style := p.success
	if m.Busy {
		state = strings.Title(strings.ToLower(m.Phase)) + " · " + taskLabel(m)
		style = p.warning
	} else if m.LastFailure != nil {
		state = "Provider recovery available · /recovery"
		style = p.failure
	} else if strings.EqualFold(m.Phase, "DONE") || strings.EqualFold(m.Phase, "COMPLETED") {
		state = "Last task completed · ready for the next instruction"
	}
	return truncateANSI(fmt.Sprintf("%sSTATE%s  %s%s%s", p.secondary, reset, style+bold, state, reset), width, p)
}

func workspaceLabel(kind string) string {
	switch strings.ToUpper(kind) {
	case "GIT":
		return "GIT"
	case "RAW":
		return "FOLDER"
	case "EMPTY":
		return "EMPTY"
	default:
		return strings.ToUpper(kind)
	}
}

func taskLabel(m *Model) string {
	if m.TaskID == "" {
		return "STANDBY"
	}
	if m.Details {
		return truncate(m.TaskID, 18)
	}
	return "active task"
}

func sessionLabel(m *Model) string {
	if m.SessionID == "" {
		return "session:boot"
	}
	if m.Details {
		return "session:" + truncate(m.SessionID, 18)
	}
	return "session ready"
}

func inputModeLabel(m *Model) string {
	switch {
	case m.Overlay != nil:
		return "Enter select · Esc back"
	case m.CommandOpen:
		return "Search commands"
	case m.Busy:
		if len(m.Queue) > 0 {
			return fmt.Sprintf("Working · %d waiting · Enter steer · Tab queue", len(m.Queue))
		}
		return "Working · Enter steer · Tab queue"
	default:
		return "Enter send · Esc edit previous"
	}
}

func sectionRule(title, right string, width int, p palette) string {
	left := fmt.Sprintf("%s── %s%s%s %s", p.border, p.brand+bold, title, reset, p.border)
	rightText := fmt.Sprintf("%s %s%s%s ──%s", p.border, p.secondary, right, reset, reset)
	return joinSides(left, rightText, width, p)
}

func activeStage(phase string) int {
	phase = strings.ToUpper(phase)
	switch {
	case strings.Contains(phase, "ORIENT"), strings.Contains(phase, "CONTEXT"), strings.Contains(phase, "UNDERSTAND"), strings.Contains(phase, "SENT"), phase == "READY":
		return 0
	case strings.Contains(phase, "DECOMPOSE"), strings.Contains(phase, "DECIDE"), strings.Contains(phase, "PLAN"), strings.Contains(phase, "THINK"), strings.Contains(phase, "REASON"):
		return 1
	case strings.Contains(phase, "ACT"), strings.Contains(phase, "OBSERVE"), strings.Contains(phase, "TOOL"), strings.Contains(phase, "INDEX"), strings.Contains(phase, "STREAM"):
		return 2
	case strings.Contains(phase, "VERIFY"), strings.Contains(phase, "TEST"), strings.Contains(phase, "REVIEW"):
		return 3
	case strings.Contains(phase, "REFLECT"), strings.Contains(phase, "RECOVER"):
		return 4
	case strings.Contains(phase, "REPORT"), phase == "DONE", phase == "COMPLETED":
		return 5
	default:
		return 0
	}
}

func spinnerGlyph(m *Model, frame int) string {
	if m.Motion == "off" {
		return "◆"
	}
	frames := fullSpinner
	if m.Motion == "reduced" {
		frames = reducedSpinner
	}
	return frames[frame%len(frames)]
}

func idleLaunchpad(m *Model, width, height int, p palette) []string {
	// A compact, useful idle surface. It fills the thread without repeating raw
	// telemetry or turning the terminal into a dashboard.
	emblem := []string{
		"  █▄  █  █▀▀  █  █  █  █  █▀▀ ",
		"  █ ▀▄█  █▀▀   ▀▄▀   █  █  ▀▀█ ",
		"  █   █  █▄▄    █    ▀▄▄▀  ▄▄█ ",
	}
	lines := []string{""}
	for _, row := range emblem {
		lines = append(lines, centerANSI(p.brand+bold+row+reset, width))
	}
	lines = append(lines, "", centerANSI(p.primary+bold+"READY FOR INSTRUCTION"+reset, width), "")
	launcher := []string{
		p.brand + "›" + reset + "  " + p.primary + "BUILD" + reset + p.ghost + "     describe what should change" + reset,
		p.brand + "›" + reset + "  " + p.primary + "INSPECT" + reset + p.ghost + "   ask NEXUS to map or review this workspace" + reset,
		p.brand + "›" + reset + "  " + p.primary + "DEBUG" + reset + p.ghost + "     paste an error or failing command" + reset,
	}
	for _, row := range launcher {
		lines = append(lines, centerANSI(row, width))
	}
	lines = append(lines, "", centerANSI(p.secondary+"/help commands   @file context   !shell approved"+reset, width))
	if len(lines) < height {
		top := max(0, (height-len(lines))/3)
		pad := make([]string, top)
		lines = append(pad, lines...)
	}
	return lines
}

func conversationLines(m *Model, width int, p palette) []string {
	width = max(20, width)
	var lines []string
	for _, message := range m.Messages {
		label, icon, roleColor := "System", "◇", p.secondary
		switch message.Role {
		case "YOU":
			label, icon, roleColor = "Request", "›", p.brand
		case "NEXUS":
			label, icon, roleColor = "NEXUS", "◆", p.brand
		case "ERROR":
			label, icon, roleColor = "Issue", "×", p.failure
		case "SYSTEM":
			label, icon, roleColor = "System", "◇", p.secondary
		}

		left := fmt.Sprintf("%s%s %s%s", roleColor, icon, label, reset)
		if message.Status != "" {
			left += p.ghost + " · " + strings.ToLower(message.Status) + reset
		}
		if message.Agent != "" && message.Role == "NEXUS" {
			left += p.secondary + " · " + message.Agent + reset
		}
		right := message.Time.Format("15:04")
		if !message.Completed.IsZero() {
			right += " · " + message.Completed.Sub(message.Time).Round(time.Millisecond).String()
		}
		lines = append(lines, cardHeader(left, p.ghost+right+reset, width, p))

		if message.Provider != "" && message.Role == "NEXUS" && m.Details {
			lines = append(lines, cardBody(p.ghost+"route  "+truncate(message.Provider, width-10)+reset, width, p))
		}
		body := strings.TrimSpace(message.Text)
		if body == "" && message.Role == "NEXUS" {
			body = "Working…"
		}
		wrappedBody := WrapText(body, max(8, width-5))
		for index, wrapped := range wrappedBody {
			cursor := ""
			if message.Status == "STREAMING" && index == len(wrappedBody)-1 {
				cursor = p.brand + " ▍" + reset
			}
			lines = append(lines, cardBody(p.primary+wrapped+reset+cursor, width, p))
		}

		if message.Role == "ERROR" || message.Status == "FAILED" {
			actions := failureActions(message.Category)
			if len(actions) > 0 {
				lines = append(lines, cardBody("", width, p))
				lines = append(lines, cardBody(p.secondary+"Next"+reset, width, p))
				for _, action := range actions {
					lines = append(lines, cardBody(p.brand+action.command+reset+p.secondary+"  "+action.description+reset, width, p))
				}
				lines = append(lines, cardBody(p.ghost+"/help  all commands and examples"+reset, width, p))
			}
		}
		lines = append(lines, cardBottom(width, p), "")
	}
	if len(lines) == 0 {
		return []string{p.secondary + "Type a task. Use /help for commands." + reset}
	}
	return lines
}

type recoveryAction struct {
	command     string
	description string
}

func failureActions(category string) []recoveryAction {
	switch strings.ToLower(strings.TrimSpace(category)) {
	case "credential_missing", "authentication":
		return []recoveryAction{
			{command: "/credentials", description: "edit the API key, endpoint, or model"},
			{command: "/provider", description: "switch to another connected provider"},
			{command: "/retry", description: "retry after fixing the provider"},
		}
	case "quota", "rate_limit", "provider":
		return []recoveryAction{
			{command: "/provider", description: "switch provider or model"},
			{command: "/credentials", description: "review provider settings"},
			{command: "/retry", description: "retry the last request"},
		}
	case "workspace":
		return []recoveryAction{{command: "/workspace", description: "review the active workspace"}, {command: "/retry", description: "retry after correcting the path"}}
	case "session":
		return []recoveryAction{{command: "/sessions", description: "resume another session"}, {command: "/repair", description: "repair safe local state"}}
	case "external-agent":
		return []recoveryAction{{command: "/hub", description: "sign in, update, or switch agent"}}
	case "tool":
		return []recoveryAction{{command: "/activity", description: "inspect the failed tool step"}, {command: "/retry", description: "retry the last request"}}
	default:
		return []recoveryAction{{command: "/retry", description: "retry the last request"}, {command: "/health", description: "check the local runtime"}}
	}
}

func cardHeader(left, right string, width int, p palette) string {
	prefix := p.border + "╭─" + reset + " " + left
	suffix := " " + right + p.border + " ─╮" + reset
	fill := width - visibleLen(prefix) - visibleLen(suffix)
	if fill < 1 {
		return truncateANSI(prefix+" "+right, width, p)
	}
	return prefix + p.border + strings.Repeat("─", fill) + reset + suffix
}

func cardBody(content string, width int, p palette) string {
	inner := max(1, width-4)
	content = truncateANSI(content, inner, p)
	padding := max(0, inner-visibleLen(content))
	return p.border + "│" + reset + " " + content + strings.Repeat(" ", padding) + " " + p.border + "│" + reset
}

func cardBottom(width int, p palette) string {
	return p.border + "╰" + strings.Repeat("─", max(1, width-2)) + "╯" + reset
}

func statusColor(status string, p palette) string {
	status = strings.ToUpper(status)
	switch {
	case strings.Contains(status, "FAIL"), strings.Contains(status, "ERROR"), strings.Contains(status, "DENIED"):
		return p.failure + bold
	case strings.Contains(status, "RUN"), strings.Contains(status, "THINK"), strings.Contains(status, "STREAM"), strings.Contains(status, "QUEUE"), strings.Contains(status, "LOCK"):
		return p.warning + bold
	case strings.Contains(status, "DONE"), strings.Contains(status, "READY"), strings.Contains(status, "ONLINE"), strings.Contains(status, "PASS"), strings.Contains(status, "COMPLETE"), strings.Contains(status, "LOADED"):
		return p.success + bold
	default:
		return p.secondary
	}
}

func semanticStage(activity Activity) (string, string) {
	kind := strings.ToUpper(strings.TrimSpace(activity.Kind))
	label := strings.ToLower(strings.TrimSpace(activity.Label))
	switch kind {
	case "CONTEXT":
		return "▤", "READ"
	case "MODEL":
		return "⌁", "THINK"
	case "INTELLIGENCE", "CONTRACT", "PLAN", "STEP":
		return "◇", "PLAN"
	case "BRAIN", "LOOP", "FOCUS", "CRITIC", "PROGRESS":
		return "◈", "BRAIN"
	case "OBSERVE":
		return "◉", "OBSERVE"
	case "REFLECT":
		return "↺", "REFLECT"
	case "VERIFY":
		return "✓", "VERIFY"
	case "RECOVERY":
		return "↻", "RECOVER"
	case "REPORT":
		return "◆", "REPORT"
	case "LINK", "PROVIDER":
		return "⌁", "CONNECT"
	case "AGENT":
		return "◇", "AGENT"
	case "TASK", "MESSAGE":
		return "◆", "TASK"
	case "TOOL":
		switch {
		case strings.Contains(label, "read"), strings.Contains(label, "search"), strings.Contains(label, "list"), strings.Contains(label, "map"), strings.Contains(label, "index"):
			return "▤", "READ"
		case strings.Contains(label, "edit"), strings.Contains(label, "write"), strings.Contains(label, "patch"), strings.Contains(label, "atomic"):
			return "✎", "EDIT"
		case strings.Contains(label, "test"), strings.Contains(label, "verify"), strings.Contains(label, "lint"), strings.Contains(label, "check"):
			return "✓", "VERIFY"
		case strings.Contains(label, "shell"), strings.Contains(label, "git"), strings.Contains(label, "build"), strings.Contains(label, "run"):
			return "▶", "RUN"
		default:
			return "⚙", "TOOL"
		}
	default:
		return "◆", kind
	}
}

func stagePulse(frame int) string {
	frames := []string{"▰▱▱", "▱▰▱", "▱▱▰", "▱▰▱"}
	return frames[frame%len(frames)]
}

func renderLiveRail(m *Model, width, frame int, p palette) []string {
	if len(m.Activities) == 0 || (!m.Busy && !m.Details) {
		return nil
	}
	count := 3
	if m.Details {
		count = 5
	}
	if m.Layout == "compact" {
		count = 2
	}
	start := max(0, len(m.Activities)-count)
	lines := []string{sectionRule("ACTIVITY · LIVE STAGES", fmt.Sprintf("%d events", len(m.Activities)), width, p)}
	for _, activity := range m.Activities[start:] {
		icon, stage := semanticStage(activity)
		status := strings.ToUpper(activity.Status)
		indicator := status
		style := p.secondary
		if status == "RUNNING" || status == "STARTED" || status == "QUEUED" || status == "REPLAN" {
			indicator = stagePulse(frame)
			style = p.brand + bold
		} else if status == "DONE" || status == "READY" || status == "LOADED" || status == "ONLINE" || status == "LOCKED" || status == "ROUTED" {
			indicator = "READY"
			style = p.success + bold
		} else if status == "FAILED" || status == "ERROR" {
			indicator = "FAILED"
			style = p.failure + bold
		} else if status == "REVISED" || status == "CANCELLED" {
			style = p.warning + bold
		}
		line := fmt.Sprintf("%s┃%s %s%s%s %s%-8s%s %s%-14s%s %s%-7s%s %s%s%s",
			p.border, reset,
			style, icon, reset,
			p.primary+bold, truncate(stage, 8), reset,
			p.secondary, truncate(activity.Label, 14), reset,
			style, truncate(indicator, 7), reset,
			p.primary, truncate(activity.Detail, max(12, width-51)), reset)
		lines = append(lines, truncateANSI(line, width, p))
		if m.Details && activity.TaskID != "" {
			lines = append(lines, truncateANSI(p.border+"┃"+reset+"   "+p.ghost+"task "+activity.TaskID+" · "+activity.Time.Format("15:04:05")+reset, width, p))
		}
	}
	return lines
}

func renderComposer(m *Model, width int, p palette) ([]string, int) {
	width = max(4, width)
	const cursorMarker = '\ue000'
	before := string(m.Composer[:m.Cursor])
	after := string(m.Composer[m.Cursor:])
	plainLines := WrapText(before+string(cursorMarker)+after, width)
	cursorLine := 0
	for index, line := range plainLines {
		if strings.ContainsRune(line, cursorMarker) {
			cursorLine = index
			plainLines[index] = strings.ReplaceAll(line, string(cursorMarker), p.brand+"▏"+reset)
		}
	}
	return plainLines, cursorLine
}

func renderDeckArea(m *Model, width, frame int, p palette) []string {
	if m.Overlay != nil {
		return renderOverlay(m.Overlay, width, frame, p, m)
	}
	return renderCommandDeck(m, width, p)
}

func renderCommandDeck(m *Model, width int, p palette) []string {
	if !m.CommandOpen {
		return nil
	}
	commands := m.FilteredCommands()
	if len(commands) == 0 {
		return []string{sectionRule("COMMAND DECK", "0 matches", width, p), p.failure + "┃ No matching command" + reset}
	}
	limit := min(9, len(commands))
	start := max(0, m.CommandIndex-limit+1)
	lines := []string{sectionRule("COMMAND DECK", fmt.Sprintf("%d loaded · %d matches", len(m.Commands), len(commands)), width, p)}
	for index := start; index < start+limit; index++ {
		command := commands[index]
		marker, style := "  ", p.secondary
		if index == m.CommandIndex {
			marker, style = p.brand+"▸ "+reset, p.primary+bold
		}
		display := command.Name
		if command.ArgumentHint != "" {
			display += " " + command.ArgumentHint
		}
		line := fmt.Sprintf("%s┃%s%s%s%-10s %-21s %s%s", p.border, reset, style, marker,
			strings.ToUpper(truncate(command.Category, 9)), padRight(display, 21), command.Description, reset)
		lines = append(lines, truncateANSI(line, width, p))
	}
	lines = append(lines, truncateANSI(p.border+"┃"+reset+" "+p.secondary+"↑↓ select · →/Enter execute · ←/Esc close · type to filter"+reset, width, p))
	return lines
}

func renderOverlay(overlay *Overlay, width, frame int, p palette, m *Model) []string {
	lines := []string{sectionRule(overlay.Title, overlay.Action, width, p)}
	loading := ""
	if overlay.Loading {
		loading = p.warning + spinnerGlyph(m, frame) + " loading" + reset
	}
	if loading != "" {
		lines = append(lines, truncateANSI(p.border+"┃"+reset+" "+loading, width, p))
	}
	if strings.HasPrefix(overlay.Action, "onboarding_") && strings.TrimSpace(overlay.Question) != "" {
		lines = append(lines, truncateANSI(p.border+"┃"+reset+" "+p.brand+bold+"FIRST RUN"+reset+"  "+p.secondary+overlay.Question+reset, width, p))
	}
	if overlay.Kind == "aside" {
		lines = append(lines, truncateANSI(p.border+"│"+reset+" "+p.secondary+"Q  "+p.primary+overlay.Question+reset, width, p))
		if !overlay.Loading {
			for _, answer := range WrapText(strings.TrimSpace(overlay.Answer), max(8, width-4)) {
				lines = append(lines, truncateANSI(p.border+"│"+reset+" "+p.primary+answer+reset, width, p))
			}
		}
		lines = append(lines, truncateANSI(p.border+"│"+reset+" "+p.ghost+"ephemeral · not saved · Esc/Enter close · / command"+reset, width, p))
		return lines
	}
	if overlay.Kind == "secret" {
		masked := strings.Repeat("•", len(overlay.Secret))
		if masked == "" {
			masked = p.secondary + "paste key here" + reset
		}
		lines = append(lines, truncateANSI(p.border+"│"+reset+" "+p.brand+bold+"SECURE CREDENTIAL CHANNEL"+reset+"  "+p.ghost+"LOCAL STORE · MODE 0600"+reset, width, p))
		lines = append(lines, truncateANSI(p.border+"│"+reset+" "+p.secondary+"Provider  "+p.primary+strings.ToUpper(overlay.Provider)+reset, width, p))
		lines = append(lines, truncateANSI(p.border+"│"+reset+" "+p.primary+masked+" ▏"+reset, width, p))
		lines = append(lines, truncateANSI(p.border+"│"+reset+" "+p.secondary+overlay.Hint+reset, width, p))
		lines = append(lines, truncateANSI(p.border+"│"+reset+" "+p.ghost+"Failed verification is not saved and cannot become the active route."+reset, width, p))
		return lines
	}
	if overlay.Kind == "text" {
		value := overlay.QueryText()
		if value == "" {
			value = p.secondary + "enter value" + reset
		}
		lines = append(lines, truncateANSI(p.border+"│"+reset+" "+p.primary+value+" ▏"+reset, width, p))
		lines = append(lines, truncateANSI(p.border+"│"+reset+" "+p.secondary+overlay.Hint+reset, width, p))
		return lines
	}
	if overlay.Filterable {
		query := overlay.QueryText()
		if query == "" {
			query = "type to filter"
		}
		lines = append(lines, truncateANSI(p.border+"┃"+reset+" "+p.secondary+"FILTER  "+p.primary+query+reset, width, p))
	}
	items := overlay.FilteredItems()
	if len(items) == 0 {
		return append(lines, p.failure+"┃ No matching items"+reset, p.secondary+"┃ "+overlay.Hint+reset)
	}
	limit := min(9, len(items))
	start := max(0, overlay.Index-limit+1)
	for index := start; index < start+limit; index++ {
		item := items[index]
		marker, style := "  ", p.secondary
		if index == overlay.Index {
			marker, style = p.brand+"▸ "+reset, p.primary+bold
		}
		detail := item.Description
		if item.Meta != "" {
			detail += "  [" + item.Meta + "]"
		}
		line := fmt.Sprintf("%s┃%s%s%s%-25s %s%s", p.border, reset, style, marker, truncate(item.Label, 24), detail, reset)
		lines = append(lines, truncateANSI(line, width, p))
	}
	lines = append(lines, truncateANSI(p.border+"┃"+reset+" "+p.secondary+overlay.Hint+reset, width, p))
	return lines
}

func frameLine(content string, width int, p palette) string {
	inner := max(1, width-4)
	content = truncateANSI(content, inner, p)
	padding := max(0, inner-visibleLen(content))
	return p.border + "│" + reset + " " + content + strings.Repeat(" ", padding) + " " + p.border + "│" + reset
}

func writeLine(builder *strings.Builder, text string, width int, p palette) {
	builder.WriteString("\x1b[2K")
	builder.WriteString(truncateANSI(text, width, p))
	builder.WriteString("\r\n")
}

func joinSides(left, right string, width int, p palette) string {
	spaces := width - visibleLen(left) - visibleLen(right)
	if spaces < 1 {
		return truncateANSI(left+" "+right, width, p)
	}
	return left + strings.Repeat(" ", spaces) + right
}

func truncate(text string, width int) string {
	if width <= 0 {
		return ""
	}
	runes := []rune(text)
	if len(runes) <= width {
		return text
	}
	if width == 1 {
		return "…"
	}
	return string(runes[:width-1]) + "…"
}

func padRight(text string, width int) string {
	length := utf8.RuneCountInString(text)
	if length >= width {
		return truncate(text, width)
	}
	return text + strings.Repeat(" ", width-length)
}

func visibleLen(text string) int { return utf8.RuneCountInString(stripANSI(text)) }

func truncateANSI(text string, width int, p palette) string {
	if visibleLen(text) <= width {
		return text
	}
	return p.primary + truncate(stripANSI(text), width) + reset
}

func stripANSI(text string) string {
	var out strings.Builder
	inEscape := false
	for _, rn := range text {
		if rn == '\x1b' {
			inEscape = true
			continue
		}
		if inEscape {
			if (rn >= 'A' && rn <= 'Z') || (rn >= 'a' && rn <= 'z') {
				inEscape = false
			}
			continue
		}
		out.WriteRune(rn)
	}
	return out.String()
}

func clamp(value, low, high int) int {
	if high < low {
		return low
	}
	if value < low {
		return low
	}
	if value > high {
		return high
	}
	return value
}

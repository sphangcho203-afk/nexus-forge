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
	if shouldUseMissionSurface(width, height, m) {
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
		line := p.brand + "▸ " + reset + p.input + prefix + content + reset
		writeLine(&out, line, width, p)
	}
	footer := fmt.Sprintf("%sCOMMAND DECK%s  %s/btw%s aside  %sEnter%s steer  %sTab%s queue  %sCtrl+C%s stop",
		p.ghost+bold, reset,
		p.brand, reset,
		p.brand, reset,
		p.brand, reset,
		p.secondary, reset,
	)
	writeLine(&out, footer, width, p)
	return out.String()
}

func shouldUseMissionSurface(width, height int, m *Model) bool {
	if m.Details {
		return false
	}
	// Phone terminals often report 82–100 columns despite being physically narrow.
	// Use the mission surface whenever the viewport is portrait-shaped or compact,
	// so Termux never falls back to the sparse desktop transcript by accident.
	return width <= 104 || height >= width-8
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
	sizeClass := classifyTerminal(width, height)
	state, glyph, stateStyle := missionStateVisual(m, p)
	project := filepath.Base(m.Workspace)
	if m.GitBranch != "" {
		project += "/" + m.GitBranch
	}
	mission := "IDLE"
	if m.MissionID != "" {
		mission = truncate(m.MissionID, max(8, width/3))
	}
	providerHealth := strings.ToUpper(strings.ReplaceAll(defaultText(m.ProviderHealth, "unknown"), "_", " "))
	progress := progressMeter(m.MissionProgress, clamp(width/5, 10, 18), p)
	header := []string{
		joinSides(
			p.brand+bold+"◆ NEXUS FORGE // MISSION "+compactRelease(m.Version)+reset,
			stateStyle+bold+glyph+" "+state+reset+p.ghost+"  "+localNow().Format("15:04:05")+reset,
			width,
			p,
		),
		joinSides(
			p.secondary+"MISSION "+reset+p.primary+mission+reset+p.ghost+"  "+project+reset,
			p.secondary+"ACCESS "+reset+p.warning+strings.ToUpper(m.Permission)+reset,
			width,
			p,
		),
		joinSides(
			p.secondary+"ENGINE "+reset+p.info+truncate(m.ActiveRoute(), max(10, width/2-8))+reset,
			p.secondary+"LINK "+reset+providerHealthStyle(providerHealth, p)+providerHealth+reset,
			width,
			p,
		),
		joinSides(
			p.secondary+"PROGRESS "+reset+progress+p.ghost+fmt.Sprintf(" %d%%", m.MissionProgress)+reset,
			p.secondary+"STRATEGY "+reset+p.brand+strings.ToUpper(defaultText(m.MissionStrategy, "standard"))+reset,
			width,
			p,
		),
		truncateANSI(
			p.secondary+fmt.Sprintf("WORK %d  ·  EVIDENCE %d  ·  BLOCKERS %d  ·  TEAM %d  ·  BUDGET %d%%", m.MissionWorkCount, m.MissionEvidence, m.MissionBlockers, m.MissionTeamCount, m.MissionBudgetPct)+reset,
			width,
			p,
		),
		mobilePhaseRail(m, width, frame, p),
		"",
	}
	if sizeClass == sizeCompact {
		header = []string{
			header[0],
			header[2],
			header[3],
			mobilePhaseRail(m, width, frame, p),
			"",
		}
	}

	notices := renderNotice(m, width, p)
	panel := mobilePanelLines(m, width, height, frame, p)
	conversation := mobileConversationLines(m, width, p)

	composer, _ := renderComposer(m, max(4, width-4), p)
	input := ""
	if len(composer) > 0 {
		input = composer[len(composer)-1]
	}
	mode := "SEND"
	controls := p.primary + "Enter send" + reset + p.ghost + "  ·  / commands  ·  @ context" + reset
	if m.Busy {
		mode = "STEER"
		controls = p.primary + "Enter steer" + reset + p.ghost + "  ·  Tab queue  ·  /btw aside  ·  Ctrl+C stop" + reset
	}
	footer := []string{
		"",
		joinSides(p.brand+bold+"COMMAND DECK // "+mode+reset, p.ghost+inputModeLabel(m)+reset, width, p),
		truncateANSI(p.brand+bold+"▸ "+reset+p.input+input+reset, width, p),
		truncateANSI(controls, width, p),
		p.ghost + "NEXUS may be wrong · review important changes · uncertainty is reported" + reset,
	}
	if sizeClass == sizeCompact {
		footer = []string{
			joinSides(p.brand+bold+"COMMAND DECK // "+mode+reset, p.ghost+inputModeLabel(m)+reset, width, p),
			truncateANSI(p.brand+bold+"▸ "+reset+p.input+input+reset, width, p),
			truncateANSI(controls, width, p),
		}
	}

	available := height - len(header) - len(notices) - len(footer)
	if available < 1 {
		available = 1
	}
	var body []string
	switch {
	case len(panel) > 0:
		body = append(body, p.ghost+"CONTROL SURFACE // READY · "+project+reset, "")
		body = append(body, trimMobilePanel(panel, max(1, available-len(body)))...)
	case len(conversation) > 0:
		body = append(body, p.brand+bold+"SEMANTIC TIMELINE // MISSION EVENTS"+reset, "")
		body = append(body, conversation...)
		if m.LastFailure != nil {
			recovery := mobileRecoveryLines(m, width, p)
			room := available - len(body)
			if room > 2 {
				body = append(body, "")
				room--
				if len(recovery) > room {
					recovery = recovery[:room]
				}
				body = append(body, recovery...)
			}
		} else if !m.Busy && (strings.EqualFold(m.MissionStatus, "completed") || strings.EqualFold(m.Phase, "done")) {
			completion := mobileCompletionLines(m, width, p)
			room := available - len(body)
			if room > 2 {
				body = append(body, "")
				room--
				if len(completion) > room {
					completion = completion[:room]
				}
				body = append(body, completion...)
			}
		}
		if m.Busy {
			execution := mobileExecutionLines(m, width, frame, p)
			room := available - len(body)
			if room > 1 {
				body = append(body, "")
				room--
				if len(execution) > room {
					execution = execution[:room]
				}
				body = append(body, execution...)
			}
		}
	case m.MissionID != "" || m.Busy:
		body = mobileTaskFieldLines(m, width, available, p)
	default:
		body = mobileIdleLines(m, width, available, p)
	}

	if len(body) > available {
		start := max(0, len(body)-available-m.Scroll)
		end := min(len(body), start+available)
		body = append([]string(nil), body[start:end]...)
	}
	if len(body) < available {
		gap := available - len(body)
		topPad := gap / 4
		if !m.Busy && m.Overlay == nil {
			// Mission Home is a designed stage, not a status dump pinned to the
			// ceiling. Distribute spare rows around the content while preserving
			// the Command Deck at the bottom.
			topPad = min(gap, max(2, gap/3))
		}
		centered := make([]string, 0, available)
		centered = append(centered, make([]string, topPad)...)
		centered = append(centered, body...)
		centered = append(centered, make([]string, available-len(centered))...)
		body = centered
	}

	lines := append([]string(nil), header...)
	lines = append(lines, notices...)
	lines = append(lines, body...)
	lines = append(lines, footer...)
	if len(lines) > height {
		lines = lines[:height]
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

func missionStateVisual(m *Model, p palette) (string, string, string) {
	status := strings.ToUpper(strings.ReplaceAll(defaultText(m.MissionStatus, "ready"), "_", " "))
	if m.Busy {
		return experienceLabel(m.Phase), "◆", p.warning
	}
	if m.LastFailure != nil || strings.Contains(status, "FAILED") {
		return "RECOVERY READY", "×", p.failure
	}
	if status == "COMPLETED" || strings.EqualFold(m.Phase, "DONE") {
		return "VERIFIED COMPLETE", "✓", p.success
	}
	if status == "WAITING" || status == "PAUSED" {
		return "OPERATOR DECISION", "◇", p.warning
	}
	return "READY", "●", p.success
}

func providerHealthStyle(health string, p palette) string {
	upper := strings.ToUpper(health)
	switch {
	case strings.Contains(upper, "ACTIVE"), strings.Contains(upper, "READY"), strings.Contains(upper, "ONLINE"):
		return p.success
	case strings.Contains(upper, "QUOTA"), strings.Contains(upper, "AUTH"), strings.Contains(upper, "DEGRADED"):
		return p.warning
	case strings.Contains(upper, "OFFLINE"), strings.Contains(upper, "FAILED"), strings.Contains(upper, "QUARANTINED"):
		return p.failure
	default:
		return p.secondary
	}
}

func experienceLabel(phase string) string {
	upper := strings.ToUpper(strings.TrimSpace(phase))
	switch {
	case strings.Contains(upper, "APPROVAL"), strings.Contains(upper, "WAITING"):
		return "AWAITING AUTHORIZATION"
	case strings.Contains(upper, "ORIENT"), strings.Contains(upper, "CONTEXT"), strings.Contains(upper, "SENT"):
		return "UNDERSTANDING MISSION"
	case strings.Contains(upper, "PLAN"), strings.Contains(upper, "THINK"), strings.Contains(upper, "DECOMPOSE"), strings.Contains(upper, "DECIDE"):
		return "DESIGNING EXECUTION"
	case strings.Contains(upper, "ACT"), strings.Contains(upper, "TOOL"), strings.Contains(upper, "STEP"):
		return "EXECUTING CONTROLLED WORK"
	case strings.Contains(upper, "VERIFY"), strings.Contains(upper, "TEST"), strings.Contains(upper, "REVIEW"):
		return "PROVING THE RESULT"
	case strings.Contains(upper, "REFLECT"), strings.Contains(upper, "RECOVER"):
		return "RECOVERING INTELLIGENTLY"
	case strings.Contains(upper, "REPORT"), strings.Contains(upper, "DONE"):
		return "PREPARING EVIDENCE REPORT"
	default:
		return "MISSION ACTIVE"
	}
}

func progressMeter(percent, width int, p palette) string {
	width = max(4, width)
	percent = clamp(percent, 0, 100)
	filled := (percent * width) / 100
	if percent > 0 && filled == 0 {
		filled = 1
	}
	return p.brand + strings.Repeat("━", filled) + reset + p.border + strings.Repeat("─", width-filled) + reset
}

func latestActivity(m *Model) (Activity, bool) {
	for index := len(m.Activities) - 1; index >= 0; index-- {
		activity := m.Activities[index]
		if activity.TaskID == "" || m.TaskID == "" || activity.TaskID == m.TaskID {
			return activity, true
		}
	}
	return Activity{}, false
}

func liveNarrative(m *Model) string {
	if activity, ok := latestActivity(m); ok {
		label := strings.TrimSpace(activity.Label)
		detail := strings.TrimSpace(activity.Detail)
		if label != "" && detail != "" {
			return label + " — " + detail
		}
		if detail != "" {
			return detail
		}
		if label != "" {
			return label
		}
	}
	upper := strings.ToUpper(m.Phase)
	switch {
	case strings.Contains(upper, "ORIENT"), strings.Contains(upper, "SENT"):
		return "Reading the request and establishing a safe execution route."
	case strings.Contains(upper, "PLAN"), strings.Contains(upper, "THINK"):
		return "Building the work graph, proof obligations, and recovery path."
	case strings.Contains(upper, "ACT"), strings.Contains(upper, "TOOL"):
		return "Executing the approved work while recording observable changes."
	case strings.Contains(upper, "VERIFY"), strings.Contains(upper, "TEST"):
		return "Checking the result against the mission contract and fresh evidence."
	case strings.Contains(upper, "REFLECT"), strings.Contains(upper, "RECOVER"):
		return "Reviewing the failure and selecting a materially different recovery."
	case strings.Contains(upper, "REPORT"):
		return "Compiling what changed, what passed, and what remains uncertain."
	default:
		return "Mission state is active and preserved."
	}
}

func busyAge(m *Model) time.Duration {
	if !m.Busy || m.BusySince.IsZero() {
		return 0
	}
	return localNow().Sub(m.BusySince)
}

func defaultText(value, fallback string) string {
	if strings.TrimSpace(value) == "" {
		return fallback
	}
	return value
}

func mobilePhaseRail(m *Model, width, frame int, p palette) string {
	stages := []string{"ORIENT", "PLAN", "ACT", "VERIFY", "REFLECT", "REPORT"}
	active := activeStage(m.Phase)
	parts := make([]string, 0, len(stages))
	for index, stage := range stages {
		glyph, style := "○", p.ghost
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
	return truncateANSI(strings.Join(parts, "  "), width, p)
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

func operatorMood(m *Model) string {
	label, _, _ := nexiState(m)
	return strings.ToLower(strings.ReplaceAll(label, " ", "_"))
}

func operatorMascotLines(m *Model, width int, frame int, p palette) []string {
	return nexiTerminalLines(m, width, 32, frame, p)
}

func pixelForgeWordmark(width int, p palette) []string {
	rows := rawPixelWordmark()
	result := make([]string, 0, len(rows)+2)
	for _, row := range rows {
		result = append(result, centerANSI(p.brand+bold+row+reset, width))
	}
	result = append(result, centerANSI(p.info+bold+"F  O  R  G  E"+reset, width))
	return result
}

func mobileIdleLines(m *Model, width, height int, p palette) []string {
	project := filepath.Base(m.Workspace)
	if m.GitBranch != "" {
		project += "/" + m.GitBranch
	}
	frame := int(localNow().UnixNano() / int64(350*time.Millisecond))
	lines := []string{
		p.brand + bold + "MISSION HOME" + reset + p.ghost + "  ·  operator ready" + reset,
		centerANSI(p.primary+bold+"WELCOME BACK, OPERATOR"+reset, width),
		centerANSI(p.success+"READY FOR INSTRUCTION"+reset, width),
		p.primary + bold + "Terminal intelligence that gets things done." + reset,
		p.secondary + "Describe the outcome. NEXUS will contract, plan, act, verify, and report." + reset,
		"",
	}
	lines = append(lines, nexiTerminalLines(m, width, height, frame, p)...)
	lines = append(lines,
		"",
		p.info+bold+"START A MISSION"+reset,
		p.brand+"01 "+reset+p.primary+"BUILD"+reset+p.ghost+"    implement or refactor with proof"+reset,
		p.brand+"02 "+reset+p.primary+"INSPECT"+reset+p.ghost+"  map architecture, risks, and gaps"+reset,
		p.brand+"03 "+reset+p.primary+"DEBUG"+reset+p.ghost+"    diagnose a failure and verify the repair"+reset,
		"",
		joinSides(p.info+"WORKSPACE "+reset+p.primary+truncate(project, max(10, width/2))+reset, p.info+"ENGINE "+reset+p.primary+truncate(m.ActiveRoute(), max(10, width/2))+reset, width, p),
		joinSides(p.info+"CONTROL "+reset+p.warning+strings.ToUpper(m.Permission)+reset, p.info+"MEMORY "+reset+p.success+"READY"+reset, width, p),
		"",
		p.secondary+bold+"SYSTEM TRUST // READY STATE"+reset,
		joinSides(p.success+"✓ ROUTE "+reset+p.secondary+strings.ToUpper(defaultText(m.ProviderHealth, "ready"))+reset, p.success+"✓ RECOVERY "+reset+p.secondary+"SUPERVISED"+reset, width, p),
		joinSides(p.success+"✓ CONTROL "+reset+p.secondary+"SCOPED"+reset, p.success+"✓ LEDGER "+reset+p.secondary+fmt.Sprintf("REV %d", m.MissionRevision)+reset, width, p),
		"",
		p.secondary+bold+"CONTEXT // LOADED"+reset,
		joinSides(p.info+"FILES "+reset+p.primary+fmt.Sprintf("%d", m.FileCount)+reset, p.info+"TOOLS "+reset+p.primary+fmt.Sprintf("%d", m.ToolCount)+reset, width, p),
		joinSides(p.info+"AGENTS "+reset+p.primary+fmt.Sprintf("%d", m.AgentCount)+reset, p.info+"COMMANDS "+reset+p.primary+fmt.Sprintf("%d", len(m.Commands))+reset, width, p),
		"",
		p.secondary+bold+"RECENT ACTIVITY // STARTUP"+reset,
	)
	activityShown := 0
	for index := len(m.Activities) - 1; index >= 0 && activityShown < 3; index-- {
		activity := m.Activities[index]
		lines = append(lines, truncateANSI(p.success+"✓ "+reset+p.primary+bold+strings.ToUpper(activity.Kind)+reset+p.secondary+"  "+activity.Label+" · "+activity.Detail+reset, width, p))
		activityShown++
	}
	if activityShown == 0 {
		lines = append(lines, p.success+"✓ "+reset+p.secondary+"Core, route, and session are ready"+reset)
	}
	lines = append(lines,
		"",
		p.brand+bold+"OPERATOR NOTE"+reset,
		p.secondary+"Tell me what finished looks like. I will map the work, ask before risky changes, and report what I can prove."+reset,
		"",
		p.ghost+"/run TASK · /providers · /mission · /help commands · @file context · !shell approved"+reset,
	)
	if len(lines) > height {
		// Compact terminals keep identity and action first. Telemetry is useful,
		// but never at the cost of hiding the operator or the first command.
		compact := []string{
			p.brand + bold + "MISSION HOME" + reset + p.ghost + "  ·  operator ready" + reset,
			centerANSI(p.success+"READY FOR INSTRUCTION"+reset, width),
			p.primary + bold + "Terminal intelligence that gets things done." + reset,
			"",
		}
		compact = append(compact, nexiTerminalLines(m, width, height, frame, p)...)
		compact = append(compact,
			p.info+bold+"START A MISSION"+reset,
			p.brand+"01 "+reset+p.primary+"BUILD"+reset+p.ghost+"    implement or refactor with proof"+reset,
			p.brand+"02 "+reset+p.primary+"INSPECT"+reset+p.ghost+"  map architecture, risks, and gaps"+reset,
			p.brand+"03 "+reset+p.primary+"DEBUG"+reset+p.ghost+"    diagnose a failure and verify the repair"+reset,
			joinSides(p.info+"WORKSPACE "+reset+p.primary+truncate(project, max(10, width/2))+reset, p.info+"ENGINE "+reset+p.primary+truncate(m.ActiveRoute(), max(10, width/2))+reset, width, p),
			p.ghost+"/help commands · @file context · !shell approved"+reset,
		)
		if len(compact) > height {
			compact = compact[:height]
		}
		return compact
	}
	return lines
}

func mobileConversationLines(m *Model, width int, p palette) []string {
	var lines []string
	for messageIndex, message := range m.Messages {
		status := strings.ToUpper(defaultText(message.Status, "READY"))
		right := message.Time.Format("15:04:05")
		if message.Role == "NEXUS" && m.Busy && messageIndex == len(m.Messages)-1 {
			right = busyDurationLabel(m)
		}
		body := strings.TrimSpace(message.Text)
		if body == "" && message.Role == "NEXUS" {
			switch status {
			case "CANCELLED", "REVISED":
				body = "Superseded by newer instruction. Mission history was preserved."
			case "FAILED":
				body = "Execution stopped safely. Recovery choices are available below."
			default:
				body = liveNarrative(m)
			}
		}

		switch message.Role {
		case "YOU":
			lines = append(lines, joinSides(p.warning+bold+"› REQUEST // "+status+reset, p.ghost+right+reset, width, p))
			for _, wrapped := range WrapText(body, max(8, width-3)) {
				lines = append(lines, p.primary+"  "+wrapped+reset)
			}
		case "NEXUS":
			glyph, style := "●", p.brand
			if status == "DONE" || status == "VERIFIED" || status == "COMPLETE" {
				glyph, style = "✓", p.success
			} else if status == "FAILED" {
				glyph, style = "×", p.failure
			} else if m.Busy && messageIndex == len(m.Messages)-1 {
				glyph = "◌"
			}
			lines = append(lines, joinSides(style+bold+glyph+" NEXUS // "+status+reset, p.ghost+right+reset, width, p))
			wrapped := WrapText(body, max(8, width-5))
			for index, line := range wrapped {
				connector := "│"
				if index == len(wrapped)-1 {
					connector = "└"
				}
				lines = append(lines, p.ghost+"  "+connector+" "+reset+p.primary+line+reset)
			}
			if !m.Busy && (status == "DONE" || status == "VERIFIED" || status == "COMPLETE") && body != "" {
				lines = append(lines, p.success+"  ✓ Evidence-backed response recorded in mission history"+reset)
			}
		case "ERROR":
			lines = append(lines, joinSides(p.failure+bold+"× RECOVERY // "+status+reset, p.ghost+right+reset, width, p))
			for _, wrapped := range WrapText(body, max(8, width-5)) {
				lines = append(lines, p.failure+"  └ "+reset+p.primary+wrapped+reset)
			}
		case "SYSTEM":
			lines = append(lines, joinSides(p.info+bold+"◆ SYSTEM // "+status+reset, p.ghost+right+reset, width, p))
			for _, wrapped := range WrapText(body, max(8, width-5)) {
				lines = append(lines, p.ghost+"  └ "+reset+p.secondary+wrapped+reset)
			}
		}

		if message.Role == "NEXUS" && m.Busy && messageIndex == len(m.Messages)-1 && busyAge(m) >= 20*time.Second {
			lines = append(lines, p.warning+"  ◌ Taking longer than usual"+reset+p.ghost+" · state preserved · Ctrl+C stops safely"+reset)
		}
		if message.Role == "ERROR" || status == "FAILED" {
			lines = append(lines, p.failure+bold+"  RECOVERY PATH"+reset)
			for _, action := range failureActions(message.Category) {
				lines = append(lines, p.brand+"  › "+action.command+reset+p.secondary+"  "+action.description+reset)
			}
			lines = append(lines, p.ghost+"  › /help  all commands and examples"+reset)
		}
		lines = append(lines, "")
	}
	return lines
}

func busyDurationLabel(m *Model) string {
	age := busyAge(m)
	if age <= 0 {
		return "LIVE"
	}
	if age < time.Minute {
		return fmt.Sprintf("LIVE %02ds", int(age.Seconds()))
	}
	return fmt.Sprintf("LIVE %dm%02ds", int(age.Minutes()), int(age.Seconds())%60)
}

func mobileTaskFieldLines(m *Model, width, height int, p palette) []string {
	if height <= 0 {
		return nil
	}
	focus := strings.TrimSpace(m.MissionFocus)
	if focus == "" {
		focus = "Waiting for a mission contract"
	}
	missionStatus := strings.ToUpper(strings.ReplaceAll(defaultText(m.MissionStatus, "ready"), "_", " "))
	changeSurface := strings.TrimSpace(m.MissionSurface)
	if changeSurface == "" {
		changeSurface = filepath.Base(m.Workspace)
	}
	missionClass := strings.ToUpper(defaultText(strings.TrimSpace(m.MissionScale), "unassessed"))
	risk := strings.ToUpper(defaultText(strings.TrimSpace(m.MissionRisk), "unknown"))
	approval := strings.ToUpper(defaultText(strings.TrimSpace(m.MissionApproval), "not required"))
	rows := []string{
		p.brand + bold + "MISSION FIELD // CANONICAL" + reset,
		p.ghost + "One durable state drives interface, tools, recovery, and reporting." + reset,
		"",
		p.info + "STATUS" + reset + "   " + p.primary + missionStatus + fmt.Sprintf(" · %d%%", m.MissionProgress) + reset,
		p.info + "FOCUS" + reset + "    " + p.primary + truncate(focus, max(8, width-12)) + reset,
		p.info + "WORK" + reset + "     " + p.primary + firstNonEmpty(m.MissionFocusID, "UNASSIGNED") + reset,
		p.info + "MISSION CLASS" + reset + "  " + p.primary + missionClass + " · " + risk + " RISK" + reset,
		p.info + "CHANGE SURFACE" + reset + "  " + p.primary + truncate(changeSurface, max(8, width-12)) + reset,
		p.info + "ROUTE" + reset + "    " + p.primary + truncate(m.ActiveRoute(), max(8, width-12)) + reset,
		p.info + "CHANGE POLICY" + reset + "  " + p.warning + strings.ToUpper(m.Permission) + reset + p.secondary + " · " + approval + reset,
		p.info + "LEDGER" + reset + "   " + p.success + fmt.Sprintf("revision %d · replayable", m.MissionRevision) + reset,
	}
	if len(rows) > height {
		return rows[:height]
	}
	for len(rows) < height {
		rows = append(rows, "")
	}
	return rows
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

func compactExecutionStages(m *Model, width, frame int, p palette) string {
	stages := []string{"ORIENT", "PLAN", "ACT", "VERIFY", "REFLECT", "REPORT"}
	active := activeStage(m.Phase)
	parts := make([]string, 0, len(stages))
	for index, stage := range stages {
		style, glyph := p.ghost, "○"
		if index < active {
			style, glyph = p.success, "✓"
		} else if index == active {
			style, glyph = p.warning+bold, spinnerGlyph(m, frame)
		}
		parts = append(parts, fmt.Sprintf("%s%02d %s %s%s", style, index+1, stage, glyph, reset))
	}
	return truncateANSI(strings.Join(parts, "  "), width, p)
}

func mobileExecutionLines(m *Model, width, frame int, p palette) []string {
	focus := strings.TrimSpace(m.MissionFocus)
	if focus == "" {
		focus = "Establishing the next verified work item"
	}
	proof := fmt.Sprintf("%d evidence record(s) · %d blocker(s)", m.MissionEvidence, m.MissionBlockers)
	if m.MissionEvidence == 0 {
		proof = "Verification evidence has not been recorded yet"
	}
	control := strings.ToUpper(m.Permission)
	if m.MissionApproval != "" {
		control += " · " + strings.ToUpper(m.MissionApproval)
	}
	contractGlyph, contractStyle := "□", p.ghost
	if m.MissionID != "" || m.TaskID != "" {
		contractGlyph, contractStyle = "✓", p.success
	}
	proofGlyph, proofStyle := "□", p.ghost
	if m.MissionEvidence > 0 {
		proofGlyph, proofStyle = "✓", p.success
	}
	lines := []string{
		joinSides(p.brand+bold+"EXECUTION // ACTIVE"+reset, p.warning+spinnerGlyph(m, frame)+" "+experienceLabel(m.Phase)+reset, width, p),
		compactExecutionStages(m, width, frame, p),
		"",
		p.success + "● " + reset + p.primary + bold + "UPDATE TODOS" + reset,
		contractStyle + "  ├ " + contractGlyph + reset + p.secondary + " Contract the requested outcome" + reset,
		p.warning + "  ├ " + spinnerGlyph(m, frame) + reset + p.primary + " Execute the active focus safely" + reset,
		proofStyle + "  └ " + proofGlyph + reset + p.secondary + " Satisfy fresh verification evidence" + reset,
		"",
		p.brand + "● " + reset + p.primary + bold + liveNarrative(m) + reset,
		p.info + bold + "PROOF & CONTROL // CURRENT GATE" + reset,
		p.ghost + "  ├ " + reset + p.info + "FOCUS" + reset + p.primary + "  " + truncate(focus, max(8, width-14)) + reset,
		p.ghost + "  ├ " + reset + p.success + "PROOF" + reset + p.secondary + "  " + truncate(proof, max(8, width-14)) + reset,
		p.ghost + "  └ " + reset + p.warning + "CONTROL" + reset + p.secondary + "  " + truncate(control, max(8, width-16)) + reset,
	}
	if age := busyAge(m); age >= 20*time.Second {
		lines = append(lines, p.warning+"◌ Provider latency detected"+reset+p.ghost+" · mission remains interruptible"+reset)
	}
	lines = append(lines, "", p.secondary+bold+"RECENT SIGNALS // LIVE WORK LOG"+reset)
	shown := 0
	for index := len(m.Activities) - 1; index >= 0 && shown < 5; index-- {
		activity := m.Activities[index]
		if activity.TaskID != "" && m.TaskID != "" && activity.TaskID != m.TaskID {
			continue
		}
		icon, stage := semanticStage(activity)
		style := p.secondary
		status := strings.ToUpper(activity.Status)
		switch status {
		case "DONE", "READY", "VERIFIED", "COMPLETED", "LOADED":
			icon, style = "✓", p.success
		case "FAILED", "DENIED", "BLOCKED", "REJECTED":
			icon, style = "×", p.failure
		case "RUNNING", "STARTED", "WAITING", "REPLAN", "STREAMING":
			icon, style = spinnerGlyph(m, frame), p.warning
		}
		label := strings.TrimSpace(activity.Label)
		detail := strings.TrimSpace(activity.Detail)
		lines = append(lines, truncateANSI(style+icon+reset+" "+p.primary+bold+stage+reset+"  "+p.primary+label+reset, width, p))
		if detail != "" {
			lines = append(lines, truncateANSI(p.ghost+"  └ "+reset+p.secondary+detail+reset, width, p))
		}
		shown++
	}
	if shown == 0 {
		lines = append(lines, p.ghost+"◇ Waiting for the first observable core event"+reset)
	}
	lines = append(lines,
		"",
		p.secondary+bold+"MISSION CONTEXT // LIVE"+reset,
		joinSides(p.info+"FILES "+reset+p.primary+fmt.Sprintf("%d", m.FileCount)+reset, p.info+"TOOLS "+reset+p.primary+fmt.Sprintf("%d", m.ToolCount)+reset, width, p),
		joinSides(p.info+"TEAM "+reset+p.primary+fmt.Sprintf("%d", max(m.MissionTeamCount, m.AgentCount))+reset, p.info+"LEDGER "+reset+p.primary+fmt.Sprintf("REV %d", m.MissionRevision)+reset, width, p),
		joinSides(p.info+"BUDGET "+reset+p.primary+fmt.Sprintf("%d%%", m.MissionBudgetPct)+reset, p.info+"REMAIN "+reset+p.primary+fmt.Sprintf("TOOLS %d · WRITES %d", m.MissionBudgetTools, m.MissionBudgetWrites)+reset, width, p),
		joinSides(p.info+"ROUTE "+reset+p.primary+truncate(m.ActiveRoute(), max(10, width/2))+reset, p.info+"HEALTH "+reset+p.success+strings.ToUpper(defaultText(m.ProviderHealth, "ready"))+reset, width, p),
		"",
		p.secondary+bold+"NEXT CHECKPOINT // PROOF BEFORE COMPLETION"+reset,
		p.brand+"› "+reset+p.primary+truncate("Verify the active change against the mission contract", max(8, width-3))+reset,
		p.ghost+"  Approval remains scoped · evidence is retained · Ctrl+C stops safely"+reset,
	)
	return lines
}

func mobileRecoveryLines(m *Model, width int, p palette) []string {
	lines := append([]string{}, nexiSignalLines(width, "RECOVERY READY", "↻", 203, p)...)
	lines = append(lines,
		"",
		p.failure+bold+"STATE PRESERVED // CHECKPOINT READY"+reset,
		p.success+"✓ "+reset+p.secondary+fmt.Sprintf("%d evidence record(s) retained", m.MissionEvidence)+reset,
		p.success+"✓ "+reset+p.secondary+"Workspace checkpoint remains available"+reset,
		p.success+"✓ "+reset+p.secondary+"Mission history and provider failure are recorded"+reset,
		"",
		p.info+bold+"NEXT SAFE ACTION"+reset,
		p.brand+"› /retry"+reset+p.secondary+" retry the last request"+reset,
		p.brand+"› /providers"+reset+p.secondary+" switch or repair the route"+reset,
		p.brand+"› /evidence"+reset+p.secondary+" inspect what was already proven"+reset,
	)
	return lines
}

func mobileCompletionLines(m *Model, width int, p palette) []string {
	lines := append([]string{}, nexiSignalLines(width, "VERIFIED COMPLETE", "✓", 84, p)...)
	lines = append(lines,
		"",
		p.success+bold+"MISSION COMPLETE // EVIDENCE BACKED"+reset,
		p.secondary+fmt.Sprintf("Evidence %d  ·  Blockers %d  ·  Ledger revision %d", m.MissionEvidence, m.MissionBlockers, m.MissionRevision)+reset,
		p.success+"✓ "+reset+p.secondary+"Requested outcome reported with observed proof"+reset,
		p.success+"✓ "+reset+p.secondary+"Uncertainty remains explicit instead of hidden"+reset,
		"",
		p.info+bold+"NEXT"+reset+p.ghost+"  /evidence full proof · /new fresh mission · /changes workspace diff"+reset,
	)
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
	titlePrefix := "◆ "
	if overlay.Action == "select_engine" || overlay.Action == "respond_permission" || overlay.Action == "respond_mission_approval" {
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
		lines = append(lines,
			p.warning+bold+"CHANGE CONTROL // OPERATOR DECISION"+reset,
			p.ghost+"One request. One explicit scope. No silent permission expansion."+reset,
			"",
		)
		lines = append(lines, nexiSignalLines(width, "OPERATOR DECISION", "?", 214, p)...)
		lines = append(lines, "", p.info+bold+"REQUEST"+reset)
		for _, line := range WrapText(overlay.Question, max(8, width-3)) {
			lines = append(lines, p.secondary+"▎ "+line+reset)
		}
		lines = append(lines, "", p.info+bold+"DECISION"+reset)
	}
	if overlay.Action == "respond_mission_approval" && strings.TrimSpace(overlay.Question) != "" {
		lines = append(lines,
			p.warning+bold+"OPERATOR AUTHORIZATION REQUIRED"+reset,
			p.ghost+"NEXUS has not contacted the provider or changed the workspace."+reset,
			"",
		)
		lines = append(lines, nexiSignalLines(width, "MISSION CHECKPOINT", "?", 214, p)...)
		lines = append(lines, "")
		for _, line := range strings.Split(overlay.Question, "\n") {
			trimmed := strings.TrimSpace(line)
			if trimmed == "" {
				lines = append(lines, "")
				continue
			}
			if trimmed == "OUTCOME" || trimmed == "WHY THIS CHECKPOINT" {
				lines = append(lines, p.info+bold+trimmed+reset)
				continue
			}
			style, prefix := p.secondary, "▎ "
			if strings.HasPrefix(trimmed, "CHANGE SURFACE") || strings.HasPrefix(trimmed, "RISK") {
				style, prefix = p.warning, "◆ "
			}
			for _, wrapped := range WrapText(trimmed, max(8, width-4)) {
				lines = append(lines, style+prefix+wrapped+reset)
			}
		}
		lines = append(lines,
			"",
			p.info+bold+"CONTROL GUARANTEES"+reset,
			p.success+"✓ "+reset+p.secondary+"Mission approval is scoped to this mission only"+reset,
			p.success+"✓ "+reset+p.secondary+"Risky tools can still request separate approval"+reset,
			p.success+"✓ "+reset+p.secondary+"Denying leaves the workspace unchanged"+reset,
			"",
			p.info+bold+"DECISION"+reset,
		)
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
			overlay.Action == "respond_permission" || overlay.Action == "respond_mission_approval",
			p,
		))
		if overlay.Action == "select_engine" {
			lines = append(lines, "")
		}
	}
	if overlay.Action == "select_engine" {
		lines = append(lines,
			p.info+bold+"AUTHORIZATION FLOW // OFFICIAL"+reset,
			p.brand+"01"+reset+"  "+p.primary+"Open the provider's official sign-in flow"+reset,
			p.brand+"02"+reset+"  "+p.primary+"Choose and authorize the account there"+reset,
			p.brand+"03"+reset+"  "+p.primary+"The official CLI retains its own session"+reset,
			p.brand+"04"+reset+"  "+p.primary+"Return to NEXUS and refresh route health"+reset,
			p.ghost+"Codex on phones: press d for device-code authorization"+reset,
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
	for index, row := range logo {
		logo[index] = centerANSI(row, width)
	}
	traceRows := visibleSteps
	if height < 23 {
		traceRows = min(traceRows, 4)
	}
	traceStart := max(0, visibleSteps-traceRows)

	var content []string
	content = append(content, joinSides(
		p.brand+bold+"NEXUS FORGE "+compactRelease(m.Version)+reset,
		p.ghost+localNow().Format("15:04:05")+reset,
		width,
		p,
	))
	content = append(content, "")
	content = append(content, logo...)
	content = append(content,
		centerANSI(p.info+bold+"F  O  R  G  E"+reset, width),
		centerANSI(p.secondary+"NEXUS FORGE  ·  native agent runtime"+reset, width),
		centerANSI(p.ghost+"terminal intelligence · governed execution"+reset, width),
		"",
	)

	traceTitle := fmt.Sprintf("%sBOOT SEQUENCE%s  %s%d/%d modules%s", p.secondary+bold, reset, p.primary, visibleSteps, len(m.BootSteps), reset)
	content = append(content, centerANSI(traceTitle, width))
	bootPercent := 0
	if len(m.BootSteps) > 0 {
		bootPercent = (visibleSteps * 100) / len(m.BootSteps)
	}
	content = append(content, centerANSI(progressMeter(bootPercent, clamp(width/2, 18, 38), p)+p.ghost+fmt.Sprintf(" %d%%", bootPercent)+reset, width))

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
		ready := fmt.Sprintf("%s%s NEXUS ONLINE%s  %s%s/%s%s", p.success+bold, pulse, reset, p.secondary, m.Provider, truncate(m.ProviderModel, 28), reset)
		content = append(content, centerANSI(ready, width))
		content = append(content, centerANSI(p.ghost+"mission home ready · Enter to begin"+reset, width))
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
	right := p.secondary + localNow().Format("15:04:05") + reset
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
		label := experienceLabel(m.Phase)
		if len(m.Queue) > 0 {
			return fmt.Sprintf("%s · %d waiting", label, len(m.Queue))
		}
		return label
	default:
		return "Enter send · Esc edit previous"
	}
}

func sectionRule(title, right string, width int, p palette) string {
	left := p.brand + bold + "▌ " + title + reset
	rightText := p.ghost + right + reset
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
	project := filepath.Base(m.Workspace)
	if m.GitBranch != "" {
		project += "/" + m.GitBranch
	}
	frame := int(localNow().UnixNano() / int64(350*time.Millisecond))
	var lines []string
	lines = append(lines, pixelForgeWordmark(width, p)...)
	lines = append(lines,
		"",
		centerANSI(p.success+bold+"READY FOR INSTRUCTION"+reset, width),
		centerANSI(p.primary+bold+"TERMINAL INTELLIGENCE THAT GETS THINGS DONE."+reset, width),
		centerANSI(p.secondary+"Intelligence with a spine. Evidence governs action."+reset, width),
		"",
	)
	if height >= 24 {
		lines = append(lines, operatorMascotLines(m, width, frame, p)...)
		lines = append(lines, "")
	}
	left := p.brand + "01 " + reset + p.primary + bold + "BUILD" + reset + p.ghost + "  implement with tests and evidence" + reset
	middle := p.brand + "02 " + reset + p.primary + bold + "INSPECT" + reset + p.ghost + "  map architecture and risk" + reset
	right := p.brand + "03 " + reset + p.primary + bold + "DEBUG" + reset + p.ghost + "  reproduce and prove the fix" + reset
	lines = append(lines,
		centerANSI(left, width),
		centerANSI(middle, width),
		centerANSI(right, width),
		"",
		centerANSI(p.info+"WORKSPACE "+reset+p.primary+truncate(project, 30)+reset+p.ghost+"  ·  "+reset+p.info+"ENGINE "+reset+p.primary+truncate(m.ActiveRoute(), 30)+reset, width),
		centerANSI(p.ghost+"/run TASK   /providers   /mission   /help"+reset, width),
	)
	if len(lines) < height {
		top := max(0, (height-len(lines))/3)
		lines = append(make([]string, top), lines...)
	}
	return lines
}

func conversationLines(m *Model, width int, p palette) []string {
	width = max(20, width)
	var lines []string
	for messageIndex, message := range m.Messages {
		status := strings.ToUpper(defaultText(message.Status, "READY"))
		right := message.Time.Format("15:04:05")
		if !message.Completed.IsZero() {
			right += " · " + message.Completed.Sub(message.Time).Round(time.Millisecond).String()
		}
		body := strings.TrimSpace(message.Text)
		if body == "" && message.Role == "NEXUS" {
			if m.Busy && messageIndex == len(m.Messages)-1 {
				body = liveNarrative(m)
			} else {
				body = "No response content was recorded. Mission state remains available."
			}
		}

		switch message.Role {
		case "YOU":
			lines = append(lines, joinSides(p.warning+bold+"› REQUEST // "+status+reset, p.ghost+right+reset, width, p))
			for _, wrapped := range WrapText(body, max(8, width-3)) {
				lines = append(lines, p.primary+"  "+wrapped+reset)
			}
		case "NEXUS":
			glyph, style := "●", p.brand
			if status == "DONE" || status == "VERIFIED" || status == "COMPLETE" {
				glyph, style = "✓", p.success
			} else if status == "FAILED" {
				glyph, style = "×", p.failure
			} else if m.Busy && messageIndex == len(m.Messages)-1 {
				glyph = "◌"
			}
			lines = append(lines, joinSides(style+bold+glyph+" NEXUS // "+status+reset, p.ghost+right+reset, width, p))
			if message.Provider != "" && m.Details {
				lines = append(lines, p.ghost+"  route  "+truncate(message.Provider, max(8, width-10))+reset)
			}
			wrapped := WrapText(body, max(8, width-5))
			for index, line := range wrapped {
				connector := "│"
				if index == len(wrapped)-1 {
					connector = "└"
				}
				cursor := ""
				if status == "STREAMING" && index == len(wrapped)-1 {
					cursor = p.brand + " ▍" + reset
				}
				lines = append(lines, p.ghost+"  "+connector+" "+reset+p.primary+line+reset+cursor)
			}
			if !m.Busy && (status == "DONE" || status == "VERIFIED" || status == "COMPLETE") && body != "" {
				lines = append(lines, p.success+"  ✓ Mission history updated with the final response"+reset)
			}
		case "ERROR":
			lines = append(lines, joinSides(p.failure+bold+"× RECOVERY // "+status+reset, p.ghost+right+reset, width, p))
			for _, wrapped := range WrapText(body, max(8, width-5)) {
				lines = append(lines, p.failure+"  └ "+reset+p.primary+wrapped+reset)
			}
		case "SYSTEM":
			lines = append(lines, joinSides(p.info+bold+"◆ SYSTEM // "+status+reset, p.ghost+right+reset, width, p))
			for _, wrapped := range WrapText(body, max(8, width-5)) {
				lines = append(lines, p.ghost+"  └ "+reset+p.secondary+wrapped+reset)
			}
		}

		if message.Role == "NEXUS" && m.Busy && messageIndex == len(m.Messages)-1 && busyAge(m) >= 20*time.Second {
			lines = append(lines, p.warning+"  ◌ Provider latency detected"+reset+p.ghost+" · mission preserved and interruptible"+reset)
		}
		if message.Role == "ERROR" || status == "FAILED" {
			actions := failureActions(message.Category)
			if len(actions) > 0 {
				lines = append(lines, p.failure+bold+"  RECOVERY PATH"+reset)
				for _, action := range actions {
					lines = append(lines, p.brand+"  › "+action.command+reset+p.secondary+"  "+action.description+reset)
				}
				lines = append(lines, p.ghost+"  › /help  all commands and examples"+reset)
			}
		}
		lines = append(lines, "")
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
		line := fmt.Sprintf("%s%s%s %s%-8s%s %s%-14s%s %s%-7s%s %s%s%s",
			style, icon, reset,
			p.primary+bold, truncate(stage, 8), reset,
			p.secondary, truncate(activity.Label, 14), reset,
			style, truncate(indicator, 7), reset,
			p.primary, truncate(activity.Detail, max(12, width-51)), reset)
		lines = append(lines, truncateANSI(line, width, p))
		if m.Details && activity.TaskID != "" {
			lines = append(lines, truncateANSI("   "+p.ghost+"task "+activity.TaskID+" · "+activity.Time.Format("15:04:05")+reset, width, p))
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
		return []string{sectionRule("COMMAND DECK", "0 matches", width, p), p.failure + "× No matching command" + reset}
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
		line := fmt.Sprintf("%s%s%-10s %-21s %s%s", style, marker,
			strings.ToUpper(truncate(command.Category, 9)), padRight(display, 21), command.Description, reset)
		lines = append(lines, truncateANSI(line, width, p))
	}
	lines = append(lines, truncateANSI(p.ghost+"↑↓ select · →/Enter execute · ←/Esc close · type to filter"+reset, width, p))
	return lines
}

func renderOverlay(overlay *Overlay, width, frame int, p palette, m *Model) []string {
	lines := []string{sectionRule(overlay.Title, overlay.Action, width, p)}
	loading := ""
	if overlay.Loading {
		loading = p.warning + spinnerGlyph(m, frame) + " loading" + reset
	}
	if loading != "" {
		lines = append(lines, truncateANSI(p.brand+"▎"+reset+" "+loading, width, p))
	}
	if strings.HasPrefix(overlay.Action, "onboarding_") && strings.TrimSpace(overlay.Question) != "" {
		lines = append(lines, truncateANSI(p.brand+"▎"+reset+" "+p.brand+bold+"FIRST RUN"+reset+"  "+p.secondary+overlay.Question+reset, width, p))
	}
	if overlay.Kind == "aside" {
		lines = append(lines, truncateANSI(p.brand+"▎"+reset+" "+p.secondary+"Q  "+p.primary+overlay.Question+reset, width, p))
		if !overlay.Loading {
			for _, answer := range WrapText(strings.TrimSpace(overlay.Answer), max(8, width-4)) {
				lines = append(lines, truncateANSI(p.brand+"▎"+reset+" "+p.primary+answer+reset, width, p))
			}
		}
		lines = append(lines, truncateANSI(p.brand+"▎"+reset+" "+p.ghost+"ephemeral · not saved · Esc/Enter close · / command"+reset, width, p))
		return lines
	}
	if overlay.Kind == "secret" {
		masked := strings.Repeat("•", len(overlay.Secret))
		if masked == "" {
			masked = p.secondary + "paste key here" + reset
		}
		lines = append(lines, truncateANSI(p.brand+"▎"+reset+" "+p.brand+bold+"SECURE CREDENTIAL CHANNEL"+reset+"  "+p.ghost+"LOCAL STORE · MODE 0600"+reset, width, p))
		lines = append(lines, truncateANSI(p.brand+"▎"+reset+" "+p.secondary+"Provider  "+p.primary+strings.ToUpper(overlay.Provider)+reset, width, p))
		lines = append(lines, truncateANSI(p.brand+"▎"+reset+" "+p.primary+masked+" ▏"+reset, width, p))
		lines = append(lines, truncateANSI(p.brand+"▎"+reset+" "+p.secondary+overlay.Hint+reset, width, p))
		lines = append(lines, truncateANSI(p.brand+"▎"+reset+" "+p.ghost+"Failed verification is not saved and cannot become the active route."+reset, width, p))
		return lines
	}
	if overlay.Kind == "text" {
		value := overlay.QueryText()
		if value == "" {
			value = p.secondary + "enter value" + reset
		}
		lines = append(lines, truncateANSI(p.brand+"▎"+reset+" "+p.primary+value+" ▏"+reset, width, p))
		lines = append(lines, truncateANSI(p.brand+"▎"+reset+" "+p.secondary+overlay.Hint+reset, width, p))
		return lines
	}
	if overlay.Filterable {
		query := overlay.QueryText()
		if query == "" {
			query = "type to filter"
		}
		lines = append(lines, truncateANSI(p.brand+"▎"+reset+" "+p.secondary+"FILTER  "+p.primary+query+reset, width, p))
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
	lines = append(lines, truncateANSI(p.brand+"▎"+reset+" "+p.secondary+overlay.Hint+reset, width, p))
	return lines
}

func frameLine(content string, width int, p palette) string {
	inner := max(1, width-2)
	content = truncateANSI(content, inner, p)
	padding := max(0, inner-visibleLen(content))
	return "  " + content + strings.Repeat(" ", padding)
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

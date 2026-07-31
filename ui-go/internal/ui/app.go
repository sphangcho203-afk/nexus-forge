package ui

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os"
	"sort"
	"strconv"
	"strings"
	"time"

	"nexus.local/forge/ui/internal/protocol"
	"nexus.local/forge/ui/internal/term"
)

type submitResult struct {
	taskID string
	err    error
}

type asyncResult struct {
	apply       func(*Model)
	err         error
	nonBlocking bool
}

func Run(ctx context.Context, client *protocol.Client, model *Model) (*protocol.BridgeAction, error) {
	raw, err := term.EnterRaw()
	if err != nil {
		return nil, fmt.Errorf("enter terminal raw mode: %w", err)
	}
	defer raw.Restore()
	term.EnterAltScreen(os.Stdout)
	defer term.LeaveAltScreen(os.Stdout)

	keys := make(chan term.Key, 32)
	inputErrors := make(chan error, 1)
	reader := term.NewKeyReader(os.Stdin)
	go func() {
		for {
			key, err := reader.ReadKey()
			if err != nil {
				inputErrors <- err
				return
			}
			keys <- key
		}
	}()

	resize, stopResize := resizeSignals()
	defer stopResize()
	ticker := time.NewTicker(120 * time.Millisecond)
	defer ticker.Stop()
	submissions := make(chan submitResult, 4)
	results := make(chan asyncResult, 16)
	frame := 0
	lastClockSecond := localNow().Second()
	width, height := term.Size()
	redraw := func() { fmt.Fprint(os.Stdout, Render(model, width, height, frame)) }
	redraw()

	for !model.Quit {
		select {
		case <-ctx.Done():
			return nil, ctx.Err()
		case <-resize:
			width, height = term.Size()
			redraw()
		case <-ticker.C:
			nowSecond := localNow().Second()
			if model.ShouldAnimate() || nowSecond != lastClockSecond {
				frame++
				lastClockSecond = nowSecond
				redraw()
			}
		case key := <-keys:
			handleKey(ctx, client, model, key, submissions, results)
			redraw()
		case result := <-submissions:
			if result.err != nil {
				title, detail, action := friendlyClientError(result.err)
				model.FailActive(title, detail, action)
			} else {
				model.TaskID = result.taskID
				if model.PendingSteerCancel {
					model.PendingSteerCancel = false
					cancelForSteer(client, result.taskID)
				}
			}
			redraw()
		case result := <-results:
			if model.Overlay != nil {
				model.Overlay.Loading = false
			}
			if result.err != nil {
				if model.Overlay != nil && model.Overlay.Kind != "secret" {
					model.CloseOverlay()
				}
				title, detail, action := friendlyClientError(result.err)
				model.SetNotice("error", title, detail, action)
				if !result.nonBlocking {
					model.SetPhase("FAILED")
				}
			} else if result.apply != nil {
				result.apply(model)
			}
			redraw()
		case event, ok := <-client.Events():
			if !ok {
				return nil, errors.New("nexus core event stream closed")
			}
			model.ApplyEvent(event)
			if event.Type == "task.completed" || event.Type == "task.cancelled" || event.Type == "task.failed" {
				startNextQueued(ctx, client, model, submissions)
			}
			redraw()
		case err := <-client.Errors():
			if err != nil {
				title, detail, action := friendlyClientError(err)
				model.SetNotice("error", title, detail, action)
				model.SetPhase("FAILED")
				redraw()
			}
		case err := <-inputErrors:
			if errors.Is(err, io.EOF) {
				model.Quit = true
				break
			}
			return nil, fmt.Errorf("read terminal input: %w", err)
		}
	}
	shutdownCtx, cancel := context.WithTimeout(context.Background(), 2*time.Second)
	defer cancel()
	_ = client.Shutdown(shutdownCtx)
	return model.PendingExternal, nil
}

func handleKey(
	ctx context.Context,
	client *protocol.Client,
	model *Model,
	key term.Key,
	submissions chan<- submitResult,
	results chan<- asyncResult,
) {
	if model.BootActive() {
		switch key.Kind {
		case term.KeyCtrlC:
			model.Quit = true
		case term.KeyEscape, term.KeyEnter:
			model.SkipBoot()
		}
		return
	}
	if model.Overlay != nil {
		handleOverlayKey(ctx, client, model, key, submissions, results)
		return
	}

	if model.CommandOpen {
		switch key.Kind {
		case term.KeyUp:
			model.SelectCommand(-1)
			return
		case term.KeyDown:
			model.SelectCommand(1)
			return
		case term.KeyEscape, term.KeyLeft:
			model.ClearComposer()
			return
		case term.KeyEnter, term.KeyRight, term.KeyTab:
			if command, ok := model.SelectedCommand(); ok {
				model.ChooseCommand(command)
				if !command.TakesArgument {
					dispatchCommand(ctx, client, model, command.Name, "", submissions, results)
				}
			}
			return
		}
	}

	switch key.Kind {
	case term.KeyCtrlC:
		if model.Busy {
			if model.TaskID == "" {
				model.SetNotice("warning", "Request is starting", "Cancellation becomes available as soon as the core returns a task ID.", "Wait a moment, then press Ctrl+C again")
				return
			}
			cancelCtx, cancel := context.WithTimeout(context.Background(), time.Second)
			defer cancel()
			_ = client.Cancel(cancelCtx, model.TaskID)
			return
		}
		model.Quit = true
	case term.KeyRune:
		before := model.ComposerText()
		model.InsertRune(key.Rune)
		if key.Rune == '@' && (strings.TrimSpace(before) == "" || strings.HasSuffix(before, " ")) {
			loadContextFiles(ctx, client, model, results)
		}
	case term.KeyBackspace:
		model.Backspace()
	case term.KeyLeft:
		model.MoveCursor(-1)
	case term.KeyRight:
		model.MoveCursor(1)
	case term.KeyHome:
		model.Cursor = 0
	case term.KeyEnd:
		model.Cursor = len(model.Composer)
	case term.KeyPageUp:
		model.Scroll += 8
	case term.KeyPageDown:
		model.Scroll -= 8
		if model.Scroll < 0 {
			model.Scroll = 0
		}
	case term.KeyEscape:
		if model.CommandOpen {
			model.CommandOpen = false
			return
		}
		if strings.TrimSpace(model.ComposerText()) == "" && !model.Busy {
			if previous := model.LastUserText(); previous != "" {
				model.SetComposer(previous)
				model.SetNotice("info", "Editing previous prompt", "Press Enter to submit the edited version.", "Esc clears this notice")
			}
		} else {
			model.ClearNotice()
		}
	case term.KeyTab:
		submitComposer(ctx, client, model, submissions, results, true)
	case term.KeyEnter:
		submitComposer(ctx, client, model, submissions, results, false)
	}
}

func friendlyClientError(err error) (string, string, string) {
	if errors.Is(err, context.DeadlineExceeded) {
		return "Request timed out", "The core did not answer before the local deadline. The session is still preserved.", "/retry or /health"
	}
	if errors.Is(err, context.Canceled) {
		return "Request cancelled", "The operation was cancelled before completion.", "Edit the prompt or retry"
	}
	var rpcErr *protocol.RPCError
	if errors.As(err, &rpcErr) {
		detail := strings.TrimSpace(rpcErr.Error())
		switch rpcErr.Code {
		case -32040:
			return "Session unavailable", detail, "/sessions or /repair"
		case -32042:
			return "Checkpoint restore failed", detail, "/checkpoints"
		case -32070:
			return "Agent is not installed", detail, "/hub shows installation status"
		case -32071:
			return "Agent sign-in required", detail, "/hub opens the official login flow"
		case -32602:
			return "Input needs attention", detail, "Correct the highlighted command"
		case -32603:
			return "Core error contained", detail, "/support"
		default:
			return "NEXUS could not complete that action", detail, "/health"
		}
	}
	lower := strings.ToLower(err.Error())
	switch {
	case strings.Contains(lower, "core stopped"), strings.Contains(lower, "event stream closed"):
		return "Core connection closed", "The local core stopped unexpectedly. Your saved sessions remain on disk.", "/repair, then restart NEXUS"
	case strings.Contains(lower, "permission"):
		return "Permission required", err.Error(), "/permissions"
	default:
		return "Action failed", truncatePlain(err.Error(), 300), "/health"
	}
}

func submitComposer(
	ctx context.Context,
	client *protocol.Client,
	model *Model,
	submissions chan<- submitResult,
	results chan<- asyncResult,
	forceQueue bool,
) {
	text := strings.TrimSpace(model.ComposerText())
	if text == "" {
		return
	}
	if strings.HasPrefix(text, "/") {
		commandName, argument := splitCommand(text)
		if command, ok := model.FindCommand(commandName); ok {
			model.ClearComposer()
			dispatchCommand(ctx, client, model, command.Name, argument, submissions, results)
			return
		}
		model.SetNotice("warning", "Unknown command", commandName+" is not registered by the active core.", "Type / and select a command")
		return
	}
	if strings.HasPrefix(text, "!") {
		commandText := strings.TrimSpace(strings.TrimPrefix(text, "!"))
		if commandText == "" {
			model.SetNotice("info", "Shell shortcut", "Type ! followed by a workspace command.", "Example: ! git status")
			return
		}
		if model.Busy {
			model.SetNotice("warning", "Agent is working", "Shell approvals are not mixed into an active turn.", "Queue a message or press Ctrl+C")
			return
		}
		model.ClearComposer()
		dispatchCommand(ctx, client, model, "/shell", commandText, submissions, results)
		return
	}
	if model.Busy {
		if forceQueue {
			model.QueueUser(text)
			model.ClearComposer()
			return
		}
		model.QueueSteer(text)
		model.ClearComposer()
		if model.TaskID == "" {
			model.PendingSteerCancel = true
		} else {
			cancelForSteer(client, model.TaskID)
		}
		return
	}
	model.AddUser(text)
	model.ClearComposer()
	go func() {
		submitCtx, cancel := context.WithTimeout(ctx, 20*time.Second)
		defer cancel()
		taskID, err := client.SubmitTurn(submitCtx, model.SessionID, text, model.Provider, model.ProviderModel)
		submissions <- submitResult{taskID: taskID, err: err}
	}()
}

func cancelForSteer(client *protocol.Client, taskID string) {
	if client == nil || strings.TrimSpace(taskID) == "" {
		return
	}
	go func() {
		cancelCtx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
		defer cancel()
		_ = client.Cancel(cancelCtx, taskID)
	}()
}

func startNextQueued(ctx context.Context, client *protocol.Client, model *Model, submissions chan<- submitResult) {
	if model.Busy || model.LastFailure != nil || model.Overlay != nil {
		return
	}
	info, ok := model.ActivateNextQueued()
	if !ok {
		return
	}
	go func() {
		submitCtx, cancel := context.WithTimeout(ctx, 20*time.Second)
		defer cancel()
		var taskID string
		var err error
		if info.Mode == "plan" {
			taskID, err = client.SubmitPlan(submitCtx, model.SessionID, info.Text, model.Provider, model.ProviderModel)
		} else if info.Mode == "auto" {
			taskID, err = client.SubmitTurn(submitCtx, model.SessionID, info.Text, model.Provider, model.ProviderModel)
		} else {
			taskID, err = client.SubmitAgent(submitCtx, model.SessionID, info.Text, model.Provider, model.ProviderModel, info.Agent)
		}
		submissions <- submitResult{taskID: taskID, err: err}
	}()
}

func handleOverlayKey(ctx context.Context, client *protocol.Client, model *Model, key term.Key, submissions chan<- submitResult, results chan<- asyncResult) {
	overlay := model.Overlay
	if overlay == nil {
		return
	}
	if strings.HasPrefix(overlay.Action, "onboarding_") && (key.Kind == term.KeyEscape || key.Kind == term.KeyLeft) {
		switch overlay.Action {
		case "onboarding_welcome":
			return
		case "onboarding_terms":
			model.OpenOnboardingWelcome()
		case "onboarding_permission":
			model.OpenOnboardingTerms()
		case "onboarding_route":
			model.OpenOnboardingPermissions()
		}
		return
	}
	if overlay.Action == "terms_back" && (key.Kind == term.KeyEscape || key.Kind == term.KeyLeft) {
		model.CloseOverlay()
		return
	}
	if overlay.Action == "respond_permission" && (key.Kind == term.KeyEscape || key.Kind == term.KeyLeft) {
		respondPermission(ctx, client, model, overlay.Value, "deny", results)
		return
	}
	if overlay.Action == "respond_mission_approval" && (key.Kind == term.KeyEscape || key.Kind == term.KeyLeft) {
		model.SetNotice("warning", "Mission paused", "This large mission still needs an explicit decision.", "Reopen the checkpoint and approve or deny")
		return
	}
	if overlay.Action == "select_engine" && key.Kind == term.KeyRune {
		item, ok := overlay.Selected()
		if !ok {
			return
		}
		switch key.Rune {
		case 't', 'T':
			switch {
			case strings.HasPrefix(item.ID, "bridge:"):
				loadBridgeActions(ctx, client, model, strings.TrimPrefix(item.ID, "bridge:"), results)
			case item.ID == "local:ollama":
				testAndSelectLocal(ctx, client, model, "ollama", results)
			case item.ID == "provider:mock":
				testProviderConnection(ctx, client, model, "mock", results)
			default:
				loadProviderManagers(ctx, client, model, results)
			}
			return
		case 'e', 'E':
			switch {
			case strings.HasPrefix(item.ID, "bridge:"):
				loadBridgeActions(ctx, client, model, strings.TrimPrefix(item.ID, "bridge:"), results)
			case item.ID == "local:ollama":
				loadProviderSettings(ctx, client, model, "ollama", results)
			default:
				loadProviderManagers(ctx, client, model, results)
			}
			return
		}
	}
	if key.Kind == term.KeyRune && key.Rune == '/' && overlay.Kind != "secret" && overlay.Kind != "text" {
		model.CloseOverlay()
		model.SetComposer("/")
		return
	}
	if overlay.Kind == "aside" {
		switch key.Kind {
		case term.KeyEscape, term.KeyLeft, term.KeyEnter:
			model.CloseOverlay()
		}
		return
	}
	if overlay.Loading {
		switch key.Kind {
		case term.KeyEscape, term.KeyLeft:
			model.CloseOverlay()
		case term.KeyBackspace:
			if overlay.Filterable && len(overlay.Query) > 0 {
				overlay.Query = overlay.Query[:len(overlay.Query)-1]
			}
		case term.KeyRune:
			if overlay.Filterable {
				overlay.Query = append(overlay.Query, key.Rune)
			}
		}
		return
	}
	if overlay.Kind == "secret" {
		switch key.Kind {
		case term.KeyEscape, term.KeyLeft:
			model.CloseOverlay()
		case term.KeyBackspace:
			if len(overlay.Secret) > 0 {
				overlay.Secret = overlay.Secret[:len(overlay.Secret)-1]
			}
		case term.KeyRune:
			overlay.Secret = append(overlay.Secret, key.Rune)
		case term.KeyEnter, term.KeyRight:
			keyText := strings.TrimSpace(overlay.SecretText())
			if keyText == "" {
				model.AddError("CONNECT", "API key cannot be empty.")
				return
			}
			provider := overlay.Provider
			overlay.Loading = true
			go func() {
				callCtx, cancel := context.WithTimeout(ctx, 40*time.Second)
				defer cancel()
				err := client.ConnectProvider(callCtx, provider, keyText, true)
				if err != nil {
					title, detail, action := friendlyClientError(err)
					results <- asyncResult{apply: func(m *Model) {
						m.CloseOverlay()
						if m.Provider == provider {
							m.Provider, m.ProviderModel = "mock", "nexus-mock"
						}
						m.SetNotice("error", title, detail, action+" · Provider Control remains available")
						loadProviderManagers(ctx, client, m, results)
					}}
					return
				}
				results <- asyncResult{apply: func(m *Model) {
					m.CloseOverlay()
					m.SetNotice("success", "Provider connected", fmt.Sprintf("%s credential was tested and saved.", provider), "Choose model, test route, then activate")
					loadProviderSettings(ctx, client, m, provider, results)
				}}
			}()
		}
		return
	}

	if overlay.Kind == "text" {
		switch key.Kind {
		case term.KeyEscape, term.KeyLeft:
			model.CloseOverlay()
		case term.KeyBackspace:
			if len(overlay.Query) > 0 {
				overlay.Query = overlay.Query[:len(overlay.Query)-1]
			}
		case term.KeyRune:
			overlay.Query = append(overlay.Query, key.Rune)
		case term.KeyEnter, term.KeyRight:
			value := strings.TrimSpace(overlay.QueryText())
			applyProviderTextAction(ctx, client, model, overlay.Action, overlay.Provider, value, results)
		}
		return
	}

	switch key.Kind {
	case term.KeyEscape, term.KeyLeft:
		model.CloseOverlay()
	case term.KeyUp:
		overlay.Move(-1)
	case term.KeyDown:
		overlay.Move(1)
	case term.KeyPageUp:
		overlay.Move(-5)
	case term.KeyPageDown:
		overlay.Move(5)
	case term.KeyBackspace:
		if overlay.Filterable && len(overlay.Query) > 0 {
			overlay.Query = overlay.Query[:len(overlay.Query)-1]
			overlay.Index = 0
		}
	case term.KeyRune:
		if overlay.Filterable {
			overlay.Query = append(overlay.Query, key.Rune)
			overlay.Index = 0
		}
	case term.KeyEnter, term.KeyRight:
		item, ok := overlay.Selected()
		if !ok {
			return
		}
		executeOverlaySelection(ctx, client, model, overlay.Action, item, submissions, results)
	}
}

func applyProviderTextAction(
	ctx context.Context,
	client *protocol.Client,
	model *Model,
	action string,
	provider string,
	value string,
	results chan<- asyncResult,
) {
	if model.Overlay == nil {
		return
	}
	if action == "deny_permission_note" {
		approvalID := provider
		model.Overlay.Loading = true
		go func() {
			callCtx, cancel := context.WithTimeout(ctx, 12*time.Second)
			defer cancel()
			err := client.RespondPermission(callCtx, approvalID, "deny", value)
			results <- asyncResult{err: err, apply: func(m *Model) {
				m.CloseOverlay()
				m.SetNotice("info", "Request denied", "The agent received your correction.", "Continue or steer the task")
			}}
		}()
		return
	}
	if action == "create_provider_profile" {
		if value == "" {
			model.SetNotice("warning", "Profile name required", "Use letters, numbers, dots, dashes, or underscores.", "Enter a profile name")
			return
		}
		model.Overlay.Loading = true
		go func() {
			callCtx, cancel := context.WithTimeout(ctx, 15*time.Second)
			defer cancel()
			settings, err := client.CreateProviderProfile(callCtx, value, provider)
			results <- asyncResult{err: err, apply: func(m *Model) {
				m.CloseOverlay()
				m.SetNotice("success", "Provider profile created", settings.Provider+" is ready to configure.", "Add endpoint, key, and model")
				loadProviderSettings(ctx, client, m, settings.Provider, results)
			}}
		}()
		return
	}

	patch := protocol.ProviderSettingsPatch{}
	title := "Provider settings saved"
	detail := provider
	switch action {
	case "save_provider_display_name":
		patch.DisplayName = &value
		title = "Display name saved"
	case "save_provider_endpoint":
		patch.BaseURL = &value
		title = "Endpoint saved"
	case "save_provider_models_path":
		patch.ModelsPath = &value
		title = "Models path saved"
	case "save_provider_chat_path":
		patch.ChatPath = &value
		title = "Chat path saved"
	case "save_provider_timeout":
		timeout, err := strconv.Atoi(value)
		if err != nil || timeout < 5 || timeout > 600 {
			model.SetNotice("warning", "Invalid timeout", "Enter a whole number from 5 to 600 seconds.", "Correct the value")
			return
		}
		patch.TimeoutSeconds = &timeout
		title = "Timeout saved"
		detail = fmt.Sprintf("%s · %ds", provider, timeout)
	case "save_provider_headers":
		headers, err := parseProviderHeaders(value)
		if err != nil {
			model.SetNotice("warning", "Headers not saved", err.Error(), "Use Name=Value; Name=Value")
			return
		}
		patch.Headers = headers
		title = "Headers saved"
		detail = fmt.Sprintf("%s · %d non-secret header(s)", provider, len(headers))
	case "save_provider_organization":
		patch.Organization = &value
		title = "Organisation saved"
	case "save_provider_project":
		patch.Project = &value
		title = "Project saved"
	case "save_provider_auth_header":
		patch.AuthHeader = &value
		title = "Authentication header saved"
	case "save_provider_auth_prefix":
		patch.AuthPrefix = &value
		title = "Authentication prefix saved"
	default:
		model.SetNotice("warning", "Unsupported provider edit", action, "/help")
		return
	}

	model.Overlay.Loading = true
	go func() {
		callCtx, cancel := context.WithTimeout(ctx, 20*time.Second)
		defer cancel()
		settings, err := client.SetProviderSettings(callCtx, provider, patch)
		results <- asyncResult{err: err, apply: func(m *Model) {
			m.CloseOverlay()
			m.SetNotice("success", title, detail, "Provider profile updated")
			loadProviderSettings(ctx, client, m, settings.Provider, results)
		}}
	}()
}

func parseProviderHeaders(value string) (map[string]string, error) {
	headers := map[string]string{}
	value = strings.TrimSpace(value)
	if value == "" {
		return headers, nil
	}
	parts := strings.FieldsFunc(value, func(r rune) bool { return r == ';' || r == '\n' })
	for _, part := range parts {
		part = strings.TrimSpace(part)
		if part == "" {
			continue
		}
		separator := strings.Index(part, "=")
		if separator < 1 {
			separator = strings.Index(part, ":")
		}
		if separator < 1 {
			return nil, fmt.Errorf("header %q needs Name=Value", part)
		}
		name := strings.TrimSpace(part[:separator])
		headerValue := strings.TrimSpace(part[separator+1:])
		if name == "" || headerValue == "" {
			return nil, fmt.Errorf("header %q is incomplete", part)
		}
		lower := strings.ToLower(name)
		switch lower {
		case "authorization", "proxy-authorization", "x-api-key", "api-key":
			return nil, fmt.Errorf("%s is secret; save it with Edit API key", name)
		}
		headers[name] = headerValue
	}
	return headers, nil
}

func formatProviderHeaders(headers map[string]string) string {
	if len(headers) == 0 {
		return ""
	}
	keys := make([]string, 0, len(headers))
	for key := range headers {
		keys = append(keys, key)
	}
	sort.Strings(keys)
	parts := make([]string, 0, len(keys))
	for _, key := range keys {
		parts = append(parts, key+"="+headers[key])
	}
	return strings.Join(parts, "; ")
}

func testProviderConnection(ctx context.Context, client *protocol.Client, model *Model, provider string, results chan<- asyncResult) {
	if model.Overlay != nil {
		model.Overlay.Loading = true
	}
	model.AddActivity("LINK", provider, "RUNNING", "Testing endpoint and model catalogue", "")
	go func() {
		callCtx, cancel := context.WithTimeout(ctx, 50*time.Second)
		defer cancel()
		test, err := client.TestProvider(callCtx, provider)
		results <- asyncResult{err: err, apply: func(m *Model) {
			m.CloseOverlay()
			status := "FAILED"
			level := "warning"
			title := "Provider test failed"
			action := "Provider quarantined · repair it in /providers"
			if test.OK {
				status = "READY"
				level = "success"
				title = "Provider ready"
				action = "Choose a model or continue typing"
			}
			detail := test.Detail
			if test.ModelCount > 0 {
				detail = fmt.Sprintf("%s · %d model(s) · %dms", detail, test.ModelCount, test.LatencyMS)
			}
			if !test.OK && m.Provider == provider {
				m.Provider, m.ProviderModel = "mock", "nexus-mock"
			}
			m.AddActivity("LINK", provider, status, detail, "")
			m.SetNotice(level, title, detail, action)
			loadProviderSettings(ctx, client, m, provider, results)
		}}
	}()
}

func executeOverlaySelection(
	ctx context.Context,
	client *protocol.Client,
	model *Model,
	action string,
	item OverlayItem,
	submissions chan<- submitResult,
	results chan<- asyncResult,
) {
	if strings.HasPrefix(action, "bridge_menu:") {
		bridgeID := item.ID
		if explicit := strings.TrimPrefix(action, "bridge_menu:"); explicit != "" {
			bridgeID = explicit
		}
		loadBridgeActions(ctx, client, model, bridgeID, results)
		return
	}
	if strings.HasPrefix(action, "bridge_action:") {
		bridgeID := strings.TrimPrefix(action, "bridge_action:")
		switch item.ID {
		case "use":
			selectBridge(ctx, client, model, bridgeID, results)
		case "status":
			loadBridgeActions(ctx, client, model, bridgeID, results)
		default:
			requestBridgeAction(ctx, client, model, bridgeID, item.ID, results)
		}
		return
	}
	switch action {
	case "onboarding_welcome":
		switch item.ID {
		case "begin":
			model.OpenOnboardingTerms()
		case "exit":
			model.Quit = true
		}
	case "onboarding_terms":
		switch {
		case strings.HasPrefix(item.ID, "boundary:"):
			model.SetNotice("info", item.Label, item.Description, "Review all boundaries, then choose Accept and continue")
		case item.ID == "exit":
			model.Quit = true
		case item.ID == "accept":
			model.Overlay.Loading = true
			go func() {
				callCtx, cancel := context.WithTimeout(ctx, 10*time.Second)
				defer cancel()
				_, err := client.AcceptSetup(callCtx)
				results <- asyncResult{err: err, apply: func(m *Model) {
					m.SetNotice("success", "Safe-use boundaries accepted", "Acceptance was recorded locally. No account token was copied.", "Choose change-control mode")
					m.OpenOnboardingPermissions()
				}}
			}()
		}
	case "onboarding_permission":
		model.Overlay.Loading = true
		go func() {
			callCtx, cancel := context.WithTimeout(ctx, 10*time.Second)
			defer cancel()
			err := client.SetPermissions(callCtx, item.ID)
			results <- asyncResult{err: err, apply: func(m *Model) {
				m.Permission = item.ID
				m.SetNotice("success", "Change control configured", strings.Title(item.ID)+" mode is active.", "Choose an engine path")
				m.OpenOnboardingRoute()
			}}
		}()
	case "onboarding_route":
		model.Overlay.Loading = true
		choice := item.ID
		go func() {
			callCtx, cancel := context.WithTimeout(ctx, 15*time.Second)
			defer cancel()
			selectedProvider, selectedModel := model.Provider, model.ProviderModel
			var err error
			if choice == "offline" {
				selectedProvider, selectedModel, err = client.SelectProvider(callCtx, model.SessionID, "mock")
			}
			if err == nil {
				_, err = client.CompleteSetup(callCtx)
			}
			results <- asyncResult{err: err, apply: func(m *Model) {
				m.SetupComplete = true
				m.Provider, m.ProviderModel = selectedProvider, selectedModel
				m.CloseOverlay()
				switch choice {
				case "providers":
					m.SetNotice("success", "Initialization complete", "NEXUS is ready. Provider Control will verify a route before activation.", "Configure a provider")
					loadProviderManagers(ctx, client, m, results)
				case "agents":
					m.SetNotice("success", "Initialization complete", "NEXUS is ready. Official account sign-in stays inside each coding-agent CLI.", "Choose an agent")
					loadBridgeHub(ctx, client, m, results)
				default:
					m.SetNotice("success", "NEXUS ready", "Offline verification route active. Connect a provider later with /connect.", "Describe what should change")
				}
			}}
		}()
	case "terms_back":
		if item.ID == "back" {
			model.CloseOverlay()
		}
	case "respond_permission":
		approvalID := model.Overlay.Value
		switch item.ID {
		case "deny_note":
			model.OpenText("DENY · SAY WHY", "Optional correction · Enter deny · Esc back", "deny_permission_note", approvalID, "")
			return
		case "allow_once", "always_repo", "deny":
			respondPermission(ctx, client, model, approvalID, item.ID, results)
		}
	case "respond_mission_approval":
		approvalID := model.Overlay.Value
		switch item.ID {
		case "approve", "approve_strict", "deny":
			respondMissionApproval(ctx, client, model, approvalID, item.ID, results)
		}
	case "select_engine":
		switch {
		case strings.HasPrefix(item.ID, "bridge:"):
			activateEngineBridge(ctx, client, model, strings.TrimPrefix(item.ID, "bridge:"), results)
		case item.ID == "local:ollama":
			testAndSelectLocal(ctx, client, model, "ollama", results)
		case item.ID == "provider:mock":
			selectProviderEngine(ctx, client, model, "mock", results)
		case item.ID == "api:manage":
			loadProviderManagers(ctx, client, model, results)
		case item.ID == "connections":
			loadConnections(ctx, client, model, results)
		case item.ID == "advanced":
			loadProviderManagers(ctx, client, model, results)
		}
	case "manage_connection":
		switch item.ID {
		case "codex", "claude":
			loadBridgeActions(ctx, client, model, item.ID, results)
		case "codex_mcp":
			requestBridgeAction(ctx, client, model, "codex", "open", results)
		case "claude_mcp":
			requestBridgeAction(ctx, client, model, "claude", "open", results)
		case "providers":
			loadProviderManagers(ctx, client, model, results)
		case "connector_policy":
			model.OpenDeck("SERVICE CONNECTIONS", "Enter/Esc back", "connection_info", []OverlayItem{
				{ID: "official", Label: "Official connection only", Description: "NEXUS uses a service's published OAuth, MCP, CLI, or API flow", Meta: "NO TOKEN COPYING"},
				{ID: "scope", Label: "Scope before access", Description: "Review the service, account, repository, and permissions before approval", Meta: "CONTROL"},
				{ID: "back", Label: "Back", Description: "Return to connections", Meta: ""},
			}, false)
		}
	case "connection_info":
		loadConnections(ctx, client, model, results)
	case "manage_provider":
		switch item.ID {
		case "__add__":
			openNewProviderProtocol(model)
			return
		case "__offline__":
			selectProviderEngine(ctx, client, model, "mock", results)
			return
		}
		loadProviderSettings(ctx, client, model, item.ID, results)
	case "new_provider_protocol":
		model.OpenText("NEXUS // PROVIDER CONTROL // PROFILE ID", "2–32 lowercase letters, numbers, dots, dashes, or underscores · Enter continue", "create_provider_profile", item.ID, "")
	case "provider_settings":
		provider := model.Overlay.Provider
		switch item.ID {
		case "overview":
			model.SetNotice("info", "Provider route status", item.Description, item.Meta)
		case "credential":
			model.OpenSecret(provider)
		case "test":
			testProviderConnection(ctx, client, model, provider, results)
		case "model":
			model.CloseOverlay()
			loadModelsForProvider(ctx, client, model, provider, results)
		case "display_name":
			model.OpenText("NEXUS // PROVIDER CONTROL // DISPLAY NAME · "+strings.ToUpper(provider), "Enter save · Esc cancel", "save_provider_display_name", provider, item.Meta)
		case "endpoint":
			if item.Meta == "BUILT-IN" {
				model.SetNotice("info", "Built-in endpoint", item.Description, "Clone it as a custom provider to change the endpoint")
				return
			}
			model.OpenText("NEXUS // PROVIDER CONTROL // ENDPOINT · "+strings.ToUpper(provider), "Complete http:// or https:// URL · Enter save · Esc cancel", "save_provider_endpoint", provider, item.Description)
		case "models_path":
			model.OpenText("NEXUS // PROVIDER CONTROL // MODELS PATH · "+strings.ToUpper(provider), "Example /models · Enter save", "save_provider_models_path", provider, item.Meta)
		case "chat_path":
			model.OpenText("NEXUS // PROVIDER CONTROL // CHAT PATH · "+strings.ToUpper(provider), "Example /chat/completions · Enter save", "save_provider_chat_path", provider, item.Meta)
		case "timeout":
			model.OpenText("NEXUS // PROVIDER CONTROL // TIMEOUT · "+strings.ToUpper(provider), "5–600 seconds · Enter save", "save_provider_timeout", provider, item.Meta)
		case "headers":
			model.OpenText("NEXUS // PROVIDER CONTROL // HEADERS · "+strings.ToUpper(provider), "Name=Value; Other=Value · secrets use API key", "save_provider_headers", provider, item.Meta)
		case "organization":
			model.OpenText("NEXUS // PROVIDER CONTROL // ORGANISATION · "+strings.ToUpper(provider), "Blank clears · Enter save", "save_provider_organization", provider, item.Meta)
		case "project":
			model.OpenText("NEXUS // PROVIDER CONTROL // PROJECT · "+strings.ToUpper(provider), "Blank clears · Enter save", "save_provider_project", provider, item.Meta)
		case "auth_header":
			model.OpenText("NEXUS // PROVIDER CONTROL // AUTH HEADER · "+strings.ToUpper(provider), "Example Authorization or x-api-key", "save_provider_auth_header", provider, item.Meta)
		case "auth_prefix":
			model.OpenText("NEXUS // PROVIDER CONTROL // AUTH PREFIX · "+strings.ToUpper(provider), "Example Bearer · blank sends raw key", "save_provider_auth_prefix", provider, item.Meta)
		case "tls":
			value := strings.EqualFold(item.Meta, "ON")
			next := !value
			if model.Overlay != nil {
				model.Overlay.Loading = true
			}
			go func() {
				callCtx, cancel := context.WithTimeout(ctx, 15*time.Second)
				defer cancel()
				settings, err := client.SetProviderSettings(callCtx, provider, protocol.ProviderSettingsPatch{VerifySSL: &next})
				results <- asyncResult{err: err, apply: func(m *Model) {
					m.CloseOverlay()
					m.SetNotice("success", "TLS verification updated", fmt.Sprintf("%s · enabled: %t", provider, settings.VerifySSL), "Provider profile updated")
					loadProviderSettings(ctx, client, m, provider, results)
				}}
			}()
		case "restore":
			model.Overlay.Loading = true
			go func() {
				callCtx, cancel := context.WithTimeout(ctx, 15*time.Second)
				defer cancel()
				settings, err := client.RestoreProviderProfile(callCtx, provider)
				results <- asyncResult{err: err, apply: func(m *Model) {
					m.CloseOverlay()
					m.SetNotice("success", "Provider restored", provider+" can be edited and tested again.", "Test before activation")
					loadProviderSettings(ctx, client, m, settings.Provider, results)
				}}
			}()
		case "quarantine":
			model.Overlay.Loading = true
			go func() {
				callCtx, cancel := context.WithTimeout(ctx, 15*time.Second)
				defer cancel()
				settings, err := client.QuarantineProviderProfile(callCtx, provider, "Disabled from Provider Control")
				results <- asyncResult{err: err, apply: func(m *Model) {
					m.Provider, m.ProviderModel = "mock", "nexus-mock"
					m.CloseOverlay()
					m.SetNotice("warning", "Provider quarantined", provider+" cannot be activated until restored and retested.", "Offline mock route is safe")
					loadProviderSettings(ctx, client, m, settings.Provider, results)
				}}
			}()
		case "activate":
			model.Overlay.Loading = true
			go func() {
				callCtx, cancel := context.WithTimeout(ctx, 15*time.Second)
				defer cancel()
				selectedProvider, selectedModel, err := client.SelectProvider(callCtx, model.SessionID, provider)
				results <- asyncResult{err: err, apply: func(m *Model) {
					m.Provider, m.ProviderModel = selectedProvider, selectedModel
					m.CloseOverlay()
					m.SetNotice("success", "Provider active", selectedProvider+" · "+selectedModel, "Continue typing")
				}}
			}()
		case "disconnect":
			model.Overlay.Loading = true
			go func() {
				callCtx, cancel := context.WithTimeout(ctx, 12*time.Second)
				defer cancel()
				err := client.DisconnectProvider(callCtx, provider)
				results <- asyncResult{err: err, apply: func(m *Model) {
					m.CloseOverlay()
					m.SetNotice("success", "Credential removed", provider+" is no longer connected by saved key.", "/credentials to reconnect")
					loadProviderSettings(ctx, client, m, provider, results)
				}}
			}()
		case "delete":
			model.Overlay.Loading = true
			go func() {
				callCtx, cancel := context.WithTimeout(ctx, 15*time.Second)
				defer cancel()
				err := client.DeleteProviderProfile(callCtx, provider)
				results <- asyncResult{err: err, apply: func(m *Model) {
					m.CloseOverlay()
					m.SetNotice("success", "Provider profile removed", provider, "Built-in providers remain available")
					loadProviderManagers(ctx, client, m, results)
				}}
			}()
		case "back":
			model.CloseOverlay()
			loadProviderManagers(ctx, client, model, results)
		}
	case "connect_provider":
		if strings.Contains(item.Meta, "no key required") {
			model.CloseOverlay()
			model.SetNotice("success", "Provider ready", item.ID+" does not require an API key.", "Select a model or start typing")
			return
		}
		model.OpenSecret(item.ID)
	case "select_provider":
		model.Overlay.Loading = true
		go func() {
			callCtx, cancel := context.WithTimeout(ctx, 15*time.Second)
			defer cancel()
			provider, selectedModel, err := client.SelectProvider(callCtx, model.SessionID, item.ID)
			results <- asyncResult{err: err, apply: func(m *Model) {
				m.Provider, m.ProviderModel = provider, selectedModel
				m.CloseOverlay()
				m.SetNotice("success", "Provider switched", fmt.Sprintf("%s · %s", provider, selectedModel), "Continue typing")
			}}
		}()
	case "select_model":
		provider := model.Provider
		if model.Overlay != nil && strings.TrimSpace(model.Overlay.Provider) != "" {
			provider = model.Overlay.Provider
		}
		model.Overlay.Loading = true
		go func() {
			callCtx, cancel := context.WithTimeout(ctx, 15*time.Second)
			defer cancel()
			err := client.SelectModel(callCtx, model.SessionID, provider, item.ID)
			results <- asyncResult{err: err, apply: func(m *Model) {
				m.ProviderModel = item.ID
				m.CloseOverlay()
				m.SetNotice("success", "Model selected", fmt.Sprintf("%s/%s", provider, item.ID), "Continue typing")
			}}
		}()
	case "select_permission":
		model.Overlay.Loading = true
		go func() {
			callCtx, cancel := context.WithTimeout(ctx, 10*time.Second)
			defer cancel()
			err := client.SetPermissions(callCtx, item.ID)
			results <- asyncResult{err: err, apply: func(m *Model) {
				m.Permission = item.ID
				m.CloseOverlay()
				m.SetNotice("success", "Permission mode updated", item.ID, "Saved")
			}}
		}()
	case "select_theme":
		model.Theme = item.ID
		model.CloseOverlay()
		if err := SavePreferences(model); err != nil {
			model.SetNotice("warning", "Theme applied for this session", "The preference could not be saved: "+err.Error(), "/health")
		} else {
			model.SetNotice("success", "Theme updated", item.Label, "Saved")
		}
	case "select_motion":
		model.Motion = item.ID
		model.CloseOverlay()
		if err := SavePreferences(model); err != nil {
			model.SetNotice("warning", "Motion applied for this session", "The preference could not be saved: "+err.Error(), "/health")
		} else {
			model.SetNotice("success", "Motion updated", item.Label, "Saved")
		}
	case "approve_skill":
		skillID := model.Overlay.Value
		if item.ID != "approve" {
			model.CloseOverlay()
			model.SetNotice("info", "Skill denied", "No skill steps were executed.", "Continue typing")
			return
		}
		model.CloseOverlay()
		go func() {
			callCtx, cancel := context.WithTimeout(ctx, 180*time.Second)
			defer cancel()
			result, err := client.RunSkill(callCtx, skillID, true)
			results <- asyncResult{err: err, apply: func(m *Model) {
				m.AddSystem("SKILL · "+strings.ToUpper(skillID), formatMap(result))
			}}
		}()
	case "approve_shell":
		commandText := model.Overlay.Value
		if item.ID != "approve" {
			model.CloseOverlay()
			model.SetNotice("info", "Shell command denied", "No process was started.", "Continue typing")
			return
		}
		model.CloseOverlay()
		runToolCommandApproved(ctx, client, model, "shell", map[string]any{"command": []string{"sh", "-lc", commandText}, "timeout": 120}, "SHELL", true, results)
	case "select_layout":
		model.Layout = item.ID
		model.CloseOverlay()
		if err := SavePreferences(model); err != nil {
			model.SetNotice("warning", "Layout applied for this session", "The preference could not be saved: "+err.Error(), "/health")
		} else {
			model.SetNotice("success", "Layout updated", item.Label, "Saved")
		}
	case "recovery":
		switch item.ID {
		case "models":
			model.CloseOverlay()
			loadModels(ctx, client, model, results)
		case "providers":
			model.CloseOverlay()
			loadProviders(ctx, client, model, false, results)
		case "connect":
			model.CloseOverlay()
			loadProviders(ctx, client, model, true, results)
		case "mock":
			model.CloseOverlay()
			go func() {
				callCtx, cancel := context.WithTimeout(ctx, 15*time.Second)
				defer cancel()
				provider, selectedModel, err := client.SelectProvider(callCtx, model.SessionID, "mock")
				results <- asyncResult{err: err, apply: func(m *Model) {
					m.Provider, m.ProviderModel = provider, selectedModel
					m.SetNotice("success", "Offline route active", "The mock pipeline is ready without network or API quota.", "Continue typing")
				}}
			}()
		case "retry":
			model.CloseOverlay()
			retryLastSubmission(ctx, client, model, submissions)
		default:
			model.CloseOverlay()
		}
	case "insert_file_mention":
		text := model.ComposerText()
		if strings.HasSuffix(text, "@") {
			text = strings.TrimSuffix(text, "@") + "@" + item.ID + " "
		} else {
			if text != "" && !strings.HasSuffix(text, " ") {
				text += " "
			}
			text += "@" + item.ID + " "
		}
		model.SetComposer(text)
		model.CloseOverlay()
		model.SetNotice("success", "Context attached", item.ID+" will be read when the request starts.", "Continue typing")
	case "resume_session":
		model.Overlay.Loading = true
		go func() {
			callCtx, cancel := context.WithTimeout(ctx, 12*time.Second)
			defer cancel()
			sessionID, provider, selectedModel, history, err := client.ResumeSession(callCtx, item.ID)
			results <- asyncResult{err: err, apply: func(m *Model) {
				m.SessionID, m.Provider, m.ProviderModel = sessionID, provider, selectedModel
				m.TaskID = ""
				m.Busy = false
				m.Queue = nil
				m.Activities = nil
				m.LoadHistory(history)
				m.CloseOverlay()
				m.SetNotice("success", "Session resumed", fmt.Sprintf("%d message(s) restored", len(history)), "Continue typing")
			}}
		}()
	case "fork_session":
		model.Overlay.Loading = true
		go func() {
			callCtx, cancel := context.WithTimeout(ctx, 12*time.Second)
			defer cancel()
			sessionID, provider, selectedModel, history, err := client.ForkSession(callCtx, item.ID)
			results <- asyncResult{err: err, apply: func(m *Model) {
				m.SessionID, m.Provider, m.ProviderModel = sessionID, provider, selectedModel
				m.TaskID = ""
				m.Busy = false
				m.Queue = nil
				m.Activities = nil
				m.LoadHistory(history)
				m.CloseOverlay()
				m.SetNotice("success", "Session forked", "A new conversation branch was created from "+item.ID+".", "Continue independently")
			}}
		}()
	case "insert_help_command":
		text := item.ID
		if command, ok := model.FindCommand(item.ID); ok && command.TakesArgument {
			text += " "
		}
		model.SetComposer(text)
		model.CloseOverlay()
		model.SetNotice("info", "Command selected", item.Label, "Edit the arguments, then press Enter")
	case "show_item":
		model.CloseOverlay()
		model.AddSystem("DETAIL", strings.TrimSpace(item.Label+"\n"+item.Description+"\n"+item.Meta))
	}
}

func respondPermission(
	ctx context.Context,
	client *protocol.Client,
	model *Model,
	approvalID string,
	decision string,
	results chan<- asyncResult,
) {
	if model.Overlay != nil {
		model.Overlay.Loading = true
	}
	go func() {
		callCtx, cancel := context.WithTimeout(ctx, 12*time.Second)
		defer cancel()
		err := client.RespondPermission(callCtx, approvalID, decision, "")
		results <- asyncResult{err: err, apply: func(m *Model) {
			m.CloseOverlay()
			switch decision {
			case "allow_once":
				m.SetNotice("success", "Approved once", "NEXUS can run this operation one time.", "Review the result")
			case "always_repo":
				m.SetNotice("success", "Repository rule saved", "Only this tool is remembered for this repository.", "/permissions manages the overall mode")
			default:
				m.SetNotice("info", "Request denied", "No operation was started.", "Steer the task or continue")
			}
		}}
	}()
}

func respondMissionApproval(
	ctx context.Context,
	client *protocol.Client,
	model *Model,
	approvalID string,
	decision string,
	results chan<- asyncResult,
) {
	if model.Overlay != nil {
		model.Overlay.Loading = true
	}
	go func() {
		callCtx, cancel := context.WithTimeout(ctx, 12*time.Second)
		defer cancel()
		err := client.RespondMissionApproval(callCtx, approvalID, decision, "")
		results <- asyncResult{err: err, apply: func(m *Model) {
			m.CloseOverlay()
			switch decision {
			case "approve":
				m.MissionApproval = "approved"
				m.SetNotice("success", "Mission approved", "NEXUS can plan and execute this large mission. Tool-level controls remain active.", "Watch focus, changes, and evidence")
			case "approve_strict":
				m.MissionApproval = "approved"
				m.Permission = "strict"
				m.SetNotice("success", "Mission approved · strict", "Every write, network action, and command requires a separate approval.", "Maximum operator control enabled")
			default:
				m.MissionApproval = "denied"
				m.SetNotice("info", "Mission denied", "The large mission was cancelled before provider execution.", "Revise the request and submit again")
			}
		}}
	}()
}

func dispatchCommand(
	ctx context.Context,
	client *protocol.Client,
	model *Model,
	command string,
	argument string,
	submissions chan<- submitResult,
	results chan<- asyncResult,
) {
	switch command {
	case "/exit":
		model.Quit = true
	case "/clear":
		model.Messages = nil
		model.Activities = nil
		model.SetNotice("success", "View cleared", "The saved session was not deleted.", "/resume restores saved history")
	case "/compact":
		removed := model.CompactConversation()
		if removed == 0 {
			model.SetNotice("info", "Nothing to compact", "The visible thread is already short.", "Continue working")
		} else {
			model.SetNotice("success", "Thread compacted", fmt.Sprintf("%d older message card(s) hidden; saved history remains intact.", removed), "/resume restores history")
		}
	case "/help":
		model.OpenHelp()
	case "/new":
		go func() {
			callCtx, cancel := context.WithTimeout(ctx, 10*time.Second)
			defer cancel()
			sessionID, err := client.CreateSession(callCtx, model.Provider, model.ProviderModel)
			results <- asyncResult{err: err, apply: func(m *Model) {
				m.SessionID = sessionID
				m.TaskID = ""
				m.Busy = false
				m.Phase = "READY"
				m.Messages = nil
				m.Activities = nil
				m.Queue = nil
				m.LastFailure = nil
				m.SetNotice("success", "New session ready", "The previous session remains available in /sessions.", "Start typing")
			}}
		}()
	case "/cancel":
		if !model.Busy || model.TaskID == "" {
			model.AddSystem("CANCEL", "No active task to cancel.")
			return
		}
		go func(taskID string) {
			callCtx, cancel := context.WithTimeout(ctx, 5*time.Second)
			defer cancel()
			err := client.Cancel(callCtx, taskID)
			results <- asyncResult{err: err, apply: func(m *Model) {
				m.AddSystem("CANCEL", "Cancellation requested for "+taskID+".")
			}}
		}(model.TaskID)
	case "/setup":
		model.OpenOnboardingWelcome()
	case "/status":
		go func() {
			callCtx, cancel := context.WithTimeout(ctx, 10*time.Second)
			defer cancel()
			status, err := client.Status(callCtx, model.SessionID)
			results <- asyncResult{err: err, apply: func(m *Model) { m.AddSystem("STATUS", formatMap(status)) }}
		}()
	case "/doctor":
		go func() {
			callCtx, cancel := context.WithTimeout(ctx, 15*time.Second)
			defer cancel()
			var diagnostics map[string]any
			err := client.Call(callCtx, "diagnostics.run", map[string]any{}, &diagnostics)
			results <- asyncResult{err: err, apply: func(m *Model) { m.AddSystem("DIAGNOSTICS", formatMap(diagnostics)) }}
		}()
	case "/health":
		go func() {
			callCtx, cancel := context.WithTimeout(ctx, 20*time.Second)
			defer cancel()
			var report map[string]any
			err := client.Call(callCtx, "health.check", map[string]any{}, &report)
			results <- asyncResult{err: err, apply: func(m *Model) { m.AddSystem("HEALTH", formatHealth(report)) }}
		}()
	case "/repair":
		go func() {
			callCtx, cancel := context.WithTimeout(ctx, 30*time.Second)
			defer cancel()
			var result map[string]any
			err := client.Call(callCtx, "system.repair", map[string]any{}, &result)
			results <- asyncResult{err: err, apply: func(m *Model) { m.AddSystem("REPAIR", formatRepair(result)) }}
		}()
	case "/support":
		go func() {
			callCtx, cancel := context.WithTimeout(ctx, 30*time.Second)
			defer cancel()
			var result map[string]any
			err := client.Call(callCtx, "support.bundle", map[string]any{"includeCrashes": 3}, &result)
			results <- asyncResult{err: err, apply: func(m *Model) {
				m.AddSystem("SUPPORT", fmt.Sprintf("BUNDLE  %v\nHEALTH  %v\nPRIVACY %v", result["path"], result["health"], result["privacy"]))
			}}
		}()
	case "/workspace":
		branch := model.GitBranch
		if branch == "" {
			branch = "n/a"
		}
		model.AddSystem("WORKSPACE", fmt.Sprintf(
			"PATH       %s\nTYPE       %s\nBRANCH     %s\nFILES      %d\nTIMEZONE   %s\nBOUNDARY   workspace-scoped",
			model.Workspace, model.WorkspaceKind, branch, model.FileCount, clockZone(),
		))
	case "/route":
		go func() {
			callCtx, cancel := context.WithTimeout(ctx, 10*time.Second)
			defer cancel()
			status, err := client.Status(callCtx, model.SessionID)
			results <- asyncResult{err: err, apply: func(m *Model) {
				m.AddSystem("ROUTE", fmt.Sprintf(
					"PRIMARY      %v/%v\nROUTING      %v\nPERMISSION   %v\nACTIVE TASKS %v",
					status["provider"], status["model"], status["routingMode"], status["permissionMode"], status["activeTasks"],
				))
			}}
		}()
	case "/usage":
		model.AddSystem("USAGE", fmt.Sprintf(
			"SESSION ELAPSED  %s\nMESSAGES         %d\nACTIVITY EVENTS  %d\nTOOLS AVAILABLE  %d\nAGENTS AVAILABLE %d\nNOTE             Provider token/cost telemetry appears only when the provider exposes it.",
			localNow().Sub(model.Started).Round(time.Second), len(model.Messages), len(model.Activities), model.ToolCount, model.AgentCount,
		))
	case "/recovery":
		if model.LastFailure == nil {
			model.AddSystem("RECOVERY", "No provider failure is currently stored.")
			return
		}
		model.OpenRecovery()
	case "/retry":
		retryLastSubmission(ctx, client, model, submissions)
	case "/btw":
		question := strings.TrimSpace(argument)
		if question == "" {
			if model.LastSideAnswer == "" {
				model.SetNotice("info", "Quick question", "Type /btw followed by a question.", "Example: /btw what changed?")
				return
			}
			model.OpenAside(model.LastSideQuestion, model.LastSideAnswer, false)
			return
		}
		model.OpenAside(question, "", true)
		go func() {
			callCtx, cancel := context.WithTimeout(ctx, 45*time.Second)
			defer cancel()
			answer, err := client.AskSideQuestion(
				callCtx,
				model.SessionID,
				question,
				model.Provider,
				model.ProviderModel,
			)
			results <- asyncResult{err: err, nonBlocking: true, apply: func(m *Model) {
				m.LastSideQuestion = question
				m.LastSideAnswer = answer.Answer
				m.OpenAside(question, answer.Answer, false)
			}}
		}()
	case "/keymap":
		model.AddSystem("KEYMAP", "GLOBAL\n↑↓ select  ·  ←/Esc back  ·  →/Enter confirm\nPgUp/PgDn scroll  ·  Home/End move cursor\nCtrl+C cancels active work; Ctrl+C while idle exits\n\nINPUT\n/ commands  ·  /btw asks without interrupting  ·  @file attaches workspace context\nEnter sends; while working Enter steers and Tab queues\nEsc on an empty composer edits your last prompt")
	case "/layout":
		model.OpenDeck("CONSOLE LAYOUT", "↑↓ choose · →/Enter apply · ←/Esc back", "select_layout", []OverlayItem{
			{ID: "system", Label: "System", Description: "Balanced labels, message cards, workflow, and operation log", Meta: activeMeta(model.Layout == "system")},
			{ID: "expanded", Label: "Expanded", Description: "More composer and operation context for long tasks", Meta: activeMeta(model.Layout == "expanded")},
			{ID: "compact", Label: "Compact", Description: "Reduced chrome for short phone terminals", Meta: activeMeta(model.Layout == "compact")},
		}, false)
	case "/details":
		model.Details = !model.Details
		_ = SavePreferences(model)
		model.SetNotice("success", "Details updated", fmt.Sprintf("Expanded activity details: %t", model.Details), "Saved")
	case "/boot":
		model.ReplayBoot()
	case "/hub", "/agent-hub":
		loadBridgeHub(ctx, client, model, results)
	case "/agent-use":
		target := strings.ToLower(strings.TrimSpace(argument))
		if target == "" {
			loadBridgeHub(ctx, client, model, results)
			return
		}
		selectBridge(ctx, client, model, target, results)
	case "/agent-status":
		target := strings.ToLower(strings.TrimSpace(argument))
		if target == "" {
			target = model.Bridge
		}
		loadBridgeActions(ctx, client, model, target, results)
	case "/agent-login", "/agent-open", "/agent-update", "/agent-logout":
		target := strings.ToLower(strings.TrimSpace(argument))
		if target == "" {
			target = model.Bridge
		}
		actionName := strings.TrimPrefix(command, "/agent-")
		requestBridgeAction(ctx, client, model, target, actionName, results)
	case "/codex-security":
		requestCodexSecurity(ctx, client, model, results)
	case "/providers", "/credentials", "/connect":
		loadProviderManagers(ctx, client, model, results)
	case "/provider":
		if argument == "" {
			loadEngineSelector(ctx, client, model, results)
			return
		}
		go func() {
			callCtx, cancel := context.WithTimeout(ctx, 15*time.Second)
			defer cancel()
			provider, selectedModel, err := client.SelectProvider(callCtx, model.SessionID, argument)
			results <- asyncResult{err: err, apply: func(m *Model) {
				m.Provider, m.ProviderModel = provider, selectedModel
				m.SetNotice("success", "Provider switched", fmt.Sprintf("%s · %s", provider, selectedModel), "Continue typing")
			}}
		}()
	case "/connections":
		loadConnections(ctx, client, model, results)
	case "/provider-test":
		target := strings.TrimSpace(argument)
		if target == "" {
			target = model.Provider
		}
		testProviderConnection(ctx, client, model, target, results)
	case "/provider-add":
		name := strings.TrimSpace(argument)
		if name == "" {
			openNewProviderProtocol(model)
			return
		}
		go func() {
			callCtx, cancel := context.WithTimeout(ctx, 15*time.Second)
			defer cancel()
			settings, err := client.CreateProviderProfile(callCtx, name, "openai_compatible")
			results <- asyncResult{err: err, apply: func(m *Model) {
				m.SetNotice("success", "Provider profile created", settings.Provider, "Configure endpoint, key, and model")
				loadProviderSettings(ctx, client, m, settings.Provider, results)
			}}
		}()
	case "/provider-remove":
		name := strings.TrimSpace(argument)
		if name == "" {
			loadProviderManagers(ctx, client, model, results)
			model.SetNotice("info", "Choose a custom provider", "Open its profile and select Delete custom profile.", "Built-in providers cannot be deleted")
			return
		}
		go func() {
			callCtx, cancel := context.WithTimeout(ctx, 15*time.Second)
			defer cancel()
			err := client.DeleteProviderProfile(callCtx, name)
			results <- asyncResult{err: err, apply: func(m *Model) {
				m.SetNotice("success", "Provider profile removed", name, "/providers to inspect profiles")
			}}
		}()
	case "/models", "/model":
		if command == "/model" && argument != "" {
			go func() {
				callCtx, cancel := context.WithTimeout(ctx, 15*time.Second)
				defer cancel()
				err := client.SelectModel(callCtx, model.SessionID, model.Provider, argument)
				results <- asyncResult{err: err, apply: func(m *Model) {
					m.ProviderModel = argument
					m.SetNotice("success", "Model selected", fmt.Sprintf("%s/%s", m.Provider, argument), "Continue typing")
				}}
			}()
			return
		}
		loadModels(ctx, client, model, results)
	case "/permissions":
		if argument != "" {
			go func() {
				callCtx, cancel := context.WithTimeout(ctx, 10*time.Second)
				defer cancel()
				err := client.SetPermissions(callCtx, argument)
				results <- asyncResult{err: err, apply: func(m *Model) {
					m.Permission = argument
					m.SetNotice("success", "Permission mode updated", argument, "Saved")
				}}
			}()
			return
		}
		go func() {
			callCtx, cancel := context.WithTimeout(ctx, 10*time.Second)
			defer cancel()
			active, modes, err := client.GetPermissions(callCtx)
			results <- asyncResult{err: err, apply: func(m *Model) {
				items := make([]OverlayItem, 0, len(modes))
				for _, mode := range modes {
					description := "Requires approval for risky operations"
					if mode == "strict" {
						description = "Read-first; approvals for writes, network, and commands"
					}
					if mode == "autonomous" {
						description = "Broader automatic workspace execution within safety limits"
					}
					meta := ""
					if mode == active {
						meta = "ACTIVE"
					}
					items = append(items, OverlayItem{ID: mode, Label: mode, Description: description, Meta: meta})
				}
				m.OpenDeck("PERMISSION MODE", "↑↓ choose · →/Enter apply · ←/Esc back", "select_permission", items, false)
			}}
		}()
	case "/terms":
		model.OpenTerms("terms_back")
	case "/font":
		model.AddSystem("TERMUX FONT", "NEXUS includes JetBrains Mono Medium under the OFL.\n\nInstall explicitly:  nexus font install\nCheck status:        nexus font status\nRestore old font:    nexus font restore\n\nNEXUS never replaces the Termux font silently.")
	case "/resume":
		if argument == "" {
			loadSessionDeck(ctx, client, model, "resume_session", "SESSIONS · RESUME", results)
			return
		}
		go func() {
			callCtx, cancel := context.WithTimeout(ctx, 10*time.Second)
			defer cancel()
			sessionID, provider, selectedModel, history, err := client.ResumeSession(callCtx, argument)
			results <- asyncResult{err: err, apply: func(m *Model) {
				m.SessionID, m.Provider, m.ProviderModel = sessionID, provider, selectedModel
				m.Activities = nil
				m.LoadHistory(history)
				m.SetNotice("success", "Session resumed", fmt.Sprintf("%d message(s) restored", len(history)), "Continue typing")
			}}
		}()
	case "/fork":
		if argument == "" {
			loadSessionDeck(ctx, client, model, "fork_session", "SESSIONS · FORK", results)
			return
		}
		go func() {
			callCtx, cancel := context.WithTimeout(ctx, 10*time.Second)
			defer cancel()
			sessionID, provider, selectedModel, history, err := client.ForkSession(callCtx, argument)
			results <- asyncResult{err: err, apply: func(m *Model) {
				m.SessionID, m.Provider, m.ProviderModel = sessionID, provider, selectedModel
				m.Activities = nil
				m.LoadHistory(history)
				m.SetNotice("success", "Session forked", "A new branch was created from "+argument+".", "Continue independently")
			}}
		}()
	case "/checkpoints":
		go func() {
			callCtx, cancel := context.WithTimeout(ctx, 10*time.Second)
			defer cancel()
			rows, err := client.ListCheckpoints(callCtx, 40)
			results <- asyncResult{err: err, apply: func(m *Model) {
				items := make([]OverlayItem, 0, len(rows))
				for _, row := range rows {
					id := stringValue(row["id"])
					files, _ := row["files"].([]any)
					items = append(items, OverlayItem{ID: id, Label: id + "  " + stringValue(row["label"]), Description: fmt.Sprintf("%d files · %s", len(files), stringValue(row["workspace"])), Meta: stringValue(row["created_at"])})
				}
				if len(items) == 0 {
					m.AddSystem("CHECKPOINTS", "No checkpoints available.")
					return
				}
				m.OpenDeck("CHECKPOINTS", "↑↓ inspect · /undo ID to restore · ←/Esc back", "show_item", items, true)
			}}
		}()
	case "/checkpoint":
		if argument == "" {
			model.AddSystem("CHECKPOINT", "Usage: /checkpoint FILE[,FILE]")
			return
		}
		paths := strings.FieldsFunc(argument, func(r rune) bool { return r == ',' })
		go func() {
			callCtx, cancel := context.WithTimeout(ctx, 15*time.Second)
			defer cancel()
			row, err := client.CreateCheckpoint(callCtx, paths, "manual checkpoint", model.SessionID)
			results <- asyncResult{err: err, apply: func(m *Model) { m.AddSystem("CHECKPOINT", "Created "+stringValue(row["id"])+".") }}
		}()
	case "/undo":
		if argument == "" {
			model.AddSystem("UNDO", "Usage: /undo CHECKPOINT")
			return
		}
		go func() {
			callCtx, cancel := context.WithTimeout(ctx, 30*time.Second)
			defer cancel()
			row, err := client.RestoreCheckpoint(callCtx, argument)
			results <- asyncResult{err: err, apply: func(m *Model) { m.AddSystem("RESTORED", formatMap(row)) }}
		}()
	case "/sessions":
		loadSessionDeck(ctx, client, model, "resume_session", "SESSIONS", results)
	case "/tools":
		go func() {
			callCtx, cancel := context.WithTimeout(ctx, 10*time.Second)
			defer cancel()
			rows, err := client.ListTools(callCtx)
			results <- asyncResult{err: err, apply: func(m *Model) {
				items := make([]OverlayItem, 0, len(rows))
				for _, row := range rows {
					items = append(items, OverlayItem{ID: stringValue(row["name"]), Label: stringValue(row["name"]), Description: stringValue(row["description"]), Meta: "risk: " + stringValue(row["risk"])})
				}
				m.OpenDeck("TOOLS", "↑↓ inspect · type to filter · ←/Esc back", "show_item", items, true)
			}}
		}()
	case "/agents":
		go func() {
			callCtx, cancel := context.WithTimeout(ctx, 10*time.Second)
			defer cancel()
			rows, err := client.ListAgents(callCtx)
			results <- asyncResult{err: err, apply: func(m *Model) {
				items := make([]OverlayItem, 0, len(rows))
				for _, row := range rows {
					items = append(items, OverlayItem{ID: stringValue(row["id"]), Label: stringValue(row["name"]), Description: stringValue(row["description"])})
				}
				m.OpenDeck("AGENTS", "↑↓ inspect · type to filter · ←/Esc back", "show_item", items, true)
			}}
		}()
	case "/brain":
		go func() {
			callCtx, cancel := context.WithTimeout(ctx, 10*time.Second)
			defer cancel()
			status, err := client.BrainStatus(callCtx)
			results <- asyncResult{err: err, apply: func(m *Model) {
				encoded, _ := json.MarshalIndent(status, "", "  ")
				m.AddSystem("COGNITIVE CORE", string(encoded))
			}}
		}()
	case "/fabric":
		go func() {
			callCtx, cancel := context.WithTimeout(ctx, 10*time.Second)
			defer cancel()
			status, err := client.FabricStatus(callCtx)
			results <- asyncResult{err: err, apply: func(m *Model) {
				encoded, _ := json.MarshalIndent(status, "", "  ")
				m.AddSystem("MISSION FABRIC", string(encoded))
			}}
		}()
	case "/mission":
		loadMissionControl(ctx, client, model, "mission", results)
	case "/evidence":
		loadMissionControl(ctx, client, model, "evidence", results)
	case "/changes":
		loadMissionControl(ctx, client, model, "changes", results)
	case "/team":
		loadMissionControl(ctx, client, model, "team", results)
	case "/world":
		loadMissionControl(ctx, client, model, "world", results)
	case "/skills":
		loadSkills(ctx, client, model, results)
	case "/skill":
		skillID := strings.TrimSpace(argument)
		if skillID == "" {
			loadSkills(ctx, client, model, results)
			return
		}
		model.OpenDeck("SKILL CHECKPOINT", "↑↓ choose · →/Enter confirm · ←/Esc deny", "approve_skill", []OverlayItem{
			{ID: "deny", Label: "Deny", Description: "Do not execute the skill", Meta: "SAFE DEFAULT"},
			{ID: "approve", Label: "Approve once", Description: skillID, Meta: "PERMISSION-GATED"},
		}, false)
		model.Overlay.Value = skillID
	case "/memory":
		go func() {
			callCtx, cancel := context.WithTimeout(ctx, 10*time.Second)
			defer cancel()
			rows, err := client.ListMemory(callCtx, 30)
			results <- asyncResult{err: err, apply: func(m *Model) {
				items := make([]OverlayItem, 0, len(rows))
				for _, row := range rows {
					id := stringValue(row["id"])
					items = append(items, OverlayItem{ID: id, Label: "#" + id + " " + stringValue(row["type"]), Description: stringValue(row["content"]), Meta: stringValue(row["tags"])})
				}
				if len(items) == 0 {
					m.AddSystem("MEMORY", "No persistent memory records.")
					return
				}
				m.OpenDeck("MEMORY", "↑↓ inspect · type to filter · ←/Esc back", "show_item", items, true)
			}}
		}()
	case "/index":
		model.Phase = "INDEXING"
		go func() {
			callCtx, cancel := context.WithTimeout(ctx, 30*time.Second)
			defer cancel()
			indexed, err := client.IndexWorkspace(callCtx, 700)
			results <- asyncResult{err: err, apply: func(m *Model) {
				m.Phase = "READY"
				metadata, _ := indexed["metadata"].(map[string]any)
				m.AddSystem("INDEXED", "Repository map refreshed.\n"+formatMap(metadata))
			}}
		}()
	case "/map":
		runToolCommand(ctx, client, model, "repository_map", map[string]any{}, "REPOSITORY MAP", results)
	case "/git":
		runToolCommand(ctx, client, model, "git_status", map[string]any{}, "GIT STATUS", results)
	case "/diff":
		runToolCommand(ctx, client, model, "git_diff", map[string]any{}, "GIT DIFF", results)
	case "/read":
		if strings.TrimSpace(argument) == "" {
			model.SetComposer("/read ")
			return
		}
		runToolCommand(ctx, client, model, "read_file", map[string]any{"path": argument}, "FILE", results)
	case "/search":
		if strings.TrimSpace(argument) == "" {
			model.SetComposer("/search ")
			return
		}
		commandArgs := []string{"rg", "--line-number", "--hidden", "--glob", "!.git", "--", argument, "."}
		runToolCommand(ctx, client, model, "shell", map[string]any{"command": commandArgs, "timeout": 30}, "SEARCH", results)
	case "/shell":
		if strings.TrimSpace(argument) == "" {
			model.SetComposer("/shell ")
			return
		}
		model.OpenDeck("APPROVAL · SHELL", "↑↓ choose · →/Enter confirm · ←/Esc deny", "approve_shell", []OverlayItem{
			{ID: "deny", Label: "Deny", Description: "Do not run the command", Meta: "SAFE DEFAULT"},
			{ID: "approve", Label: "Approve once", Description: truncatePlain(argument, 70), Meta: "workspace-scoped"},
		}, false)
		model.Overlay.Value = argument
	case "/audit":
		runToolCommand(ctx, client, model, "security_audit", map[string]any{"max_files": 2500, "include_secrets": true}, "DEFENSIVE AUDIT", results)
	case "/hash":
		if strings.TrimSpace(argument) == "" {
			model.SetComposer("/hash ")
			return
		}
		runToolCommand(ctx, client, model, "hash_file", map[string]any{"path": argument}, "SHA-256", results)
	case "/inspect":
		if strings.TrimSpace(argument) == "" {
			model.SetComposer("/inspect ")
			return
		}
		runToolCommand(ctx, client, model, "binary_inspect", map[string]any{"path": argument}, "BINARY INSPECT", results)
	case "/deps":
		runToolCommand(ctx, client, model, "dependency_inventory", map[string]any{}, "DEPENDENCIES", results)
	case "/perm-audit":
		runToolCommand(ctx, client, model, "workspace_permissions", map[string]any{"max_files": 5000}, "PERMISSION AUDIT", results)
	case "/ports":
		runToolCommand(ctx, client, model, "local_ports", map[string]any{}, "LOCAL PORTS", results)
	case "/apk":
		if strings.TrimSpace(argument) == "" {
			model.SetComposer("/apk ")
			return
		}
		runToolCommand(ctx, client, model, "apk_metadata", map[string]any{"path": argument}, "APK METADATA", results)
	case "/activity":
		if len(model.Activities) == 0 {
			model.AddSystem("ACTIVITY", "No structured activity events yet.")
			return
		}
		items := make([]OverlayItem, 0, len(model.Activities))
		for index := len(model.Activities) - 1; index >= 0; index-- {
			activity := model.Activities[index]
			items = append(items, OverlayItem{
				ID:          activity.TaskID,
				Label:       activity.Kind + " · " + activity.Label,
				Description: activity.Detail,
				Meta:        activity.Status + " · " + activity.Time.Format("15:04:05"),
			})
		}
		model.OpenDeck("ACTIVITY TIMELINE", "↑↓ inspect · type to filter · ←/Esc back", "show_item", items, true)
	case "/theme":
		model.OpenDeck("THEME", "↑↓ choose · →/Enter apply · ←/Esc back", "select_theme", []OverlayItem{
			{ID: "forge-graphite", Label: "Forge Graphite", Description: "Warm white, graphite structure, one restrained metal accent", Meta: activeMeta(model.Theme == "forge-graphite")},
			{ID: "monochrome", Label: "Terminal Ink", Description: "Bold and dim hierarchy without colour", Meta: activeMeta(model.Theme == "monochrome")},
			{ID: "high-contrast", Label: "High Contrast", Description: "Bright neutral hierarchy for difficult displays", Meta: activeMeta(model.Theme == "high-contrast")},
		}, false)
	case "/motion":
		model.OpenDeck("MOTION", "↑↓ choose · →/Enter apply · ←/Esc back", "select_motion", []OverlayItem{
			{ID: "full", Label: "Full", Description: "Subtle state-linked animation", Meta: activeMeta(model.Motion == "full")},
			{ID: "reduced", Label: "Reduced", Description: "Slow, minimal motion", Meta: activeMeta(model.Motion == "reduced")},
			{ID: "off", Label: "Off", Description: "Static glyphs only", Meta: activeMeta(model.Motion == "off")},
		}, false)
	case "/about":
		model.AddSystem("ABOUT", "NEXUS FORGE "+model.Version+"\nNative Go interface · Python agent core · JSON-RPC event stream\nA labelled, responsive engineering console with provider routing, tools, sessions, verification, and defensive local analysis.")
	case "/plan":
		if strings.TrimSpace(argument) == "" {
			if model.MissionID != "" {
				loadMissionControl(ctx, client, model, "plan", results)
			} else {
				model.SetComposer("/plan ")
			}
			return
		}
		if model.Busy {
			model.QueueSubmission(SubmissionInfo{Text: argument, Mode: "plan", Agent: "planner"}, "/plan "+argument)
			return
		}
		model.AddTaskUser("/plan", argument)
		model.Phase = "PLANNING"
		go func() {
			callCtx, cancel := context.WithTimeout(ctx, 20*time.Second)
			defer cancel()
			taskID, err := client.SubmitPlan(callCtx, model.SessionID, argument, model.Provider, model.ProviderModel)
			submissions <- submitResult{taskID: taskID, err: err}
		}()
	case "/run":
		startAgentCommand(ctx, client, model, command, argument, "orchestrator", submissions)
	case "/review":
		startAgentCommand(ctx, client, model, command, argument, "reviewer", submissions)
	case "/debug":
		startAgentCommand(ctx, client, model, command, argument, "debugging", submissions)
	case "/security":
		startAgentCommand(ctx, client, model, command, argument, "security", submissions)
	case "/docs":
		startAgentCommand(ctx, client, model, command, argument, "documentation", submissions)
	case "/test":
		startAgentCommand(ctx, client, model, command, defaultArgument(argument, "Run the project test suite, diagnose failures, and report reproducible evidence."), "test-engineer", submissions)
	default:
		model.AddSystem("ERROR", "Command is listed by the core but has no Go handler: "+command)
	}
}

func requireMission(model *Model) (string, bool) {
	missionID := strings.TrimSpace(model.MissionID)
	if missionID == "" {
		model.SetNotice("info", "No active mission", "Start a task before opening mission views.", "Type a task or use /run")
		return "", false
	}
	return missionID, true
}

func loadMissionControl(ctx context.Context, client *protocol.Client, model *Model, view string, results chan<- asyncResult) {
	missionID, ok := requireMission(model)
	if !ok {
		return
	}
	go func() {
		callCtx, cancel := context.WithTimeout(ctx, 15*time.Second)
		defer cancel()
		state, err := client.GetMission(callCtx, missionID)
		results <- asyncResult{err: err, apply: func(m *Model) {
			switch view {
			case "mission":
				strategy, _ := state["strategy"].(map[string]any)
				workflow, _ := state["workflow"].(map[string]any)
				items := []OverlayItem{
					{ID: "status", Label: "Status", Description: stringValue(state["status"]), Meta: strings.ToUpper(stringValue(state["phase"]))},
					{ID: "focus", Label: "Current focus", Description: stringValue(state["focus"]), Meta: stringValue(state["focusId"])},
					{ID: "strategy", Label: "Strategy", Description: stringValue(strategy["mode"]), Meta: fmt.Sprintf("%v cycles", strategy["max_cycles"])},
					{ID: "provider", Label: "Provider", Description: stringValue(state["provider"]) + " / " + stringValue(state["model"]), Meta: strings.ToUpper(stringValue(state["providerHealth"]))},
					{ID: "progress", Label: "Progress", Description: fmt.Sprintf("%d%% · revision %d", numericInt(state["progressPercent"]), numericInt(state["revision"])), Meta: fmt.Sprintf("%v nodes", countArray(workflow["nodes"]))},
					{ID: "permissions", Label: "Change control", Description: stringValue(state["permissionMode"]), Meta: strings.ToUpper(stringValue(state["missionApproval"]))},
				}
				m.OpenDeck("MISSION CONTROL", "↑↓ inspect · ←/Esc back", "show_item", items, false)
			case "plan":
				rows := workGraphRows(state)
				if len(rows) == 0 {
					m.AddSystem("PLAN", "No work graph is available yet.")
					return
				}
				m.OpenDeck("PLAN · WORK GRAPH", "↑↓ inspect · type to filter · ←/Esc back", "show_item", rows, true)
			case "evidence":
				rows := objectRows(state["evidence"], func(index int, row map[string]any) OverlayItem {
					return OverlayItem{ID: fmt.Sprintf("E%03d", index+1), Label: stringValue(row["kind"]) + " · " + stringValue(row["source"]), Description: stringValue(row["detail"]), Meta: truthMeta(row["ok"])}
				})
				if len(rows) == 0 {
					m.AddSystem("EVIDENCE", "No mission evidence has been recorded yet.")
					return
				}
				m.OpenDeck("EVIDENCE BOARD", "↑↓ inspect · type to filter · ←/Esc back", "show_item", rows, true)
			case "changes":
				rows := objectRows(state["toolRuns"], func(index int, row map[string]any) OverlayItem {
					tool := stringValue(row["tool"])
					return OverlayItem{ID: fmt.Sprintf("C%03d", index+1), Label: tool, Description: stringValue(row["output"]), Meta: truthMeta(row["ok"])}
				})
				filtered := rows[:0]
				for _, row := range rows {
					if isChangeTool(row.Label) {
						filtered = append(filtered, row)
					}
				}
				if len(filtered) == 0 {
					m.AddSystem("CHANGES", "No workspace-changing tool activity has been recorded.")
					return
				}
				m.OpenDeck("CHANGES", "↑↓ inspect · type to filter · ←/Esc back", "show_item", filtered, true)
			case "team":
				rows := workGraphRows(state)
				if len(rows) == 0 {
					m.AddSystem("AGENT TEAM", "No specialist assignments are available yet.")
					return
				}
				m.OpenDeck("AGENT TEAM", "↑↓ inspect · type to filter · ←/Esc back", "show_item", rows, true)
			case "world":
				world, _ := state["worldModel"].(map[string]any)
				rows := objectRows(world["facts"], func(index int, row map[string]any) OverlayItem {
					return OverlayItem{ID: stringValue(row["id"]), Label: "Observed fact", Description: stringValue(row["statement"]), Meta: stringValue(row["source"])}
				})
				if unknowns, ok := world["unknowns"].([]any); ok {
					for index, value := range unknowns {
						rows = append(rows, OverlayItem{ID: fmt.Sprintf("U%03d", index+1), Label: "Unknown", Description: stringValue(value), Meta: "OPEN"})
					}
				}
				if len(rows) == 0 {
					m.AddSystem("WORLD MODEL", "No observed facts or unresolved unknowns yet.")
					return
				}
				m.OpenDeck("WORLD MODEL", "↑↓ inspect · type to filter · ←/Esc back", "show_item", rows, true)
			}
		}}
	}()
}

func loadSkills(ctx context.Context, client *protocol.Client, model *Model, results chan<- asyncResult) {
	go func() {
		callCtx, cancel := context.WithTimeout(ctx, 10*time.Second)
		defer cancel()
		rows, err := client.ListSkills(callCtx)
		results <- asyncResult{err: err, apply: func(m *Model) {
			items := make([]OverlayItem, 0, len(rows))
			for _, row := range rows {
				steps := countArray(row["steps"])
				items = append(items, OverlayItem{ID: stringValue(row["id"]), Label: stringValue(row["name"]), Description: stringValue(row["description"]), Meta: fmt.Sprintf("%d steps · %s", steps, stringValue(row["version"]))})
			}
			if len(items) == 0 {
				m.AddSystem("SKILLS", "No installed skills.")
				return
			}
			m.OpenDeck("SKILL REGISTRY", "↑↓ inspect · type to filter · /skill NAME to run", "show_item", items, true)
		}}
	}()
}

func countArray(value any) int {
	if rows, ok := value.([]any); ok {
		return len(rows)
	}
	return 0
}
func truthMeta(value any) string {
	if ok, exists := value.(bool); exists && ok {
		return "VERIFIED"
	}
	return "FAILED"
}
func objectRows(value any, build func(int, map[string]any) OverlayItem) []OverlayItem {
	rows, _ := value.([]any)
	items := make([]OverlayItem, 0, len(rows))
	for index, value := range rows {
		if row, ok := value.(map[string]any); ok {
			items = append(items, build(index, row))
		}
	}
	return items
}
func workGraphRows(state map[string]any) []OverlayItem {
	value := state["workGraph"]
	if workflow, ok := state["workflow"].(map[string]any); ok {
		if nodes, exists := workflow["nodes"]; exists {
			value = nodes
		}
	}
	return objectRows(value, func(index int, row map[string]any) OverlayItem {
		owner := stringValue(row["owner"])
		if owner == "" {
			owner = stringValue(row["assigned_agent"])
		}
		status := stringValue(row["status"])
		if status == "" {
			status = "pending"
		}
		return OverlayItem{ID: stringValue(row["id"]), Label: stringValue(row["title"]), Description: stringValue(row["objective"]), Meta: strings.ToUpper(status) + " · " + owner}
	})
}
func isChangeTool(name string) bool {
	switch name {
	case "write_file", "atomic_edit", "checkpoint_restore", "shell", "create_zip":
		return true
	}
	return false
}

func loadContextFiles(ctx context.Context, client *protocol.Client, model *Model, results chan<- asyncResult) {
	model.OpenDeck("ATTACH CONTEXT", "Indexing workspace · type to filter · Esc back", "insert_file_mention", nil, true)
	model.Overlay.Loading = true
	go func() {
		callCtx, cancel := context.WithTimeout(ctx, 15*time.Second)
		defer cancel()
		index, err := client.IndexWorkspace(callCtx, 1200)
		results <- asyncResult{err: err, apply: func(m *Model) {
			pendingQuery := []rune(nil)
			if m.Overlay != nil && m.Overlay.Action == "insert_file_mention" {
				pendingQuery = append(pendingQuery, m.Overlay.Query...)
			}
			output := strings.TrimSpace(stringValue(index["output"]))
			if output == "" {
				m.SetNotice("info", "No context files found", "The active workspace does not contain readable indexed files.", "/workspace")
				return
			}
			rows := strings.Split(output, "\n")
			items := make([]OverlayItem, 0, len(rows))
			for _, row := range rows {
				path := strings.TrimSpace(row)
				if path == "" {
					continue
				}
				items = append(items, OverlayItem{ID: path, Label: path, Description: "Attach workspace file to this request"})
			}
			if len(items) == 0 {
				m.SetNotice("info", "No context files found", "The workspace index returned no files.", "/index")
				return
			}
			m.OpenDeck("ATTACH CONTEXT", "Type to filter · ↑↓ choose · Enter attach · Esc back", "insert_file_mention", items, true)
			m.Overlay.Query = pendingQuery
			m.Overlay.Index = 0
		}}
	}()
}

func loadSessionDeck(ctx context.Context, client *protocol.Client, model *Model, action, title string, results chan<- asyncResult) {
	go func() {
		callCtx, cancel := context.WithTimeout(ctx, 12*time.Second)
		defer cancel()
		rows, err := client.ListSessions(callCtx, 50)
		results <- asyncResult{err: err, apply: func(m *Model) {
			items := make([]OverlayItem, 0, len(rows))
			for _, row := range rows {
				id := strings.TrimSpace(stringValue(row["id"]))
				if id == "" {
					continue
				}
				task := strings.TrimSpace(stringValue(row["task"]))
				if task == "" {
					task = "Untitled conversation"
				}
				items = append(items, OverlayItem{
					ID:          id,
					Label:       task,
					Description: stringValue(row["provider"]) + "/" + stringValue(row["model"]),
					Meta:        stringValue(row["status"]) + " · " + shortTimestamp(stringValue(row["createdAt"])) + " · " + id,
				})
			}
			if len(items) == 0 {
				m.SetNotice("info", "No saved sessions", "Start a task and NEXUS will persist the conversation automatically.", "Continue typing")
				return
			}
			m.OpenDeck(title, "Type to filter · ↑↓ choose · Enter confirm · Esc back", action, items, true)
		}}
	}()
}

func shortTimestamp(value string) string {
	value = strings.TrimSpace(value)
	if parsed, err := time.Parse(time.RFC3339Nano, value); err == nil {
		return parsed.In(time.Local).Format("02 Jan 15:04")
	}
	if len(value) > 16 {
		return value[:16]
	}
	return value
}

func bridgeStateMeta(info protocol.BridgeInfo) string {
	parts := make([]string, 0, 3)
	if info.Active {
		parts = append(parts, "ACTIVE")
	}
	switch {
	case info.HandoffOnly:
		parts = append(parts, "HANDOFF")
	case !info.Installed:
		parts = append(parts, "MISSING")
	case info.Auth == "ready":
		parts = append(parts, "READY")
	case info.Auth == "login-required":
		parts = append(parts, "SIGN IN")
	default:
		parts = append(parts, "CHECK ACCOUNT")
	}
	if info.Version != "" {
		parts = append(parts, info.Version)
	}
	return strings.Join(parts, " · ")
}

func loadEngineSelector(ctx context.Context, client *protocol.Client, model *Model, results chan<- asyncResult) {
	model.OpenDeck("ENGINE  choose how NEXUS thinks", "Checking accounts and local runtimes… · Esc back", "select_engine", nil, false)
	model.Overlay.Loading = true
	go func() {
		callCtx, cancel := context.WithTimeout(ctx, 35*time.Second)
		defer cancel()
		bridges, activeBridge, bridgeErr := client.ListBridges(callCtx)
		providers, activeProvider, providerErr := client.ListProviders(callCtx)
		err := bridgeErr
		if err == nil {
			err = providerErr
		}
		results <- asyncResult{err: err, apply: func(m *Model) {
			bridgeByID := map[string]protocol.BridgeInfo{}
			for _, bridge := range bridges {
				bridgeByID[bridge.ID] = bridge
			}
			providerByID := map[string]protocol.ProviderInfo{}
			for _, provider := range providers {
				providerByID[provider.ID] = provider
			}

			items := make([]OverlayItem, 0, 8)
			for _, id := range []string{"codex", "claude"} {
				bridge, ok := bridgeByID[id]
				if !ok {
					continue
				}
				description := "official account"
				if id == "codex" {
					description = "ChatGPT account · official Codex CLI"
				} else if id == "claude" {
					description = "Anthropic account · official Claude Code CLI"
				}
				meta := bridgeStateMeta(bridge)
				if id == activeBridge {
					meta = strings.TrimSpace("ACTIVE · " + meta)
				}
				items = append(items, OverlayItem{
					ID: "bridge:" + id, Label: bridge.Name, Description: description, Meta: meta,
				})
			}

			ollama := providerByID["ollama"]
			localMeta := providerStateLabel(ollama.State)
			if activeBridge == "native" && activeProvider == "ollama" {
				localMeta = "ACTIVE · " + localMeta
			}
			items = append(items,
				OverlayItem{ID: "local:ollama", Label: "Local model", Description: "Ollama · models stay on this device", Meta: localMeta},
				OverlayItem{ID: "api:manage", Label: "API endpoint", Description: "OpenAI · Anthropic · Gemini · compatible APIs", Meta: "MANAGE"},
			)
			mockMeta := "READY"
			if activeBridge == "native" && activeProvider == "mock" {
				mockMeta = "ACTIVE"
			}
			items = append(items,
				OverlayItem{ID: "provider:mock", Label: "NEXUS mock", Description: "Offline diagnostics · no account or quota", Meta: mockMeta},
				OverlayItem{ID: "connections", Label: "Connections", Description: "Official accounts · MCP services · APIs", Meta: "TOOLS"},
				OverlayItem{ID: "advanced", Label: "Manage provider details", Description: "Keys · endpoints · models · tests", Meta: "ADVANCED"},
			)
			m.OpenDeck("ENGINE  choose how NEXUS thinks", "Enter use/sign in · t test · e details · Esc close", "select_engine", items, false)
		}}
	}()
}

func activateEngineBridge(ctx context.Context, client *protocol.Client, model *Model, bridgeID string, results chan<- asyncResult) {
	if model.Overlay != nil {
		model.Overlay.Loading = true
	}
	go func() {
		callCtx, cancel := context.WithTimeout(ctx, 30*time.Second)
		defer cancel()
		bridges, _, err := client.ListBridges(callCtx)
		var selected protocol.BridgeInfo
		for _, bridge := range bridges {
			if bridge.ID == bridgeID {
				selected = bridge
				break
			}
		}
		if err == nil && selected.ID == "" {
			err = fmt.Errorf("unknown agent: %s", bridgeID)
		}
		results <- asyncResult{err: err, apply: func(m *Model) {
			if !selected.Installed {
				m.CloseOverlay()
				m.SetNotice("warning", selected.Name+" is not installed", selected.Detail, "Install the official CLI, then open /provider")
				return
			}
			if selected.Auth != "ready" && bridgeHasAction(selected, "login") {
				requestBridgeAction(ctx, client, m, selected.ID, "login", results)
				return
			}
			selectBridge(ctx, client, m, selected.ID, results)
		}}
	}()
}

func selectProviderEngine(ctx context.Context, client *protocol.Client, model *Model, provider string, results chan<- asyncResult) {
	if model.Overlay != nil {
		model.Overlay.Loading = true
	}
	go func() {
		callCtx, cancel := context.WithTimeout(ctx, 15*time.Second)
		defer cancel()
		selectedProvider, selectedModel, err := client.SelectProvider(callCtx, model.SessionID, provider)
		results <- asyncResult{err: err, apply: func(m *Model) {
			m.Bridge, m.BridgeName = "native", "NEXUS Native"
			m.Provider, m.ProviderModel = selectedProvider, selectedModel
			m.CloseOverlay()
			m.SetNotice("success", "Engine active", selectedProvider+" · "+selectedModel, "Start typing")
		}}
	}()
}

func testAndSelectLocal(ctx context.Context, client *protocol.Client, model *Model, provider string, results chan<- asyncResult) {
	if model.Overlay != nil {
		model.Overlay.Loading = true
	}
	go func() {
		callCtx, cancel := context.WithTimeout(ctx, 50*time.Second)
		defer cancel()
		test, err := client.TestProvider(callCtx, provider)
		if err == nil && test.OK {
			var selectedProvider, selectedModel string
			selectedProvider, selectedModel, err = client.SelectProvider(callCtx, model.SessionID, provider)
			results <- asyncResult{err: err, apply: func(m *Model) {
				m.Bridge, m.BridgeName = "native", "NEXUS Native"
				m.Provider, m.ProviderModel = selectedProvider, selectedModel
				m.CloseOverlay()
				m.SetNotice("success", "Local model active", fmt.Sprintf("%s · %d model(s)", selectedModel, test.ModelCount), "No API key required")
			}}
			return
		}
		results <- asyncResult{err: err, apply: func(m *Model) {
			m.CloseOverlay()
			detail := test.Detail
			if strings.TrimSpace(detail) == "" {
				detail = "Ollama did not answer at 127.0.0.1:11434."
			}
			m.SetNotice("warning", "Local runtime is offline", detail, "Start Ollama, pull a model, then retry /provider")
		}}
	}()
}

func loadConnections(ctx context.Context, client *protocol.Client, model *Model, results chan<- asyncResult) {
	model.OpenDeck("CONNECTIONS", "Checking official accounts… · Esc back", "manage_connection", nil, false)
	model.Overlay.Loading = true
	go func() {
		callCtx, cancel := context.WithTimeout(ctx, 30*time.Second)
		defer cancel()
		bridges, _, err := client.ListBridges(callCtx)
		results <- asyncResult{err: err, apply: func(m *Model) {
			bridgeByID := map[string]protocol.BridgeInfo{}
			for _, bridge := range bridges {
				bridgeByID[bridge.ID] = bridge
			}
			items := make([]OverlayItem, 0, 7)
			for _, id := range []string{"codex", "claude"} {
				if bridge, ok := bridgeByID[id]; ok {
					items = append(items, OverlayItem{
						ID: id, Label: bridge.Name + " account",
						Description: "Sign in and status through the official CLI", Meta: bridgeStateMeta(bridge),
					})
				}
			}
			items = append(items,
				OverlayItem{ID: "codex_mcp", Label: "Codex MCP services", Description: "Open Codex to manage connected tools with its official auth", Meta: "OFFICIAL CLI"},
				OverlayItem{ID: "claude_mcp", Label: "Claude MCP services", Description: "Open Claude Code to manage connected tools with its official auth", Meta: "OFFICIAL CLI"},
				OverlayItem{ID: "providers", Label: "Provider and service APIs", Description: "Keys, custom endpoints, models, and connection tests", Meta: "LOCAL STORE"},
				OverlayItem{ID: "connector_policy", Label: "Other services", Description: "Speech, media, and Higgsfield connect only through published OAuth, MCP, CLI, or API", Meta: "VERIFIED FLOW"},
			)
			m.OpenDeck("CONNECTIONS", "Enter manage · Esc close", "manage_connection", items, false)
		}}
	}()
}

func loadBridgeHub(ctx context.Context, client *protocol.Client, model *Model, results chan<- asyncResult) {
	model.OpenDeck("AGENT HUB", "Loading installed agents… · Esc back", "bridge_loading", nil, true)
	model.Overlay.Loading = true
	go func() {
		callCtx, cancel := context.WithTimeout(ctx, 35*time.Second)
		defer cancel()
		rows, active, err := client.ListBridges(callCtx)
		results <- asyncResult{err: err, apply: func(m *Model) {
			items := make([]OverlayItem, 0, len(rows))
			for _, row := range rows {
				description := row.Detail
				if len(row.Capabilities) > 0 {
					description = strings.Join(row.Capabilities, " · ")
				}
				items = append(items, OverlayItem{ID: row.ID, Label: row.Name, Description: description, Meta: bridgeStateMeta(row)})
				if row.ID == active {
					m.Bridge, m.BridgeName = row.ID, row.Name
				}
			}
			m.OpenDeck("AGENT HUB", "Type to filter · ↑↓ choose · Enter manage · Esc back", "bridge_menu:", items, true)
		}}
	}()
}

func bridgeHasAction(info protocol.BridgeInfo, action string) bool {
	for _, candidate := range info.Actions {
		if candidate == action {
			return true
		}
	}
	return false
}

func loadBridgeActions(ctx context.Context, client *protocol.Client, model *Model, bridgeID string, results chan<- asyncResult) {
	bridgeID = strings.ToLower(strings.TrimSpace(bridgeID))
	if bridgeID == "" {
		bridgeID = "native"
	}
	model.OpenDeck("AGENT", "Refreshing official status… · Esc back", "bridge_loading", nil, false)
	model.Overlay.Loading = true
	go func() {
		callCtx, cancel := context.WithTimeout(ctx, 25*time.Second)
		defer cancel()
		rows, _, err := client.ListBridges(callCtx)
		var selected protocol.BridgeInfo
		for _, row := range rows {
			if row.ID == bridgeID {
				selected = row
				break
			}
		}
		if err == nil && selected.ID == "" {
			err = fmt.Errorf("unknown agent: %s", bridgeID)
		}
		results <- asyncResult{err: err, apply: func(m *Model) {
			items := make([]OverlayItem, 0, 7)
			if selected.HandoffOnly {
				items = append(items, OverlayItem{ID: "open", Label: "Open official handoff", Description: selected.Detail, Meta: "BROWSER"})
			} else {
				useMeta := ""
				if selected.Active {
					useMeta = "ACTIVE"
				}
				if selected.ID == "native" || selected.Installed {
					items = append(items, OverlayItem{ID: "use", Label: "Use as preferred agent", Description: "Future tasks route through " + selected.Name, Meta: useMeta})
				}
				if selected.ID != "native" && selected.Installed {
					if bridgeHasAction(selected, "login") {
						items = append(items, OverlayItem{ID: "login", Label: "Authorize in browser", Description: "Official CLI opens account selection and sign-in", Meta: strings.ToUpper(selected.Auth)})
					}
					if bridgeHasAction(selected, "login-device") {
						items = append(items, OverlayItem{ID: "login-device", Label: "Use device-code sign in", Description: "Reliable fallback for phones and remote terminals", Meta: "OFFICIAL"})
					}
					if bridgeHasAction(selected, "open") {
						items = append(items, OverlayItem{ID: "open", Label: "Open native interface", Description: "Temporarily hand terminal control to " + selected.Name, Meta: "OFFICIAL CLI"})
					}
					if bridgeHasAction(selected, "update") {
						items = append(items, OverlayItem{ID: "update", Label: "Check for updates", Description: "Runs the official updater", Meta: selected.Version})
					}
					if bridgeHasAction(selected, "logout") {
						items = append(items, OverlayItem{ID: "logout", Label: "Sign out", Description: "Runs the official logout flow", Meta: "ACCOUNT"})
					}
				}
			}
			items = append(items, OverlayItem{ID: "status", Label: "Refresh status", Description: selected.Detail, Meta: bridgeStateMeta(selected)})
			m.OpenDeck(strings.ToUpper(selected.Name), "↑↓ choose · Enter confirm · Esc back", "bridge_action:"+selected.ID, items, false)
		}}
	}()
}

func selectBridge(ctx context.Context, client *protocol.Client, model *Model, bridgeID string, results chan<- asyncResult) {
	go func() {
		callCtx, cancel := context.WithTimeout(ctx, 20*time.Second)
		defer cancel()
		state, err := client.SelectBridge(callCtx, bridgeID)
		results <- asyncResult{err: err, apply: func(m *Model) {
			m.Bridge, m.BridgeName = state.ID, state.Name
			m.CloseOverlay()
			m.SetNotice("success", "Preferred agent updated", state.Name+" will handle future tasks.", "/hub manages accounts and status")
		}}
	}()
}

func requestBridgeAction(ctx context.Context, client *protocol.Client, model *Model, bridgeID, action string, results chan<- asyncResult) {
	go func() {
		callCtx, cancel := context.WithTimeout(ctx, 20*time.Second)
		defer cancel()
		descriptor, err := client.BridgeAction(callCtx, bridgeID, action)
		results <- asyncResult{err: err, apply: func(m *Model) {
			switch descriptor.Mode {
			case "interactive", "capture", "web":
				m.PendingExternal = &descriptor
				m.Quit = true
			case "notice":
				m.CloseOverlay()
				m.SetNotice("info", descriptor.Label, descriptor.Detail, "Continue typing")
			case "missing":
				m.CloseOverlay()
				m.SetNotice("warning", descriptor.Label+" is not installed", descriptor.Detail, "Install the official CLI, then /hub")
			default:
				m.CloseOverlay()
				m.SetNotice("warning", "Action unavailable", descriptor.Detail, "/hub refreshes detected capabilities")
			}
		}}
	}()
}

func requestCodexSecurity(ctx context.Context, client *protocol.Client, model *Model, results chan<- asyncResult) {
	go func() {
		callCtx, cancel := context.WithTimeout(ctx, 15*time.Second)
		defer cancel()
		descriptor, err := client.CodexSecurity(callCtx)
		results <- asyncResult{err: err, apply: func(m *Model) {
			m.PendingExternal = &descriptor
			m.Quit = true
		}}
	}()
}

func loadProviders(ctx context.Context, client *protocol.Client, model *Model, connect bool, results chan<- asyncResult) {
	go func() {
		callCtx, cancel := context.WithTimeout(ctx, 20*time.Second)
		defer cancel()
		rows, _, err := client.ListProviders(callCtx)
		results <- asyncResult{err: err, apply: func(m *Model) {
			items := make([]OverlayItem, 0, len(rows))
			for _, row := range rows {
				label := valueOr(row.DisplayName, row.ID)
				state := providerStateLabel(row.State)
				if row.Active {
					state = "ACTIVE"
				}
				description := row.DefaultModel
				if row.BaseURL != "" {
					description += " · " + row.BaseURL
				}
				items = append(items, OverlayItem{ID: row.ID, Label: label, Description: strings.Trim(description, " ·"), Meta: state})
			}
			action := "select_provider"
			title := "CHOOSE PROVIDER"
			hint := "Type to search · ↑↓ choose · Enter activate · Esc back"
			if connect {
				action = "connect_provider"
				title = "CONNECT PROVIDER"
				hint = "↑↓ choose · Enter manage key · Esc back"
			}
			m.OpenDeck(title, hint, action, items, true)
		}}
	}()
}

func loadModels(ctx context.Context, client *protocol.Client, model *Model, results chan<- asyncResult) {
	loadModelsForProvider(ctx, client, model, model.Provider, results)
}

func loadModelsForProvider(ctx context.Context, client *protocol.Client, model *Model, provider string, results chan<- asyncResult) {
	go func() {
		callCtx, cancel := context.WithTimeout(ctx, 50*time.Second)
		defer cancel()
		rows, active, err := client.ListModels(callCtx, provider)
		results <- asyncResult{err: err, apply: func(m *Model) {
			items := make([]OverlayItem, 0, len(rows))
			for _, row := range rows {
				metaParts := make([]string, 0, 3)
				if row.ContextLength > 0 {
					metaParts = append(metaParts, fmt.Sprintf("%dk ctx", row.ContextLength/1000))
				}
				if row.Source != "" {
					metaParts = append(metaParts, strings.ToUpper(row.Source))
				}
				if row.ID == active || (provider == m.Provider && row.ID == m.ProviderModel) {
					metaParts = append(metaParts, "ACTIVE")
				}
				description := row.Description
				if description == "" && len(row.Capabilities) > 0 {
					description = strings.Join(row.Capabilities, " · ")
				}
				if description == "" {
					description = row.ID
				}
				items = append(items, OverlayItem{ID: row.ID, Label: row.Name, Description: description, Meta: strings.Join(metaParts, " · ")})
			}
			if len(items) == 0 {
				m.CloseOverlay()
				m.SetNotice("warning", "No models returned", provider+" did not return a model catalogue.", "/credentials to check endpoint and models path")
				return
			}
			m.OpenDeck("MODELS · "+strings.ToUpper(provider), "Type to filter · ↑↓ choose · Enter activate · Esc back", "select_model", items, true)
			m.Overlay.Provider = provider
		}}
	}()
}

func providerStateLabel(state string) string {
	switch strings.ToLower(strings.TrimSpace(state)) {
	case "ready":
		return "READY"
	case "active":
		return "ACTIVE"
	case "needs_key":
		return "NEEDS KEY"
	case "needs_endpoint":
		return "NEEDS ENDPOINT"
	case "failed":
		return "FAILED"
	case "quarantined":
		return "QUARANTINED"
	case "disabled":
		return "DISABLED"
	case "offline":
		return "OFFLINE"
	case "configured":
		return "CONFIGURED"
	default:
		if state == "" {
			return "NOT CONFIGURED"
		}
		return strings.ToUpper(strings.ReplaceAll(state, "_", " "))
	}
}

func openNewProviderProtocol(model *Model) {
	model.OpenDeck("NEXUS // PROVIDER CONTROL // NEW PROFILE", "↑↓ choose protocol · Enter continue · Esc back", "new_provider_protocol", []OverlayItem{
		{ID: "openai_compatible", Label: "OpenAI-compatible API", Description: "OpenAI, OpenRouter, Groq, Together, local gateways, and compatible servers", Meta: "STANDARD"},
		{ID: "anthropic", Label: "Anthropic Messages API", Description: "Native Anthropic message format and model catalogue", Meta: "NATIVE"},
		{ID: "gemini", Label: "Google Gemini API", Description: "Native Gemini model and streaming protocol", Meta: "NATIVE"},
		{ID: "local", Label: "Local model gateway", Description: "Ollama, LM Studio, or another trusted local endpoint", Meta: "LOCAL"},
	}, false)
}

func loadProviderManagers(ctx context.Context, client *protocol.Client, model *Model, results chan<- asyncResult) {
	model.OpenDeck("NEXUS // PROVIDER CONTROL", "Loading verified routes… · Esc back", "manage_provider", nil, true)
	model.Overlay.Loading = true
	go func() {
		callCtx, cancel := context.WithTimeout(ctx, 20*time.Second)
		defer cancel()
		rows, _, err := client.ListProviders(callCtx)
		results <- asyncResult{err: err, apply: func(m *Model) {
			items := []OverlayItem{
				{ID: "__add__", Label: "+ Add provider", Description: "Guided protocol, endpoint, credential, model, test, and activation flow", Meta: "CONTROLLED SETUP"},
				{ID: "__offline__", Label: "NEXUS Mock", Description: "Safe offline diagnostic route with no API key or quota", Meta: activeMeta(m.Provider == "mock")},
			}
			for _, row := range rows {
				if row.ID == "mock" {
					continue
				}
				label := row.DisplayName
				if label == "" {
					label = row.ID
				}
				description := row.DefaultModel
				if row.BaseURL != "" {
					description += " · " + row.BaseURL
				}
				state := providerStateLabel(row.State)
				if row.Active {
					state = "ACTIVE"
				}
				kind := strings.ToUpper(strings.ReplaceAll(row.Type, "_", " "))
				if row.Custom {
					kind += " · CUSTOM"
				}
				meta := state
				if kind != "" {
					meta += " · " + kind
				}
				items = append(items, OverlayItem{ID: row.ID, Label: label, Description: strings.Trim(strings.TrimSpace(description), " ·"), Meta: meta})
			}
			m.OpenDeck("NEXUS // PROVIDER CONTROL", "Type to search · ↑↓ inspect · Enter manage · Esc close", "manage_provider", items, true)
		}}
	}()
}

func loadProviderSettings(ctx context.Context, client *protocol.Client, model *Model, provider string, results chan<- asyncResult) {
	model.OpenDeck("NEXUS // PROVIDER CONTROL // PROFILE", "Loading route state… · Esc back", "provider_settings", nil, false)
	model.Overlay.Provider = provider
	model.Overlay.Loading = true
	go func() {
		callCtx, cancel := context.WithTimeout(ctx, 20*time.Second)
		defer cancel()
		settings, err := client.ProviderSettings(callCtx, provider)
		results <- asyncResult{err: err, apply: func(m *Model) {
			state := "CONFIGURED"
			if settings.Quarantined {
				state = "QUARANTINED"
			} else if settings.Active {
				state = "ACTIVE"
			} else if !settings.Connected && settings.Type != "local" {
				state = "NEEDS KEY"
			}
			readiness := "Complete endpoint, credential, model, test, then activate"
			if settings.Quarantined && settings.QuarantineReason != "" {
				readiness = settings.QuarantineReason
			}
			items := []OverlayItem{
				{ID: "overview", Label: "Route status", Description: readiness, Meta: state},
				{ID: "endpoint", Label: "1 · API endpoint", Description: valueOr(settings.BaseURL, "not set"), Meta: map[bool]string{true: "EDITABLE", false: "BUILT-IN"}[settings.EndpointEditable]},
				{ID: "credential", Label: "2 · API credential", Description: "Restricted local credential store; tested before save", Meta: activeMeta(settings.CredentialSaved)},
				{ID: "model", Label: "3 · Model", Description: settings.DefaultModel, Meta: "LIVE CATALOGUE"},
				{ID: "test", Label: "4 · Test route", Description: "Validate endpoint, authentication, and live model catalogue", Meta: state},
				{ID: "activate", Label: "5 · Activate route", Description: "Activation is blocked until the live connection gate passes", Meta: activeMeta(settings.Active)},
				{ID: "display_name", Label: "Display name", Description: valueOr(settings.DisplayName, provider), Meta: settings.DisplayName},
			}
			if settings.EndpointEditable {
				items = append(items,
					OverlayItem{ID: "models_path", Label: "Models path", Description: valueOr(settings.ModelsPath, "/models"), Meta: settings.ModelsPath},
					OverlayItem{ID: "chat_path", Label: "Chat path", Description: valueOr(settings.ChatPath, "/chat/completions"), Meta: settings.ChatPath},
					OverlayItem{ID: "timeout", Label: "Request timeout", Description: fmt.Sprintf("%d seconds", settings.TimeoutSeconds), Meta: strconv.Itoa(settings.TimeoutSeconds)},
					OverlayItem{ID: "headers", Label: "Custom headers", Description: fmt.Sprintf("%d non-secret header(s)", len(settings.Headers)), Meta: formatProviderHeaders(settings.Headers)},
					OverlayItem{ID: "auth_header", Label: "Authentication header", Description: valueOr(settings.AuthHeader, "Authorization"), Meta: settings.AuthHeader},
					OverlayItem{ID: "auth_prefix", Label: "Authentication prefix", Description: valueOr(settings.AuthPrefix, "none"), Meta: settings.AuthPrefix},
					OverlayItem{ID: "tls", Label: "Verify TLS certificates", Description: "Disable only for trusted local development gateways", Meta: map[bool]string{true: "ON", false: "OFF"}[settings.VerifySSL]},
				)
			}
			items = append(items,
				OverlayItem{ID: "organization", Label: "Organisation ID", Description: valueOr(settings.Organization, "not set"), Meta: settings.Organization},
				OverlayItem{ID: "project", Label: "Project ID", Description: valueOr(settings.Project, "not set"), Meta: settings.Project},
			)
			if settings.CredentialSaved {
				items = append(items, OverlayItem{ID: "disconnect", Label: "Remove saved key", Description: "Environment credentials are not changed", Meta: ""})
			}
			if settings.Custom {
				if settings.Quarantined {
					items = append(items, OverlayItem{ID: "restore", Label: "Restore quarantined profile", Description: "Re-enable editing and testing; activation still requires a passed test", Meta: "SAFE RECOVERY"})
				} else {
					items = append(items, OverlayItem{ID: "quarantine", Label: "Quarantine profile", Description: "Disable this route and fall back to NEXUS Mock", Meta: "SAFE DISABLE"})
				}
				items = append(items, OverlayItem{ID: "delete", Label: "Delete custom profile", Description: "Remove this profile and its saved key from NEXUS", Meta: "CUSTOM ONLY"})
			}
			items = append(items, OverlayItem{ID: "back", Label: "Back to providers", Description: "Return to Provider Studio", Meta: ""})
			m.OpenDeck("NEXUS // PROVIDER CONTROL // "+strings.ToUpper(valueOr(settings.DisplayName, provider)), "↑↓ choose · Enter manage · Esc back", "provider_settings", items, true)
			m.Overlay.Provider = provider
		}}
	}()
}

func valueOr(value, fallback string) string {
	if strings.TrimSpace(value) == "" {
		return fallback
	}
	return value
}

func startAgentCommand(
	ctx context.Context,
	client *protocol.Client,
	model *Model,
	command string,
	argument string,
	agent string,
	submissions chan<- submitResult,
) {
	if strings.TrimSpace(argument) == "" {
		model.SetComposer(command + " ")
		return
	}
	if model.Busy {
		model.QueueSubmission(SubmissionInfo{Text: argument, Mode: strings.TrimPrefix(command, "/"), Agent: agent}, command+" "+argument)
		return
	}
	model.Agent = agent
	model.AddTaskUser(command, argument)
	model.Phase = "CONTEXT"
	go func() {
		callCtx, cancel := context.WithTimeout(ctx, 20*time.Second)
		defer cancel()
		taskID, err := client.SubmitAgent(callCtx, model.SessionID, argument, model.Provider, model.ProviderModel, agent)
		submissions <- submitResult{taskID: taskID, err: err}
	}()
}

func runToolCommand(
	ctx context.Context,
	client *protocol.Client,
	model *Model,
	toolName string,
	arguments map[string]any,
	label string,
	results chan<- asyncResult,
) {
	runToolCommandApproved(ctx, client, model, toolName, arguments, label, false, results)
}

func runToolCommandApproved(
	ctx context.Context,
	client *protocol.Client,
	model *Model,
	toolName string,
	arguments map[string]any,
	label string,
	approved bool,
	results chan<- asyncResult,
) {
	model.Phase = "TOOL"
	model.AddActivity("TOOL", toolName, "QUEUED", label, "")
	go func() {
		callCtx, cancel := context.WithTimeout(ctx, 150*time.Second)
		defer cancel()
		result, err := client.ExecuteTool(callCtx, toolName, arguments, approved)
		results <- asyncResult{err: err, apply: func(m *Model) {
			m.Phase = "READY"
			ok, _ := result["ok"].(bool)
			status := "DONE"
			if !ok {
				status = "FAILED"
			}
			output := stringValue(result["output"])
			m.AddActivity("TOOL", toolName, status, truncatePlain(output, 100), "")
			if ok {
				m.AddSystem(label, output)
			} else {
				m.AddError(label, output)
			}
		}}
	}()
}

func retryLastSubmission(
	ctx context.Context,
	client *protocol.Client,
	model *Model,
	submissions chan<- submitResult,
) {
	last := model.LastSubmit
	if strings.TrimSpace(last.Text) == "" {
		model.AddSystem("RETRY", "No submitted task is available to retry.")
		return
	}
	if model.Busy {
		model.AddSystem("RETRY", "Cancel the active task before retrying.")
		return
	}
	model.LastFailure = nil
	model.SetPhase("CONTEXT")
	if last.Mode == "auto" {
		model.AddUser(last.Text)
		model.LastSubmit = last
		go func() {
			callCtx, cancel := context.WithTimeout(ctx, 20*time.Second)
			defer cancel()
			taskID, err := client.SubmitTurn(callCtx, model.SessionID, last.Text, model.Provider, model.ProviderModel)
			submissions <- submitResult{taskID: taskID, err: err}
		}()
		return
	}
	if last.Mode == "plan" {
		model.AddTaskUser("/plan", last.Text)
		model.LastSubmit = last
		go func() {
			callCtx, cancel := context.WithTimeout(ctx, 20*time.Second)
			defer cancel()
			taskID, err := client.SubmitPlan(callCtx, model.SessionID, last.Text, model.Provider, model.ProviderModel)
			submissions <- submitResult{taskID: taskID, err: err}
		}()
		return
	}
	agent := last.Agent
	if agent == "" {
		agent = "orchestrator"
	}
	model.Agent = agent
	model.AddTaskUser("/retry", last.Text)
	model.LastSubmit = last
	go func() {
		callCtx, cancel := context.WithTimeout(ctx, 20*time.Second)
		defer cancel()
		taskID, err := client.SubmitAgent(callCtx, model.SessionID, last.Text, model.Provider, model.ProviderModel, agent)
		submissions <- submitResult{taskID: taskID, err: err}
	}()
}

func activeMeta(active bool) string {
	if active {
		return "ACTIVE"
	}
	return ""
}

func defaultArgument(argument, fallback string) string {
	if strings.TrimSpace(argument) == "" {
		return fallback
	}
	return argument
}

func splitCommand(text string) (string, string) {
	name, rest, found := strings.Cut(strings.TrimSpace(text), " ")
	if !found {
		return strings.ToLower(name), ""
	}
	return strings.ToLower(name), strings.TrimSpace(rest)
}

func formatMap(values map[string]any) string {
	if len(values) == 0 {
		return "No data."
	}
	keys := make([]string, 0, len(values))
	for key := range values {
		keys = append(keys, key)
	}
	sort.Strings(keys)
	var builder strings.Builder
	for _, key := range keys {
		builder.WriteString(fmt.Sprintf("%-20s %v\n", key, values[key]))
	}
	return strings.TrimRight(builder.String(), "\n")
}

func stringValue(value any) string {
	if value == nil {
		return ""
	}
	return fmt.Sprint(value)
}

func formatHealth(values map[string]any) string {
	status := strings.ToUpper(stringValue(values["status"]))
	summary, _ := values["summary"].(map[string]any)
	var builder strings.Builder
	builder.WriteString(fmt.Sprintf("STATUS   %s\nPASS     %v\nWARNINGS %v\nFAILURES %v", status, summary["pass"], summary["warning"], summary["fail"]))
	checks, _ := values["checks"].([]any)
	for _, raw := range checks {
		check, _ := raw.(map[string]any)
		checkStatus := strings.ToUpper(stringValue(check["status"]))
		if checkStatus == "PASS" {
			continue
		}
		builder.WriteString(fmt.Sprintf("\n\n%s  %s\n%s", checkStatus, stringValue(check["label"]), stringValue(check["detail"])))
		if repair := strings.TrimSpace(stringValue(check["repair"])); repair != "" {
			builder.WriteString("\nFIX  " + repair)
		}
	}
	return builder.String()
}

func formatRepair(values map[string]any) string {
	var builder strings.Builder
	builder.WriteString("STATUS  " + strings.ToUpper(stringValue(values["status"])))
	actions, _ := values["actions"].([]any)
	for _, raw := range actions {
		action, _ := raw.(map[string]any)
		builder.WriteString(fmt.Sprintf("\n%s  %s", stringValue(action["status"]), stringValue(action["action"])))
	}
	return builder.String()
}

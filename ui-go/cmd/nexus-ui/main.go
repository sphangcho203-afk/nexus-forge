package main

import (
	"context"
	"encoding/json"
	"flag"
	"fmt"
	"os"
	"os/exec"
	"os/signal"
	"path/filepath"
	"strings"
	"syscall"
	"time"

	"nexus.local/forge/ui/internal/protocol"
	"nexus.local/forge/ui/internal/ui"
)

const version = protocol.ReleaseVersion

func bootStep(id, label, detail, status string, started time.Time) ui.BootStep {
	return ui.BootStep{
		ID: id, Label: label, Detail: detail, Status: status, Duration: time.Since(started),
	}
}

func main() {
	showVersion := flag.Bool("version", false, "show version")
	protocolSmoke := flag.Bool("protocol-smoke", false, "run the core streaming vertical slice without a TUI")
	workspace := flag.String("workspace", "", "workspace path")
	flag.Parse()
	if *showVersion {
		fmt.Println(version)
		return
	}
	if *workspace == "" {
		*workspace, _ = os.Getwd()
	}
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()
	signals := make(chan os.Signal, 2)
	signal.Notify(signals, os.Interrupt, syscall.SIGTERM, syscall.SIGQUIT)
	defer signal.Stop(signals)
	go func() {
		select {
		case <-signals:
			cancel()
		case <-ctx.Done():
		}
	}()
	bootSteps := make([]ui.BootStep, 0, 8)

	logPath := filepath.Join(os.TempDir(), "nexus-core.log")
	stageStarted := time.Now()
	client, err := protocol.Start(ctx, protocol.StartOptions{Workspace: *workspace, LogPath: logPath})
	if err != nil {
		fatal(err)
	}
	bootSteps = append(bootSteps, bootStep("CORE", "Core process", "python runtime linked", "READY", stageStarted))

	stageStarted = time.Now()
	initCtx, initCancel := context.WithTimeout(ctx, 5*time.Second)
	initResult, err := client.Initialize(initCtx)
	initCancel()
	if err != nil {
		fatal(err)
	}
	if err := validateComponentIntegrity(initResult); err != nil {
		fatal(err)
	}
	protocolVersion := protocol.ProtocolVersion
	if value, ok := initResult["protocolVersion"].(string); ok && value != "" {
		protocolVersion = value
	}
	bootSteps = append(bootSteps, bootStep("RPC", "Protocol handshake", "JSON-RPC "+protocolVersion+" negotiated", "READY", stageStarted))
	startupWarnings := []string{}
	if values, ok := initResult["warnings"].([]any); ok {
		for _, value := range values {
			if text, ok := value.(string); ok && text != "" {
				startupWarnings = append(startupWarnings, text)
			}
		}
	}
	if len(startupWarnings) > 0 {
		bootSteps = append(bootSteps, bootStep("CONFIG", "Configuration recovery", startupWarnings[0], "WARN", stageStarted))
	}

	provider := os.Getenv("NEXUS_PROVIDER")
	modelName := os.Getenv("NEXUS_MODEL")
	stageStarted = time.Now()
	defaultsCtx, defaultsCancel := context.WithTimeout(ctx, 5*time.Second)
	defaults, defaultsErr := client.Status(defaultsCtx, "")
	if defaultsErr == nil {
		if provider == "" {
			provider, _ = defaults["provider"].(string)
		}
		if modelName == "" {
			modelName, _ = defaults["model"].(string)
		}
	}
	defaultsCancel()
	if provider == "" {
		provider = "mock"
	}
	if modelName == "" {
		modelName = "nexus-mock"
	}
	routeStatus := "READY"
	routeDetail := provider + "/" + modelName
	if defaultsErr != nil {
		routeStatus = "WARN"
		routeDetail += " · defaults unavailable"
	}
	bootSteps = append(bootSteps, bootStep("ROUTE", "Provider route", routeDetail, routeStatus, stageStarted))

	stageStarted = time.Now()
	sessionCtx, sessionCancel := context.WithTimeout(ctx, 5*time.Second)
	sessionID, err := client.CreateSession(sessionCtx, provider, modelName)
	sessionCancel()
	if err != nil {
		fatal(err)
	}
	bootSteps = append(bootSteps, bootStep("SESSION", "Session ledger", "session "+shortID(sessionID)+" opened", "READY", stageStarted))

	if *protocolSmoke {
		if err := runSmoke(ctx, client, sessionID, provider, modelName); err != nil {
			fatal(err)
		}
		return
	}

	stageStarted = time.Now()
	commandsCtx, commandsCancel := context.WithTimeout(ctx, 5*time.Second)
	commands, commandsErr := client.ListCommands(commandsCtx)
	commandsCancel()
	commandStatus := "READY"
	commandDetail := fmt.Sprintf("%d handlers loaded", len(commands))
	if commandsErr != nil {
		commands = nil
		commandStatus = "WARN"
		commandDetail = "fallback catalogue loaded"
	} else if err := ui.ValidateCommandSpecs(commands); err != nil {
		fatal(err)
	}
	bootSteps = append(bootSteps, bootStep("COMMAND", "Command registry", commandDetail, commandStatus, stageStarted))

	stageStarted = time.Now()
	app := ui.NewModel(*workspace, provider, modelName, commands)
	workspaceDetail := fmt.Sprintf("%s · %d files", app.WorkspaceKind, app.FileCount)
	if app.GitBranch != "" {
		workspaceDetail += " · " + app.GitBranch
	}
	bootSteps = append(bootSteps, bootStep("WORKSPACE", "Workspace mount", workspaceDetail, "READY", stageStarted))

	ui.LoadPreferences(app)
	app.SessionID = sessionID
	stageStarted = time.Now()
	statusCtx, statusCancel := context.WithTimeout(ctx, 5*time.Second)
	status, statusErr := client.Status(statusCtx, sessionID)
	providerConnected := provider == "mock"
	providerSetupDetail := ""
	activeBridge := "native"
	activeBridgeName := "NEXUS Native"
	activeBridgeAuth := "ready"
	if statusErr == nil {
		if selectedProvider, ok := status["provider"].(string); ok && selectedProvider != "" {
			app.Provider = selectedProvider
		}
		if selectedModel, ok := status["model"].(string); ok && selectedModel != "" {
			app.ProviderModel = selectedModel
		}
		if permission, ok := status["permissionMode"].(string); ok && permission != "" {
			app.Permission = permission
		}
		if count, ok := status["toolCount"].(float64); ok {
			app.ToolCount = int(count)
		}
		if count, ok := status["agentCount"].(float64); ok {
			app.AgentCount = int(count)
		}
		if connected, ok := status["providerConnected"].(bool); ok {
			providerConnected = connected
		}
		if detail, ok := status["providerError"].(string); ok {
			providerSetupDetail = detail
		}
		if bridge, ok := status["activeBridge"].(string); ok && bridge != "" {
			activeBridge = bridge
		}
	}
	statusCancel()
	if activeBridge != "native" {
		bridgeCtx, bridgeCancel := context.WithTimeout(ctx, 15*time.Second)
		bridges, _, bridgeErr := client.ListBridges(bridgeCtx)
		bridgeCancel()
		if bridgeErr == nil {
			for _, bridge := range bridges {
				if bridge.ID == activeBridge {
					activeBridgeName = bridge.Name
					activeBridgeAuth = bridge.Auth
					break
				}
			}
		}
	}
	app.Bridge, app.BridgeName = activeBridge, activeBridgeName
	systemStatus := "READY"
	systemDetail := fmt.Sprintf("%d tools · %d agents · %s mode", app.ToolCount, app.AgentCount, app.Permission)
	if statusErr != nil {
		systemStatus = "WARN"
		systemDetail = "runtime status partially unavailable"
	} else if activeBridge == "native" && !providerConnected {
		systemStatus = "WARN"
		systemDetail = "provider credential required · /connect"
	}
	bootSteps = append(bootSteps, bootStep("SYSTEM", "Capability map", systemDetail, systemStatus, stageStarted))
	agentStatus := "READY"
	agentDetail := activeBridgeName
	if activeBridge != "native" && activeBridgeAuth != "ready" {
		agentStatus = "WARN"
		agentDetail += " · account status " + activeBridgeAuth + " · /hub"
	}
	bootSteps = append(bootSteps, bootStep("AGENT", "Preferred agent", agentDetail, agentStatus, stageStarted))
	app.SetBootTrace(time.Now(), bootSteps)
	if len(startupWarnings) > 0 {
		app.SetNotice("warning", "Configuration recovered", startupWarnings[0], "/health shows the recovery state")
	}
	if activeBridge == "native" && !providerConnected {
		detail := "The selected provider is not connected."
		if providerSetupDetail != "" {
			detail += " " + providerSetupDetail
		}
		app.SetNotice("warning", "Connect a provider", detail, "/connect or /provider mock")
	} else if activeBridge != "native" && activeBridgeAuth != "ready" {
		app.SetNotice("warning", "Agent account needs attention", activeBridgeName+" is selected but its official CLI is not confirmed ready.", "/hub opens account and status controls")
	}
	setupCtx, setupCancel := context.WithTimeout(ctx, 5*time.Second)
	setupState, setupErr := client.SetupStatus(setupCtx)
	setupCancel()
	if setupErr != nil {
		app.SetNotice("warning", "Setup status unavailable", "NEXUS started without modifying setup state: "+setupErr.Error(), "/setup opens the guided flow")
	} else {
		app.AgreementLines = append([]string(nil), setupState.AgreementLines...)
		app.SetupComplete = setupState.Current
		if !setupState.Current {
			app.OpenOnboardingWelcome()
		}
	}
	action, runErr := ui.Run(ctx, client, app)
	if runErr != nil && runErr != context.Canceled {
		fatal(runErr)
	}
	if action != nil {
		if err := runExternalAction(action); err != nil {
			fmt.Fprintf(os.Stderr, "\nNEXUS handoff returned an error: %v\n", err)
			time.Sleep(900 * time.Millisecond)
		}
		if err := restartSelf(); err != nil {
			fatal(err)
		}
	}
}

func runExternalAction(action *protocol.BridgeAction) error {
	if action == nil {
		return nil
	}
	fmt.Printf("\nNEXUS // %s\n", action.Label)
	if action.Detail != "" {
		fmt.Println(action.Detail)
	}
	switch action.Mode {
	case "web":
		if action.URL == "" {
			return fmt.Errorf("official handoff URL is missing")
		}
		if err := openExternalURL(action.URL); err != nil {
			fmt.Println("Open this official page:", action.URL)
			return err
		}
		return nil
	case "interactive", "capture":
		if len(action.Argv) == 0 {
			return fmt.Errorf("official CLI command is unavailable")
		}
		cmd := exec.Command(action.Argv[0], action.Argv[1:]...)
		if action.Cwd != "" {
			cmd.Dir = action.Cwd
		}
		cmd.Stdin, cmd.Stdout, cmd.Stderr = os.Stdin, os.Stdout, os.Stderr
		cmd.Env = os.Environ()
		return cmd.Run()
	case "notice", "missing", "unsupported":
		return nil
	default:
		return fmt.Errorf("unsupported handoff mode: %s", action.Mode)
	}
}

func runSmoke(ctx context.Context, client *protocol.Client, sessionID, provider, model string) error {
	submitCtx, cancel := context.WithTimeout(ctx, 5*time.Second)
	taskID, err := client.Submit(submitCtx, sessionID, "Reply with exactly: NEXUS FORGE ONLINE", provider, model)
	cancel()
	if err != nil {
		return err
	}
	deadline := time.NewTimer(8 * time.Second)
	defer deadline.Stop()
	var streamed string
	for {
		select {
		case event, ok := <-client.Events():
			if !ok {
				return fmt.Errorf("event stream closed before completion")
			}
			encoded, _ := json.Marshal(event)
			fmt.Println(string(encoded))
			if event.TaskID == taskID && event.Type == "model.delta" {
				if text, ok := event.Data["text"].(string); ok {
					streamed += text
				}
			}
			if event.TaskID == taskID && event.Type == "task.completed" {
				sideCtx, sideCancel := context.WithTimeout(ctx, 5*time.Second)
				side, sideErr := client.AskSideQuestion(
					sideCtx,
					sessionID,
					"What did the latest request ask for?",
					provider,
					model,
				)
				sideCancel()
				if sideErr != nil {
					return fmt.Errorf("side-question smoke failed: %w", sideErr)
				}
				if !side.Ephemeral || strings.TrimSpace(side.Answer) == "" {
					return fmt.Errorf("side-question smoke returned an invalid ephemeral response")
				}
				shutdownCtx, shutdownCancel := context.WithTimeout(context.Background(), 2*time.Second)
				_ = client.Shutdown(shutdownCtx)
				shutdownCancel()
				fmt.Printf("STREAMED=%s\n", streamed)
				fmt.Printf("SIDE=%s\n", side.Answer)
				return nil
			}
		case err := <-client.Errors():
			return err
		case <-deadline.C:
			return fmt.Errorf("protocol smoke timed out")
		}
	}
}

func validateComponentIntegrity(result map[string]any) error {
	server, _ := result["server"].(map[string]any)
	serverVersion, _ := server["version"].(string)
	protocolVersion, _ := result["protocolVersion"].(string)
	commandSchema, _ := result["commandSchema"].(string)
	componentContract, _ := result["componentContract"].(string)
	integrity, _ := result["componentIntegrity"].(string)

	problems := make([]string, 0, 5)
	if serverVersion != protocol.ReleaseVersion {
		problems = append(problems, fmt.Sprintf("core=%q ui=%q", serverVersion, protocol.ReleaseVersion))
	}
	if protocolVersion != protocol.ProtocolVersion {
		problems = append(problems, fmt.Sprintf("protocol core=%q ui=%q", protocolVersion, protocol.ProtocolVersion))
	}
	if commandSchema != protocol.CommandSchema {
		problems = append(problems, "command catalogue differs")
	}
	if componentContract != protocol.ComponentContract {
		problems = append(problems, "component contract differs")
	}
	if integrity != "verified" {
		problems = append(problems, "core did not verify component integrity")
	}
	if len(problems) > 0 {
		return fmt.Errorf("NEXUS component mismatch (%s). Reinstall one complete release archive; mixed core/UI versions are blocked", strings.Join(problems, "; "))
	}
	return nil
}

func shortID(value string) string {
	if len(value) <= 10 {
		return value
	}
	return value[:10]
}

func envOr(name, fallback string) string {
	if value := os.Getenv(name); value != "" {
		return value
	}
	return fallback
}

func fatal(err error) {
	fmt.Fprintln(os.Stderr, "NEXUS could not start:", err)
	fmt.Fprintln(os.Stderr, "Run `nexus health` for diagnostics. Core log:", filepath.Join(os.TempDir(), "nexus-core.log"))
	os.Exit(1)
}

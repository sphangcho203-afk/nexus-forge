package protocol

import (
	"bufio"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"strconv"
	"sync"
	"sync/atomic"
	"time"
)

const (
	ProtocolVersion   = "1.2"
	ReleaseVersion    = "0.5.0-alpha.34"
	CommandSchema     = "6f9d22f7c7d6ff576dd2c77b28c84bbaee07dfe5e56558a60279e72a70bd32da"
	ComponentContract = "nexus-component-contract-v11"
)

type Event struct {
	EventID   string         `json:"event_id"`
	Type      string         `json:"type"`
	SessionID string         `json:"session_id"`
	TaskID    string         `json:"task_id"`
	Timestamp string         `json:"timestamp"`
	Data      map[string]any `json:"data"`
}

type RPCError struct {
	Code    int            `json:"code"`
	Message string         `json:"message"`
	Data    map[string]any `json:"data,omitempty"`
}

func (e *RPCError) Error() string {
	if detail, ok := e.Data["detail"].(string); ok && detail != "" {
		return fmt.Sprintf("%s: %s", e.Message, detail)
	}
	return e.Message
}

type responseEnvelope struct {
	JSONRPC string          `json:"jsonrpc"`
	ID      json.RawMessage `json:"id,omitempty"`
	Method  string          `json:"method,omitempty"`
	Params  json.RawMessage `json:"params,omitempty"`
	Result  json.RawMessage `json:"result,omitempty"`
	Error   *RPCError       `json:"error,omitempty"`
}

type requestEnvelope struct {
	JSONRPC string `json:"jsonrpc"`
	ID      uint64 `json:"id"`
	Method  string `json:"method"`
	Params  any    `json:"params,omitempty"`
}

type callResult struct {
	result json.RawMessage
	err    error
}

type Client struct {
	cmd        *exec.Cmd
	stdin      io.WriteCloser
	writeMu    sync.Mutex
	pendingMu  sync.Mutex
	pending    map[uint64]chan callResult
	events     chan Event
	errors     chan error
	done       chan struct{}
	doneOnce   sync.Once
	eventsOnce sync.Once
	stdinOnce  sync.Once
	nextID     atomic.Uint64
}

type StartOptions struct {
	Workspace string
	Python    string
	Module    string
	LogPath   string
}

func Start(ctx context.Context, options StartOptions) (*Client, error) {
	python := options.Python
	if python == "" {
		python = os.Getenv("NEXUS_CORE_PYTHON")
	}
	if python == "" {
		python = "python3"
	}
	module := options.Module
	if module == "" {
		module = os.Getenv("NEXUS_CORE_MODULE")
	}
	if module == "" {
		module = "nexus.core_rpc"
	}
	workspace := options.Workspace
	if workspace == "" {
		workspace, _ = os.Getwd()
	}

	cmd := exec.CommandContext(ctx, python, "-m", module, "--workspace", workspace)
	stdin, err := cmd.StdinPipe()
	if err != nil {
		return nil, fmt.Errorf("create core stdin: %w", err)
	}
	stdout, err := cmd.StdoutPipe()
	if err != nil {
		return nil, fmt.Errorf("create core stdout: %w", err)
	}
	if options.LogPath != "" {
		if err := os.MkdirAll(filepath.Dir(options.LogPath), 0o700); err != nil {
			return nil, fmt.Errorf("create log directory: %w", err)
		}
		logFile, err := os.OpenFile(options.LogPath, os.O_CREATE|os.O_APPEND|os.O_WRONLY, 0o600)
		if err != nil {
			return nil, fmt.Errorf("open core log: %w", err)
		}
		cmd.Stderr = logFile
	} else {
		cmd.Stderr = os.Stderr
	}
	if err := cmd.Start(); err != nil {
		return nil, fmt.Errorf("start nexus core: %w", err)
	}

	client := &Client{
		cmd:     cmd,
		stdin:   stdin,
		pending: make(map[uint64]chan callResult),
		events:  make(chan Event, 256),
		errors:  make(chan error, 8),
		done:    make(chan struct{}),
	}
	go client.readLoop(stdout)
	go client.waitLoop()
	go func() {
		select {
		case <-ctx.Done():
			client.closeStdin()
			select {
			case <-client.done:
			case <-time.After(750 * time.Millisecond):
				if client.cmd.Process != nil {
					_ = client.cmd.Process.Kill()
				}
			}
		case <-client.done:
		}
	}()
	return client, nil
}

func (c *Client) Events() <-chan Event  { return c.events }
func (c *Client) Errors() <-chan error  { return c.errors }
func (c *Client) Done() <-chan struct{} { return c.done }

func (c *Client) Call(ctx context.Context, method string, params any, out any) error {
	select {
	case <-c.done:
		return errors.New("nexus core stopped")
	default:
	}
	id := c.nextID.Add(1)
	responseCh := make(chan callResult, 1)
	c.pendingMu.Lock()
	c.pending[id] = responseCh
	c.pendingMu.Unlock()

	payload := requestEnvelope{JSONRPC: "2.0", ID: id, Method: method, Params: params}
	encoded, err := json.Marshal(payload)
	if err != nil {
		c.removePending(id)
		return fmt.Errorf("encode %s request: %w", method, err)
	}
	c.writeMu.Lock()
	select {
	case <-c.done:
		c.writeMu.Unlock()
		c.removePending(id)
		return errors.New("nexus core stopped")
	default:
	}
	_, writeErr := c.stdin.Write(append(encoded, '\n'))
	c.writeMu.Unlock()
	if writeErr != nil {
		c.removePending(id)
		return fmt.Errorf("send %s request: %w", method, writeErr)
	}

	select {
	case result := <-responseCh:
		if result.err != nil {
			return result.err
		}
		if out != nil && len(result.result) > 0 && string(result.result) != "null" {
			if err := json.Unmarshal(result.result, out); err != nil {
				return fmt.Errorf("decode %s response: %w", method, err)
			}
		}
		return nil
	case <-ctx.Done():
		c.removePending(id)
		return ctx.Err()
	case <-c.done:
		c.removePending(id)
		return errors.New("nexus core stopped")
	}
}

func (c *Client) Initialize(ctx context.Context) (map[string]any, error) {
	var result map[string]any
	err := c.Call(ctx, "initialize", map[string]any{
		"protocolVersion": ProtocolVersion,
		"client": map[string]any{
			"name":              "nexus-ui",
			"version":           ReleaseVersion,
			"commandSchema":     CommandSchema,
			"componentContract": ComponentContract,
		},
	}, &result)
	return result, err
}

func (c *Client) SetupStatus(ctx context.Context) (SetupState, error) {
	var result SetupState
	err := c.Call(ctx, "setup.status", map[string]any{}, &result)
	return result, err
}

func (c *Client) AcceptSetup(ctx context.Context) (SetupState, error) {
	var result SetupState
	err := c.Call(ctx, "setup.accept", map[string]any{"source": "native-interface"}, &result)
	return result, err
}

func (c *Client) CompleteSetup(ctx context.Context) (SetupState, error) {
	var result SetupState
	err := c.Call(ctx, "setup.complete", map[string]any{"source": "native-interface"}, &result)
	return result, err
}

func (c *Client) CreateSession(ctx context.Context, provider, model string) (string, error) {
	var result struct {
		SessionID string `json:"sessionId"`
	}
	err := c.Call(ctx, "session.create", map[string]any{
		"title":    "NEXUS FORGE interactive session",
		"provider": provider,
		"model":    model,
	}, &result)
	return result.SessionID, err
}

func (c *Client) Submit(ctx context.Context, sessionID, content, provider, model string) (string, error) {
	var result struct {
		Accepted bool   `json:"accepted"`
		TaskID   string `json:"taskId"`
	}
	err := c.Call(ctx, "message.submit", map[string]any{
		"sessionId": sessionID,
		"content":   content,
		"provider":  provider,
		"model":     model,
	}, &result)
	if err != nil {
		return "", err
	}
	if !result.Accepted {
		return "", errors.New("message was not accepted")
	}
	return result.TaskID, nil
}

type SideQuestionResult struct {
	Answer    string `json:"answer"`
	Provider  string `json:"provider"`
	Model     string `json:"model"`
	Ephemeral bool   `json:"ephemeral"`
}

func (c *Client) AskSideQuestion(
	ctx context.Context,
	sessionID, question, provider, model string,
) (SideQuestionResult, error) {
	var result SideQuestionResult
	err := c.Call(ctx, "side.question", map[string]any{
		"sessionId": sessionID,
		"question":  question,
		"provider":  provider,
		"model":     model,
	}, &result)
	return result, err
}

func (c *Client) Cancel(ctx context.Context, taskID string) error {
	var result map[string]any
	return c.Call(ctx, "message.cancel", map[string]any{"taskId": taskID}, &result)
}

func (c *Client) Shutdown(ctx context.Context) error {
	var result map[string]any
	err := c.Call(ctx, "shutdown", map[string]any{}, &result)
	c.closeStdin()
	return err
}

func (c *Client) readLoop(reader io.Reader) {
	defer c.closeEvents()
	scanner := bufio.NewScanner(reader)
	buffer := make([]byte, 64*1024)
	scanner.Buffer(buffer, 4*1024*1024)
	for scanner.Scan() {
		line := scanner.Bytes()
		var envelope responseEnvelope
		if err := json.Unmarshal(line, &envelope); err != nil {
			c.emitError(fmt.Errorf("decode core message: %w", err))
			continue
		}
		if envelope.Method == "event" {
			var event Event
			if err := json.Unmarshal(envelope.Params, &event); err != nil {
				c.emitError(fmt.Errorf("decode core event: %w", err))
				continue
			}
			select {
			case c.events <- event:
			case <-c.done:
				return
			}
			continue
		}
		if len(envelope.ID) == 0 {
			continue
		}
		id, err := parseID(envelope.ID)
		if err != nil {
			c.emitError(err)
			continue
		}
		c.pendingMu.Lock()
		responseCh := c.pending[id]
		delete(c.pending, id)
		c.pendingMu.Unlock()
		if responseCh == nil {
			continue
		}
		if envelope.Error != nil {
			responseCh <- callResult{err: envelope.Error}
		} else {
			responseCh <- callResult{result: envelope.Result}
		}
	}
	if err := scanner.Err(); err != nil {
		c.emitError(fmt.Errorf("read nexus core: %w", err))
	}
}

func parseID(raw json.RawMessage) (uint64, error) {
	var number json.Number
	decoder := json.NewDecoder(bytesReader(raw))
	decoder.UseNumber()
	if err := decoder.Decode(&number); err != nil {
		return 0, fmt.Errorf("invalid response id: %w", err)
	}
	value, err := strconv.ParseUint(number.String(), 10, 64)
	if err != nil {
		return 0, fmt.Errorf("invalid response id: %w", err)
	}
	return value, nil
}

// bytesReader avoids pulling a convenience package into the hot path.
type rawReader struct {
	data []byte
	off  int
}

func bytesReader(data []byte) *rawReader { return &rawReader{data: data} }

func (r *rawReader) Read(p []byte) (int, error) {
	if r.off >= len(r.data) {
		return 0, io.EOF
	}
	n := copy(p, r.data[r.off:])
	r.off += n
	return n, nil
}

func (c *Client) waitLoop() {
	err := c.cmd.Wait()
	c.closeDone()
	if err != nil {
		c.emitError(fmt.Errorf("nexus core exited: %w", err))
	}
	c.pendingMu.Lock()
	for id, responseCh := range c.pending {
		select {
		case responseCh <- callResult{err: errors.New("nexus core stopped")}:
		default:
		}
		delete(c.pending, id)
	}
	c.pendingMu.Unlock()
}

func (c *Client) closeDone() {
	c.doneOnce.Do(func() { close(c.done) })
}

func (c *Client) closeEvents() {
	c.eventsOnce.Do(func() { close(c.events) })
}

func (c *Client) closeStdin() {
	c.stdinOnce.Do(func() {
		c.writeMu.Lock()
		defer c.writeMu.Unlock()
		_ = c.stdin.Close()
	})
}

func (c *Client) removePending(id uint64) {
	c.pendingMu.Lock()
	delete(c.pending, id)
	c.pendingMu.Unlock()
}

func (c *Client) emitError(err error) {
	select {
	case c.errors <- err:
	default:
	}
}

func (c *Client) WaitForEvent(ctx context.Context, eventType string) (Event, error) {
	for {
		select {
		case event, ok := <-c.events:
			if !ok {
				return Event{}, errors.New("event stream closed")
			}
			if event.Type == eventType {
				return event, nil
			}
		case err := <-c.errors:
			return Event{}, err
		case <-ctx.Done():
			return Event{}, ctx.Err()
		}
	}
}

func WithTimeout(parent context.Context, duration time.Duration) (context.Context, context.CancelFunc) {
	return context.WithTimeout(parent, duration)
}

type CommandSpec struct {
	Name          string   `json:"name"`
	Description   string   `json:"description"`
	TakesArgument bool     `json:"takesArgument"`
	ArgumentHint  string   `json:"argumentHint"`
	Aliases       []string `json:"aliases"`
	Category      string   `json:"category"`
}

type BridgeInfo struct {
	ID             string   `json:"id"`
	Name           string   `json:"name"`
	Installed      bool     `json:"installed"`
	Executable     string   `json:"executable"`
	Version        string   `json:"version"`
	Auth           string   `json:"auth"`
	Detail         string   `json:"detail"`
	Active         bool     `json:"active"`
	Capabilities   []string `json:"capabilities"`
	Actions        []string `json:"actions"`
	SupportsResume bool     `json:"supports_resume"`
	HandoffOnly    bool     `json:"handoff_only"`
}

type BridgeAction struct {
	Bridge string   `json:"bridge"`
	Action string   `json:"action"`
	Mode   string   `json:"mode"`
	Argv   []string `json:"argv"`
	Cwd    string   `json:"cwd"`
	Label  string   `json:"label"`
	Detail string   `json:"detail"`
	URL    string   `json:"url"`
}

func (c *Client) ListBridges(ctx context.Context) ([]BridgeInfo, string, error) {
	var result struct {
		Active  string       `json:"active"`
		Bridges []BridgeInfo `json:"bridges"`
	}
	err := c.Call(ctx, "bridge.list", map[string]any{}, &result)
	return result.Bridges, result.Active, err
}

func (c *Client) SelectBridge(ctx context.Context, bridge string) (BridgeInfo, error) {
	var result BridgeInfo
	err := c.Call(ctx, "bridge.select", map[string]any{"bridge": bridge}, &result)
	if result.ID == "" {
		result.ID = bridge
	}
	return result, err
}

func (c *Client) BridgeAction(ctx context.Context, bridge, action string) (BridgeAction, error) {
	var result BridgeAction
	err := c.Call(ctx, "bridge.action", map[string]any{"bridge": bridge, "action": action}, &result)
	return result, err
}

func (c *Client) CodexSecurity(ctx context.Context) (BridgeAction, error) {
	var result BridgeAction
	err := c.Call(ctx, "bridge.security", map[string]any{}, &result)
	return result, err
}

type ProviderInfo struct {
	ID               string         `json:"id"`
	DisplayName      string         `json:"displayName"`
	Type             string         `json:"type"`
	Connected        bool           `json:"connected"`
	CredentialSaved  bool           `json:"credentialSaved"`
	Environment      string         `json:"environment"`
	DefaultModel     string         `json:"defaultModel"`
	BaseURL          string         `json:"baseUrl"`
	Active           bool           `json:"active"`
	Custom           bool           `json:"custom"`
	State            string         `json:"state"`
	Enabled          bool           `json:"enabled"`
	Quarantined      bool           `json:"quarantined"`
	QuarantineReason string         `json:"quarantineReason"`
	LastTest         map[string]any `json:"lastTest"`
}

type ModelInfo struct {
	ID            string   `json:"id"`
	Name          string   `json:"name"`
	ContextLength int      `json:"contextLength"`
	Description   string   `json:"description"`
	Source        string   `json:"source"`
	Capabilities  []string `json:"capabilities"`
}

type ProviderSettings struct {
	Provider         string            `json:"provider"`
	DisplayName      string            `json:"displayName"`
	Type             string            `json:"type"`
	Connected        bool              `json:"connected"`
	CredentialSaved  bool              `json:"credentialSaved"`
	Environment      string            `json:"environment"`
	BaseURL          string            `json:"baseUrl"`
	EndpointEditable bool              `json:"endpointEditable"`
	DefaultModel     string            `json:"defaultModel"`
	ModelsPath       string            `json:"modelsPath"`
	ChatPath         string            `json:"chatPath"`
	TimeoutSeconds   int               `json:"timeoutSeconds"`
	Headers          map[string]string `json:"headers"`
	Organization     string            `json:"organization"`
	Project          string            `json:"project"`
	VerifySSL        bool              `json:"verifySSL"`
	AuthHeader       string            `json:"authHeader"`
	AuthPrefix       string            `json:"authPrefix"`
	Active           bool              `json:"active"`
	Custom           bool              `json:"custom"`
	Enabled          bool              `json:"enabled"`
	Quarantined      bool              `json:"quarantined"`
	QuarantineReason string            `json:"quarantineReason"`
	LastTest         map[string]any    `json:"lastTest"`
}

type ProviderSettingsPatch struct {
	DisplayName    *string
	BaseURL        *string
	DefaultModel   *string
	ModelsPath     *string
	ChatPath       *string
	TimeoutSeconds *int
	Headers        map[string]string
	Organization   *string
	Project        *string
	VerifySSL      *bool
	AuthHeader     *string
	AuthPrefix     *string
	Type           *string
}

type ProviderTestResult struct {
	Provider   string `json:"provider"`
	OK         bool   `json:"ok"`
	State      string `json:"state"`
	Category   string `json:"category"`
	Detail     string `json:"detail"`
	ModelCount int    `json:"modelCount"`
	LatencyMS  int    `json:"latencyMs"`
	TestedAt   string `json:"testedAt"`
}

type SetupState struct {
	AgreementVersion        string   `json:"agreementVersion"`
	AcceptedAt              string   `json:"acceptedAt"`
	Source                  string   `json:"source"`
	Completed               bool     `json:"completed"`
	CompletedAt             string   `json:"completedAt"`
	AgreementAccepted       bool     `json:"agreementAccepted"`
	Current                 bool     `json:"current"`
	AgreementVersionCurrent string   `json:"agreementVersionCurrent"`
	AgreementLines          []string `json:"agreementLines"`
}

type HistoryMessage struct {
	Role    string `json:"role"`
	Content string `json:"content"`
}

func (c *Client) ListCommands(ctx context.Context) ([]CommandSpec, error) {
	var result struct {
		Commands []CommandSpec `json:"commands"`
	}
	err := c.Call(ctx, "commands.list", map[string]any{}, &result)
	return result.Commands, err
}

func (c *Client) Status(ctx context.Context, sessionID string) (map[string]any, error) {
	var result map[string]any
	err := c.Call(ctx, "system.status", map[string]any{"sessionId": sessionID}, &result)
	return result, err
}

func (c *Client) ListProviders(ctx context.Context) ([]ProviderInfo, string, error) {
	var result struct {
		Active    string         `json:"active"`
		Providers []ProviderInfo `json:"providers"`
	}
	err := c.Call(ctx, "provider.list", map[string]any{}, &result)
	return result.Providers, result.Active, err
}

func (c *Client) SelectProvider(ctx context.Context, sessionID, provider string) (string, string, error) {
	var result struct {
		Provider string `json:"provider"`
		Model    string `json:"model"`
	}
	err := c.Call(ctx, "provider.select", map[string]any{"sessionId": sessionID, "provider": provider}, &result)
	return result.Provider, result.Model, err
}

func (c *Client) ConnectProvider(ctx context.Context, provider, apiKey string, test bool) error {
	var result map[string]any
	return c.Call(ctx, "provider.connect", map[string]any{"provider": provider, "apiKey": apiKey, "test": test}, &result)
}

func (c *Client) DisconnectProvider(ctx context.Context, provider string) error {
	var result map[string]any
	return c.Call(ctx, "provider.disconnect", map[string]any{"provider": provider}, &result)
}

func (c *Client) ProviderSettings(ctx context.Context, provider string) (ProviderSettings, error) {
	var result ProviderSettings
	err := c.Call(ctx, "provider.settings.get", map[string]any{"provider": provider}, &result)
	return result, err
}

func (c *Client) TestProvider(ctx context.Context, provider string) (ProviderTestResult, error) {
	var result ProviderTestResult
	err := c.Call(ctx, "provider.test", map[string]any{"provider": provider}, &result)
	return result, err
}

func (c *Client) CreateProviderProfile(ctx context.Context, name, providerType string) (ProviderSettings, error) {
	var result ProviderSettings
	params := map[string]any{"name": name}
	if providerType != "" {
		params["type"] = providerType
	}
	err := c.Call(ctx, "provider.profile.create", params, &result)
	return result, err
}

func (c *Client) DeleteProviderProfile(ctx context.Context, provider string) error {
	var result map[string]any
	return c.Call(ctx, "provider.profile.delete", map[string]any{"provider": provider}, &result)
}

func (c *Client) QuarantineProviderProfile(ctx context.Context, provider, reason string) (ProviderSettings, error) {
	var result ProviderSettings
	err := c.Call(ctx, "provider.profile.quarantine", map[string]any{"provider": provider, "reason": reason}, &result)
	return result, err
}

func (c *Client) RestoreProviderProfile(ctx context.Context, provider string) (ProviderSettings, error) {
	var result ProviderSettings
	err := c.Call(ctx, "provider.profile.restore", map[string]any{"provider": provider}, &result)
	return result, err
}

func (c *Client) SetProviderSettings(ctx context.Context, provider string, patch ProviderSettingsPatch) (ProviderSettings, error) {
	params := map[string]any{"provider": provider}
	if patch.DisplayName != nil {
		params["displayName"] = *patch.DisplayName
	}
	if patch.BaseURL != nil {
		params["baseUrl"] = *patch.BaseURL
	}
	if patch.DefaultModel != nil {
		params["defaultModel"] = *patch.DefaultModel
	}
	if patch.ModelsPath != nil {
		params["modelsPath"] = *patch.ModelsPath
	}
	if patch.ChatPath != nil {
		params["chatPath"] = *patch.ChatPath
	}
	if patch.TimeoutSeconds != nil {
		params["timeoutSeconds"] = *patch.TimeoutSeconds
	}
	if patch.Headers != nil {
		params["headers"] = patch.Headers
	}
	if patch.Organization != nil {
		params["organization"] = *patch.Organization
	}
	if patch.Project != nil {
		params["project"] = *patch.Project
	}
	if patch.VerifySSL != nil {
		params["verifySSL"] = *patch.VerifySSL
	}
	if patch.AuthHeader != nil {
		params["authHeader"] = *patch.AuthHeader
	}
	if patch.AuthPrefix != nil {
		params["authPrefix"] = *patch.AuthPrefix
	}
	if patch.Type != nil {
		params["type"] = *patch.Type
	}
	var result ProviderSettings
	err := c.Call(ctx, "provider.settings.set", params, &result)
	return result, err
}

func (c *Client) ListModels(ctx context.Context, provider string) ([]ModelInfo, string, error) {
	var result struct {
		Provider string      `json:"provider"`
		Active   string      `json:"active"`
		Models   []ModelInfo `json:"models"`
	}
	err := c.Call(ctx, "model.list", map[string]any{"provider": provider}, &result)
	return result.Models, result.Active, err
}

func (c *Client) SelectModel(ctx context.Context, sessionID, provider, model string) error {
	var result map[string]any
	return c.Call(ctx, "model.select", map[string]any{"sessionId": sessionID, "provider": provider, "model": model}, &result)
}

func (c *Client) GetPermissions(ctx context.Context) (string, []string, error) {
	var result struct {
		Mode  string   `json:"mode"`
		Modes []string `json:"modes"`
	}
	err := c.Call(ctx, "permissions.get", map[string]any{}, &result)
	return result.Mode, result.Modes, err
}

func (c *Client) SetPermissions(ctx context.Context, mode string) error {
	var result map[string]any
	return c.Call(ctx, "permissions.set", map[string]any{"mode": mode}, &result)
}

func (c *Client) RespondPermission(ctx context.Context, approvalID, decision, note string) error {
	var result map[string]any
	return c.Call(ctx, "permission.respond", map[string]any{
		"approvalId": approvalID,
		"decision":   decision,
		"note":       note,
	}, &result)
}

func (c *Client) RespondMissionApproval(ctx context.Context, approvalID, decision, note string) error {
	var result map[string]any
	return c.Call(ctx, "mission.approval.respond", map[string]any{
		"approvalId": approvalID,
		"decision":   decision,
		"note":       note,
	}, &result)
}

func (c *Client) GetMission(ctx context.Context, missionID string) (map[string]any, error) {
	var result map[string]any
	err := c.Call(ctx, "mission.get", map[string]any{"missionId": missionID}, &result)
	return result, err
}

func (c *Client) MissionEvents(ctx context.Context, missionID string, limit int) ([]map[string]any, error) {
	var result struct {
		Events []map[string]any `json:"events"`
	}
	err := c.Call(ctx, "mission.events", map[string]any{"missionId": missionID, "limit": limit}, &result)
	return result.Events, err
}

func (c *Client) ListSkills(ctx context.Context) ([]map[string]any, error) {
	var result struct {
		Skills []map[string]any `json:"skills"`
	}
	err := c.Call(ctx, "skill.list", map[string]any{}, &result)
	return result.Skills, err
}

func (c *Client) RunSkill(ctx context.Context, skillID string, approved bool) (map[string]any, error) {
	var result map[string]any
	err := c.Call(ctx, "skill.run", map[string]any{"skillId": skillID, "approved": approved}, &result)
	return result, err
}

func (c *Client) ListSessions(ctx context.Context, limit int) ([]map[string]any, error) {
	var result struct {
		Sessions []map[string]any `json:"sessions"`
	}
	err := c.Call(ctx, "session.list", map[string]any{"limit": limit}, &result)
	return result.Sessions, err
}

func (c *Client) ResumeSession(ctx context.Context, sessionID string) (string, string, string, []HistoryMessage, error) {
	var result struct {
		SessionID string           `json:"sessionId"`
		Provider  string           `json:"provider"`
		Model     string           `json:"model"`
		Messages  []HistoryMessage `json:"messages"`
	}
	err := c.Call(ctx, "session.resume", map[string]any{"sessionId": sessionID}, &result)
	return result.SessionID, result.Provider, result.Model, result.Messages, err
}

func (c *Client) ForkSession(ctx context.Context, sessionID string) (string, string, string, []HistoryMessage, error) {
	var result struct {
		SessionID string           `json:"sessionId"`
		Provider  string           `json:"provider"`
		Model     string           `json:"model"`
		Messages  []HistoryMessage `json:"messages"`
	}
	err := c.Call(ctx, "session.fork", map[string]any{"sessionId": sessionID}, &result)
	return result.SessionID, result.Provider, result.Model, result.Messages, err
}

func (c *Client) ListCheckpoints(ctx context.Context, limit int) ([]map[string]any, error) {
	var result struct {
		Checkpoints []map[string]any `json:"checkpoints"`
	}
	err := c.Call(ctx, "checkpoint.list", map[string]any{"limit": limit}, &result)
	return result.Checkpoints, err
}

func (c *Client) CreateCheckpoint(ctx context.Context, paths []string, label, sessionID string) (map[string]any, error) {
	var result map[string]any
	err := c.Call(ctx, "checkpoint.create", map[string]any{"paths": paths, "label": label, "sessionId": sessionID}, &result)
	return result, err
}

func (c *Client) RestoreCheckpoint(ctx context.Context, checkpointID string) (map[string]any, error) {
	var result map[string]any
	err := c.Call(ctx, "checkpoint.restore", map[string]any{"checkpointId": checkpointID}, &result)
	return result, err
}

func (c *Client) ModelCapabilities(ctx context.Context, provider, model string) (map[string]any, error) {
	var result map[string]any
	err := c.Call(ctx, "model.capabilities", map[string]any{"provider": provider, "model": model}, &result)
	return result, err
}

func (c *Client) ListTools(ctx context.Context) ([]map[string]any, error) {
	var result struct {
		Tools []map[string]any `json:"tools"`
	}
	err := c.Call(ctx, "tool.list", map[string]any{}, &result)
	return result.Tools, err
}

func (c *Client) ListAgents(ctx context.Context) ([]map[string]any, error) {
	var result struct {
		Agents []map[string]any `json:"agents"`
	}
	err := c.Call(ctx, "agent.list", map[string]any{}, &result)
	return result.Agents, err
}

func (c *Client) BrainStatus(ctx context.Context) (map[string]any, error) {
	var result map[string]any
	err := c.Call(ctx, "brain.status", map[string]any{}, &result)
	return result, err
}

func (c *Client) FabricStatus(ctx context.Context) (map[string]any, error) {
	var result map[string]any
	err := c.Call(ctx, "fabric.status", map[string]any{}, &result)
	return result, err
}

func (c *Client) ListMemory(ctx context.Context, limit int) ([]map[string]any, error) {
	var result struct {
		Records []map[string]any `json:"records"`
	}
	err := c.Call(ctx, "memory.list", map[string]any{"limit": limit}, &result)
	return result.Records, err
}

func (c *Client) IndexWorkspace(ctx context.Context, maxFiles int) (map[string]any, error) {
	var result map[string]any
	err := c.Call(ctx, "workspace.index", map[string]any{"maxFiles": maxFiles}, &result)
	return result, err
}

func (c *Client) SubmitPlan(ctx context.Context, sessionID, task, provider, model string) (string, error) {
	var result struct {
		Accepted bool   `json:"accepted"`
		TaskID   string `json:"taskId"`
	}
	err := c.Call(ctx, "plan.submit", map[string]any{"sessionId": sessionID, "task": task, "provider": provider, "model": model}, &result)
	if err != nil {
		return "", err
	}
	return result.TaskID, nil
}

func (c *Client) SubmitTurn(ctx context.Context, sessionID, task, provider, model string) (string, error) {
	var result struct {
		Accepted bool   `json:"accepted"`
		TaskID   string `json:"taskId"`
	}
	err := c.Call(ctx, "agent.submit", map[string]any{
		"sessionId": sessionID,
		"task":      task,
		"provider":  provider,
		"model":     model,
		"agent":     "orchestrator",
		"mode":      "auto",
	}, &result)
	if err != nil {
		return "", err
	}
	if !result.Accepted {
		return "", errors.New("turn was not accepted")
	}
	return result.TaskID, nil
}

func (c *Client) SubmitAgent(ctx context.Context, sessionID, task, provider, model, agent string) (string, error) {
	var result struct {
		Accepted bool   `json:"accepted"`
		TaskID   string `json:"taskId"`
	}
	err := c.Call(ctx, "agent.submit", map[string]any{"sessionId": sessionID, "task": task, "provider": provider, "model": model, "agent": agent, "mode": "agent"}, &result)
	if err != nil {
		return "", err
	}
	return result.TaskID, nil
}

func (c *Client) ExecuteTool(ctx context.Context, name string, arguments map[string]any, approved bool) (map[string]any, error) {
	var result map[string]any
	err := c.Call(ctx, "tool.execute", map[string]any{"name": name, "arguments": arguments, "approved": approved}, &result)
	return result, err
}

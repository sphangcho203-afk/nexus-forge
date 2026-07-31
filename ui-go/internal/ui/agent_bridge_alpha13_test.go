package ui

import (
	"strings"
	"testing"

	"nexus.local/forge/ui/internal/protocol"
)

func TestAgentBridgeDefaultsAndRoute(t *testing.T) {
	model := NewModel(".", "mock", "nexus-mock", nil)
	if model.Bridge != "native" || model.BridgeName != "NEXUS Native" {
		t.Fatalf("unexpected default bridge: %q %q", model.Bridge, model.BridgeName)
	}
	model.ApplyEvent(protocol.Event{Type: "bridge.selected", Data: map[string]any{"bridge": "claude", "name": "Claude Code"}})
	if got := model.ActiveRoute(); got != "Claude Code" {
		t.Fatalf("external route not visible: %q", got)
	}
	model.AddUser("Explain this module")
	if got := model.Messages[len(model.Messages)-1].Provider; got != "Claude Code" {
		t.Fatalf("assistant card route = %q", got)
	}
}

func TestAgentHubCommandsAreDiscoverable(t *testing.T) {
	model := NewModel(".", "mock", "nexus-mock", nil)
	for _, name := range []string{"/hub", "/agent-use", "/agent-login", "/agent-open", "/codex-security"} {
		if _, ok := model.FindCommand(name); !ok {
			t.Fatalf("missing bridge command %s", name)
		}
	}
	if !strings.Contains(model.HelpText(), "BRIDGES") {
		t.Fatal("bridge category missing from help")
	}
}

func TestBridgeStateMetaIsUnambiguous(t *testing.T) {
	ready := bridgeStateMeta(protocol.BridgeInfo{Installed: true, Auth: "ready", Active: true, Version: "1.2.3"})
	if ready != "ACTIVE · READY · 1.2.3" {
		t.Fatalf("ready meta = %q", ready)
	}
	missing := bridgeStateMeta(protocol.BridgeInfo{Installed: false, Auth: "missing"})
	if missing != "MISSING" {
		t.Fatalf("missing meta = %q", missing)
	}
	handoff := bridgeStateMeta(protocol.BridgeInfo{HandoffOnly: true})
	if handoff != "HANDOFF" {
		t.Fatalf("handoff meta = %q", handoff)
	}
}

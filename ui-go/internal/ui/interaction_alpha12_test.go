package ui

import (
	"strings"
	"testing"
	"time"

	"nexus.local/forge/ui/internal/protocol"
)

func TestAlpha12StartsWithCleanConversation(t *testing.T) {
	model := NewModel("/tmp/project", "mock", "nexus-mock", nil)
	if len(model.Messages) != 0 {
		t.Fatalf("expected a clean conversation, got %d cards", len(model.Messages))
	}
	if model.Version != "0.5.0-alpha.26" {
		t.Fatalf("unexpected version %s", model.Version)
	}
}

func TestAlpha12QueuesAndActivatesRequestsWithoutDroppingThem(t *testing.T) {
	model := NewModel("/tmp/project", "mock", "nexus-mock", nil)
	model.Busy = true
	model.QueueSubmission(SubmissionInfo{Text: "inspect tests", Mode: "review", Agent: "reviewer"}, "/review inspect tests")
	if len(model.Queue) != 1 || model.Messages[len(model.Messages)-1].Status != "QUEUED" {
		t.Fatalf("request was not queued: %#v", model.Queue)
	}
	model.Busy = false
	info, ok := model.ActivateNextQueued()
	if !ok || info.Agent != "reviewer" || info.Mode != "review" {
		t.Fatalf("unexpected activated request: %#v", info)
	}
	if model.Messages[0].Status != "SENT" || !model.Busy {
		t.Fatalf("queued request did not transition to active")
	}
}

func TestAlpha12LoadsPersistedConversationHistory(t *testing.T) {
	model := NewModel("/tmp/project", "mock", "nexus-mock", nil)
	model.LoadHistory([]protocol.HistoryMessage{
		{Role: "user", Content: "first"},
		{Role: "assistant", Content: "second"},
	})
	if len(model.Messages) != 2 {
		t.Fatalf("expected 2 restored messages, got %d", len(model.Messages))
	}
	if model.Messages[0].Role != "YOU" || model.Messages[1].Role != "NEXUS" {
		t.Fatalf("unexpected restored roles: %#v", model.Messages)
	}
}

func TestAlpha12RendersActionableNoticeAndRealShortcuts(t *testing.T) {
	model := NewModel("/tmp/project", "mock", "nexus-mock", nil)
	model.BootUntil = localNow().Add(-time.Second)
	model.SetNotice("error", "Provider unavailable", "Quota exhausted.", "/models or /providers")
	output := stripANSI(Render(model, 88, 32, 0))
	for _, expected := range []string{"Provider unavailable", "Quota exhausted", "/models or /providers", "@file context", "!shell approved", "/help commands"} {
		if !strings.Contains(output, expected) {
			t.Fatalf("missing %q:\n%s", expected, output)
		}
	}
}

func TestAddUserCreatesExactlyOneAssistantPlaceholder(t *testing.T) {
	model := NewModel("/tmp/project", "mock", "nexus-mock", nil)
	model.AddUser("hello")
	if len(model.Messages) != 2 {
		t.Fatalf("expected user and one assistant placeholder, got %d", len(model.Messages))
	}
	if model.Messages[1].Role != "NEXUS" {
		t.Fatalf("unexpected placeholder: %#v", model.Messages[1])
	}
}

func TestContextPickerRanksExactShallowFilenameFirst(t *testing.T) {
	overlay := &Overlay{
		Action:     "insert_file_mention",
		Filterable: true,
		Query:      []rune("README"),
		Items: []OverlayItem{
			{ID: ".cache/docs/README.md", Label: ".cache/docs/README.md"},
			{ID: "docs/README-guide.md", Label: "docs/README-guide.md"},
			{ID: "README.md", Label: "README.md"},
		},
	}
	items := overlay.FilteredItems()
	if len(items) != 3 {
		t.Fatalf("expected 3 matches, got %d", len(items))
	}
	if items[0].ID != "README.md" {
		t.Fatalf("expected root README.md first, got %q", items[0].ID)
	}
}

func TestDirectConversationDoesNotExposeOrchestratorLabel(t *testing.T) {
	model := NewModel("/tmp/project", "mock", "nexus-mock", nil)
	model.AddUser("hello")
	model.ApplyEvent(protocol.Event{
		Type:   "task.classified",
		TaskID: "turn_direct",
		Data: map[string]any{
			"kind":            "chat",
			"complexity":      "simple",
			"agent":           "orchestrator",
			"route":           "direct",
			"iterationBudget": 1,
		},
	})
	if got := model.Messages[1].Agent; got != "" {
		t.Fatalf("direct reply exposed internal agent label %q", got)
	}
}

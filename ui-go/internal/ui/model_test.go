package ui

import (
	"testing"

	"nexus.local/forge/ui/internal/protocol"
)

func TestEventLifecycleUpdatesVisibleState(t *testing.T) {
	model := NewModel("/tmp/project", "mock", "nexus-mock", nil)
	model.AddUser("hello")
	model.ApplyEvent(protocol.Event{Type: "model.request.started", TaskID: "task_1", Data: map[string]any{"provider": "mock", "model": "nexus-mock"}})
	model.ApplyEvent(protocol.Event{Type: "model.delta", TaskID: "task_1", Data: map[string]any{"text": "hello "}})
	model.ApplyEvent(protocol.Event{Type: "model.delta", TaskID: "task_1", Data: map[string]any{"text": "world"}})
	model.ApplyEvent(protocol.Event{Type: "model.request.completed", TaskID: "task_1", Data: map[string]any{}})
	model.ApplyEvent(protocol.Event{Type: "task.completed", TaskID: "task_1", Data: map[string]any{}})
	last := model.Messages[len(model.Messages)-1]
	if last.Text != "hello world" || last.Status != "DONE" {
		t.Fatalf("unexpected assistant message: %#v", last)
	}
	if model.Busy || model.Phase != "DONE" {
		t.Fatalf("unexpected final state: busy=%v phase=%s", model.Busy, model.Phase)
	}
}

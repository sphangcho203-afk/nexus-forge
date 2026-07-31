package ui

import (
	"context"
	"strings"
	"testing"
	"time"

	"nexus.local/forge/ui/internal/term"
)

func alpha19Model() *Model {
	model := NewModel("/tmp/project", "mock", "nexus-mock", nil)
	model.BootUntil = localNow().Add(-time.Second)
	model.Activities = nil
	return model
}

func TestAlpha19BTWIsNativeAndDiscoverable(t *testing.T) {
	model := alpha19Model()
	command, ok := model.FindCommand("/btw")
	if !ok || !command.TakesArgument || command.ArgumentHint != "QUESTION" {
		t.Fatalf("/btw command missing or malformed: %#v", command)
	}
	if _, ok := handledCommandNames["/btw"]; !ok {
		t.Fatal("/btw has no native handler")
	}
}

func TestAlpha19SlashEscapesFilterDeckIntoGlobalComposer(t *testing.T) {
	model := alpha19Model()
	model.OpenDeck(
		"PROVIDER STUDIO",
		"Type to filter",
		"manage_provider",
		[]OverlayItem{{ID: "mock", Label: "Mock"}},
		true,
	)

	handleOverlayKey(
		context.Background(),
		nil,
		model,
		term.Key{Kind: term.KeyRune, Rune: '/'},
		nil,
		nil,
	)

	if model.Overlay != nil {
		t.Fatal("slash should close the active filter deck")
	}
	if model.ComposerText() != "/" || !model.CommandOpen {
		t.Fatalf("slash was not routed to the command composer: %q", model.ComposerText())
	}
}

func TestAlpha19SlashRemainsLiteralInSecretEditor(t *testing.T) {
	model := alpha19Model()
	model.OpenSecret("custom")

	handleOverlayKey(
		context.Background(),
		nil,
		model,
		term.Key{Kind: term.KeyRune, Rune: '/'},
		nil,
		nil,
	)

	if model.Overlay == nil || model.Overlay.Kind != "secret" {
		t.Fatal("slash unexpectedly escaped the secret editor")
	}
	if model.Overlay.SecretText() != "/" {
		t.Fatalf("secret editor lost literal slash: %q", model.Overlay.SecretText())
	}
}

func TestAlpha19SidePanelDoesNotEnterTranscript(t *testing.T) {
	model := alpha19Model()
	model.AddSystem("READY", "main transcript")
	before := len(model.Messages)
	model.OpenAside("What changed?", "Only the interface changed.", false)

	if len(model.Messages) != before {
		t.Fatal("ephemeral side question mutated the main transcript")
	}
	if model.Overlay == nil || model.Overlay.Kind != "aside" {
		t.Fatalf("side panel did not open: %#v", model.Overlay)
	}
}

func TestAlpha19MobileRendererUsesCompactRawConversation(t *testing.T) {
	model := alpha19Model()
	model.AddUser("hello")
	output := stripANSI(Render(model, 80, 28, 0))

	for _, expected := range []string{"NEXUS", "REQUEST // SENT", "/btw"} {
		if !strings.Contains(output, expected) {
			t.Fatalf("mobile output missing %q:\n%s", expected, output)
		}
	}
	for _, forbidden := range []string{"CONVERSATION", "COMMAND DECK", "┃"} {
		if strings.Contains(output, forbidden) {
			t.Fatalf("mobile output kept desktop chrome %q:\n%s", forbidden, output)
		}
	}
}

func TestAlpha19SteerRunsBeforeQueuedFollowup(t *testing.T) {
	model := alpha19Model()
	model.QueueUser("later")
	model.QueueSteer("change direction")

	next, ok := model.ActivateNextQueued()
	if !ok || next.Text != "change direction" {
		t.Fatalf("steer was not first: %#v, %t", next, ok)
	}
	if model.Messages[0].Status != "QUEUED" || model.Messages[1].Status != "SENT" {
		t.Fatalf("visible statuses do not match queue order: %#v", model.Messages)
	}
}

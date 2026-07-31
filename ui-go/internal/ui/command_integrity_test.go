package ui

import (
	"testing"

	"nexus.local/forge/ui/internal/protocol"
)

func TestFallbackCommandsMatchNativeHandlers(t *testing.T) {
	specs := make([]protocol.CommandSpec, 0, len(fallbackCommands))
	for _, command := range fallbackCommands {
		specs = append(specs, protocol.CommandSpec{Name: command.Name})
	}
	if err := ValidateCommandSpecs(specs); err != nil {
		t.Fatal(err)
	}
}

func TestUnknownCoreCommandIsRejectedBeforeTUIStarts(t *testing.T) {
	specs := make([]protocol.CommandSpec, 0, len(fallbackCommands)+1)
	for _, command := range fallbackCommands {
		specs = append(specs, protocol.CommandSpec{Name: command.Name})
	}
	specs = append(specs, protocol.CommandSpec{Name: "/future-command"})
	if err := ValidateCommandSpecs(specs); err == nil {
		t.Fatal("expected unsupported command to be rejected")
	}
}

func TestBrainCommandIsImplementedAndAdvertised(t *testing.T) {
	if _, ok := handledCommandNames["/brain"]; !ok {
		t.Fatal("/brain handler is implemented but missing from the native command registry")
	}
	found := false
	for _, command := range fallbackCommands {
		if command.Name == "/brain" {
			found = true
			break
		}
	}
	if !found {
		t.Fatal("/brain is missing from the native fallback command catalogue")
	}
}

package main

import (
	"testing"

	"nexus.local/forge/ui/internal/protocol"
)

func verifiedInitialization() map[string]any {
	return map[string]any{
		"server":             map[string]any{"name": "nexus-core", "version": protocol.ReleaseVersion},
		"protocolVersion":    protocol.ProtocolVersion,
		"commandSchema":      protocol.CommandSchema,
		"componentContract":  protocol.ComponentContract,
		"componentIntegrity": "verified",
	}
}

func TestValidateComponentIntegrity(t *testing.T) {
	if err := validateComponentIntegrity(verifiedInitialization()); err != nil {
		t.Fatal(err)
	}
}

func TestValidateComponentIntegrityRejectsStaleCore(t *testing.T) {
	result := verifiedInitialization()
	result["server"] = map[string]any{"version": "0.5.0-alpha.10"}
	if err := validateComponentIntegrity(result); err == nil {
		t.Fatal("expected stale core to be rejected")
	}
}

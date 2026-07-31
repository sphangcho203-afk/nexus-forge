package ui

import (
	"fmt"

	"nexus.local/forge/ui/internal/protocol"
)

var handledCommandNames = map[string]struct{}{
	"/connect":         {},
	"/credentials":     {},
	"/providers":       {},
	"/models":          {},
	"/provider":        {},
	"/connections":     {},
	"/model":           {},
	"/provider-test":   {},
	"/provider-add":    {},
	"/provider-remove": {},
	"/hub":             {},
	"/agent-use":       {},
	"/agent-login":     {},
	"/agent-status":    {},
	"/agent-open":      {},
	"/agent-update":    {},
	"/agent-logout":    {},
	"/codex-security":  {},
	"/run":             {},
	"/plan":            {},
	"/review":          {},
	"/debug":           {},
	"/security":        {},
	"/docs":            {},
	"/btw":             {},
	"/cancel":          {},
	"/map":             {},
	"/index":           {},
	"/git":             {},
	"/diff":            {},
	"/test":            {},
	"/read":            {},
	"/search":          {},
	"/shell":           {},
	"/audit":           {},
	"/hash":            {},
	"/inspect":         {},
	"/deps":            {},
	"/perm-audit":      {},
	"/ports":           {},
	"/apk":             {},
	"/tools":           {},
	"/agents":          {},
	"/brain":           {},
	"/fabric":          {},
	"/memory":          {},
	"/mission":         {},
	"/evidence":        {},
	"/changes":         {},
	"/team":            {},
	"/world":           {},
	"/skills":          {},
	"/skill":           {},
	"/sessions":        {},
	"/resume":          {},
	"/fork":            {},
	"/checkpoints":     {},
	"/checkpoint":      {},
	"/undo":            {},
	"/new":             {},
	"/compact":         {},
	"/clear":           {},
	"/setup":           {},
	"/status":          {},
	"/doctor":          {},
	"/health":          {},
	"/repair":          {},
	"/support":         {},
	"/activity":        {},
	"/workspace":       {},
	"/route":           {},
	"/usage":           {},
	"/recovery":        {},
	"/retry":           {},
	"/permissions":     {},
	"/theme":           {},
	"/motion":          {},
	"/about":           {},
	"/terms":           {},
	"/font":            {},
	"/keymap":          {},
	"/layout":          {},
	"/details":         {},
	"/boot":            {},
	"/help":            {},
	"/exit":            {},
}

// ValidateCommandSpecs blocks a release whose Python core advertises a command
// that the compiled native interface cannot dispatch.  This is intentionally
// checked before the TUI starts so users never reach a dead command.
func ValidateCommandSpecs(specs []protocol.CommandSpec) error {
	seen := make(map[string]struct{}, len(specs))
	for _, spec := range specs {
		if _, exists := seen[spec.Name]; exists {
			return fmt.Errorf("duplicate command from core: %s", spec.Name)
		}
		seen[spec.Name] = struct{}{}
		if _, ok := handledCommandNames[spec.Name]; !ok {
			return fmt.Errorf("component mismatch: core advertises %s but this native interface has no handler", spec.Name)
		}
	}
	for name := range handledCommandNames {
		if _, ok := seen[name]; !ok {
			return fmt.Errorf("component mismatch: native interface expects %s but the core did not advertise it", name)
		}
	}
	return nil
}

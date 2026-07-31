//go:build !windows

package ui

import (
	"os"
	"os/signal"
	"syscall"
)

func resizeSignals() (<-chan os.Signal, func()) {
	events := make(chan os.Signal, 2)
	signal.Notify(events, syscall.SIGWINCH)
	return events, func() {
		signal.Stop(events)
	}
}

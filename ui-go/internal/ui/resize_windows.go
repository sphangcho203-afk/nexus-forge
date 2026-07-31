//go:build windows

package ui

import (
	"os"
	"time"

	"nexus.local/forge/ui/internal/term"
)

type windowsResizeSignal struct{}

func (windowsResizeSignal) Signal()        {}
func (windowsResizeSignal) String() string { return "console resize" }

func resizeSignals() (<-chan os.Signal, func()) {
	events := make(chan os.Signal, 2)
	stop := make(chan struct{})
	width, height := term.Size()
	go func() {
		ticker := time.NewTicker(250 * time.Millisecond)
		defer ticker.Stop()
		for {
			select {
			case <-stop:
				return
			case <-ticker.C:
				nextWidth, nextHeight := term.Size()
				if nextWidth == width && nextHeight == height {
					continue
				}
				width, height = nextWidth, nextHeight
				select {
				case events <- windowsResizeSignal{}:
				default:
				}
			}
		}
	}()
	return events, func() {
		close(stop)
	}
}

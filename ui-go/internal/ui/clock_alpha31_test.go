package ui

import (
	"strings"
	"testing"
	"time"
)

func TestAlpha31IdleClockChangesWithoutMissionActivity(t *testing.T) {
	original := clockNow
	defer func() { clockNow = original }()

	model := NewModel("/tmp/nexus-agent", "mock", "nexus-mock", nil)
	model.Version = "0.5.0-alpha.34"
	model.SkipBoot()

	first := time.Date(2026, 7, 31, 23, 23, 7, 0, time.Local)
	second := first.Add(time.Second)
	clockNow = func() time.Time { return first }
	a := stripANSI(Render(model, 72, 40, 0))
	clockNow = func() time.Time { return second }
	b := stripANSI(Render(model, 72, 40, 0))

	if !strings.Contains(a, "23:23:07") || !strings.Contains(b, "23:23:08") {
		t.Fatalf("live clock did not advance across idle renders:\nA=%s\nB=%s", a, b)
	}
}

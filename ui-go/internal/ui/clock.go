package ui

import (
	"os"
	"os/exec"
	"strings"
	"sync"
	"time"
	_ "time/tzdata"
)

var (
	clockNow    = time.Now
	clockOnce   sync.Once
	clockLoc    *time.Location
	clockName   string
	forcedClock *time.Time
)

func detectClock() {
	candidates := []string{
		strings.TrimSpace(os.Getenv("TZ")),
	}
	for _, prop := range []string{"persist.sys.timezone", "ro.boot.timezone"} {
		if out, err := exec.Command("getprop", prop).Output(); err == nil {
			candidates = append(candidates, strings.TrimSpace(string(out)))
		}
	}
	for _, name := range candidates {
		if name == "" {
			continue
		}
		if loc, err := time.LoadLocation(name); err == nil {
			clockLoc = loc
			clockName = name
			return
		}
	}
	if time.Local != nil {
		clockLoc = time.Local
		clockName = time.Now().In(time.Local).Format("MST")
		return
	}
	clockLoc = time.UTC
	clockName = "UTC"
}

// SetRenderClock fixes the presentation clock for deterministic renderer media.
// The interactive application never calls this; its clock remains live.
func SetRenderClock(value time.Time) {
	copy := value
	forcedClock = &copy
}

func localNow() time.Time {
	clockOnce.Do(detectClock)
	if forcedClock != nil {
		return forcedClock.In(clockLoc)
	}
	return clockNow().In(clockLoc)
}

func clockZone() string {
	clockOnce.Do(detectClock)
	if clockName == "" {
		return "LOCAL"
	}
	return clockName
}

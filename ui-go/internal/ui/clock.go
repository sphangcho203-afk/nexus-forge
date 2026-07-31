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
	clockNow  = time.Now
	clockOnce sync.Once
	clockLoc  *time.Location
	clockName string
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

func localNow() time.Time {
	clockOnce.Do(detectClock)
	return clockNow().In(clockLoc)
}

func clockZone() string {
	clockOnce.Do(detectClock)
	if clockName == "" {
		return "LOCAL"
	}
	return clockName
}

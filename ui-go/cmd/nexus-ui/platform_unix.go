//go:build !windows

package main

import (
	"fmt"
	"os"
	"os/exec"
	"syscall"
)

func openExternalURL(url string) error {
	for _, candidate := range []string{"termux-open-url", "xdg-open", "open"} {
		path, err := exec.LookPath(candidate)
		if err != nil {
			continue
		}
		cmd := exec.Command(path, url)
		cmd.Stdout, cmd.Stderr = os.Stdout, os.Stderr
		return cmd.Run()
	}
	return fmt.Errorf("no system browser launcher was found")
}

func restartSelf() error {
	executable, err := os.Executable()
	if err != nil {
		return fmt.Errorf("locate NEXUS executable: %w", err)
	}
	return syscall.Exec(executable, os.Args, os.Environ())
}

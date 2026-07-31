//go:build windows

package main

import (
	"fmt"
	"os"
	"os/exec"
)

func openExternalURL(url string) error {
	cmd := exec.Command("rundll32", "url.dll,FileProtocolHandler", url)
	cmd.Stdout, cmd.Stderr = os.Stdout, os.Stderr
	return cmd.Run()
}

func restartSelf() error {
	executable, err := os.Executable()
	if err != nil {
		return fmt.Errorf("locate NEXUS executable: %w", err)
	}
	cmd := exec.Command(executable, os.Args[1:]...)
	cmd.Stdin, cmd.Stdout, cmd.Stderr = os.Stdin, os.Stdout, os.Stderr
	cmd.Env = os.Environ()
	return cmd.Start()
}

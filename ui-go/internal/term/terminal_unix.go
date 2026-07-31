//go:build !windows

package term

import (
	"fmt"
	"io"
	"os"
	"os/exec"
	"strconv"
	"strings"
)

type Terminal struct {
	state string
}

func EnterRaw() (*Terminal, error) {
	state, err := sttyOutput("-g")
	if err != nil {
		return nil, err
	}
	if err := stty("raw", "-echo", "-ixon", "-ixoff"); err != nil {
		return nil, err
	}
	return &Terminal{state: strings.TrimSpace(state)}, nil
}

func (t *Terminal) Restore() {
	if t == nil || t.state == "" {
		return
	}
	_ = stty(t.state)
}

func Size() (width, height int) {
	out, err := sttyOutput("size")
	if err != nil {
		return 80, 24
	}
	parts := strings.Fields(out)
	if len(parts) != 2 {
		return 80, 24
	}
	rows, errRows := strconv.Atoi(parts[0])
	cols, errCols := strconv.Atoi(parts[1])
	if errRows != nil || errCols != nil || rows < 8 || cols < 20 {
		return 80, 24
	}
	return cols, rows
}

func stty(args ...string) error {
	cmd := exec.Command("stty", args...)
	cmd.Stdin = os.Stdin
	cmd.Stdout = io.Discard
	cmd.Stderr = os.Stderr
	return cmd.Run()
}

func sttyOutput(args ...string) (string, error) {
	cmd := exec.Command("stty", args...)
	cmd.Stdin = os.Stdin
	out, err := cmd.Output()
	if err != nil {
		return "", fmt.Errorf("stty %s: %w", strings.Join(args, " "), err)
	}
	return string(out), nil
}

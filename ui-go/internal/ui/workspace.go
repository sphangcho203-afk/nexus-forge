package ui

import (
	"io/fs"
	"os/exec"
	"path/filepath"
	"strings"
)

type WorkspaceProbe struct {
	Kind      string
	Branch    string
	Root      string
	FileCount int
}

func ProbeWorkspace(path string) WorkspaceProbe {
	probe := WorkspaceProbe{Kind: "RAW", Root: path}
	if out, err := exec.Command("git", "-C", path, "rev-parse", "--show-toplevel").Output(); err == nil {
		probe.Kind = "GIT"
		probe.Root = strings.TrimSpace(string(out))
		if branch, branchErr := exec.Command("git", "-C", path, "branch", "--show-current").Output(); branchErr == nil {
			probe.Branch = strings.TrimSpace(string(branch))
		}
		if probe.Branch == "" {
			probe.Branch = "detached"
		}
	}
	_ = filepath.WalkDir(path, func(p string, entry fs.DirEntry, err error) error {
		if err != nil {
			return nil
		}
		if entry.IsDir() {
			name := entry.Name()
			if name == ".git" || name == ".venv" || name == "__pycache__" || name == "node_modules" {
				return filepath.SkipDir
			}
			return nil
		}
		probe.FileCount++
		if probe.FileCount >= 5000 {
			return fs.SkipAll
		}
		return nil
	})
	return probe
}

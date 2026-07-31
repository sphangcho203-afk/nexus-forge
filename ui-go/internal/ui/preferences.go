package ui

import (
	"encoding/json"
	"os"
	"path/filepath"
)

type preferences struct {
	Theme   string `json:"theme"`
	Motion  string `json:"motion"`
	Layout  string `json:"layout"`
	Details bool   `json:"details"`
}

func preferencePath() string {
	base, err := os.UserConfigDir()
	if err != nil || base == "" {
		home, _ := os.UserHomeDir()
		base = filepath.Join(home, ".config")
	}
	return filepath.Join(base, "nexus", "ui.json")
}

func LoadPreferences(m *Model) {
	data, err := os.ReadFile(preferencePath())
	if err != nil {
		return
	}
	var value preferences
	if json.Unmarshal(data, &value) != nil {
		return
	}
	switch value.Theme {
	case "forge-graphite", "monochrome", "high-contrast":
		m.Theme = value.Theme
	case "obsidian-copper":
		// Migrate the older multicolour theme to the restrained single-accent palette.
		m.Theme = "forge-graphite"
	}
	if value.Motion == "full" || value.Motion == "reduced" || value.Motion == "off" {
		m.Motion = value.Motion
	}
	if value.Layout == "system" || value.Layout == "expanded" || value.Layout == "compact" {
		m.Layout = value.Layout
	} else if value.Layout == "tactical" {
		m.Layout = "system"
	} else if value.Layout == "dense" {
		m.Layout = "expanded"
	}
	m.Details = value.Details
}

func SavePreferences(m *Model) error {
	path := preferencePath()
	if err := os.MkdirAll(filepath.Dir(path), 0o700); err != nil {
		return err
	}
	data, err := json.MarshalIndent(preferences{
		Theme: m.Theme, Motion: m.Motion, Layout: m.Layout, Details: m.Details,
	}, "", "  ")
	if err != nil {
		return err
	}
	tmp := path + ".tmp"
	if err := os.WriteFile(tmp, append(data, '\n'), 0o600); err != nil {
		return err
	}
	if err := os.Chmod(tmp, 0o600); err != nil {
		return err
	}
	return os.Rename(tmp, path)
}

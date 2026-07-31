from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import os
from pathlib import Path
from typing import Any

import yaml

from nexus.config.defaults import DEFAULT_CONFIG
from nexus.config.models import NexusConfig
from nexus.constants import DEFAULT_CONFIG_PATH
from nexus.exceptions import ConfigurationError


@dataclass(slots=True)
class ConfigLoadReport:
    config: NexusConfig
    recovered: bool = False
    archived_path: Path | None = None
    warning: str | None = None


_LAST_REPORT: ConfigLoadReport | None = None


def ensure_default_config(path: Path = DEFAULT_CONFIG_PATH) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        _atomic_write(path, DEFAULT_CONFIG)
    return path


def _atomic_write(path: Path, payload: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(payload, encoding="utf-8")
    try:
        os.chmod(temporary, 0o600)
    except OSError:
        pass
    os.replace(temporary, path)


def _archive_corrupt(path: Path) -> Path:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    archived = path.with_name(f"{path.stem}.corrupt-{stamp}{path.suffix}")
    os.replace(path, archived)
    return archived


def _parse(path: Path) -> NexusConfig:
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(raw, dict):
        raise ValueError("configuration root must be a mapping")
    return NexusConfig.model_validate(raw)


def load_config_report(path: Path | None = None, *, recover: bool = True) -> ConfigLoadReport:
    path = path or DEFAULT_CONFIG_PATH
    if not path.exists():
        return ConfigLoadReport(NexusConfig())
    try:
        return ConfigLoadReport(_parse(path))
    except (OSError, yaml.YAMLError, TypeError, ValueError) as exc:
        if not recover:
            raise ConfigurationError(f"Invalid configuration at {path}: {exc}") from exc
        try:
            archived = _archive_corrupt(path)
            _atomic_write(path, DEFAULT_CONFIG)
        except OSError as archive_exc:
            raise ConfigurationError(f"Invalid configuration at {path}: {exc}; recovery failed: {archive_exc}") from archive_exc
        return ConfigLoadReport(
            NexusConfig(),
            recovered=True,
            archived_path=archived,
            warning=f"Invalid configuration was archived to {archived.name}; defaults were restored.",
        )


def load_config(path: Path | None = None) -> NexusConfig:
    global _LAST_REPORT
    _LAST_REPORT = load_config_report(path)
    return _LAST_REPORT.config


def get_last_load_report() -> ConfigLoadReport | None:
    return _LAST_REPORT


def inspect_config(path: Path = DEFAULT_CONFIG_PATH) -> dict[str, Any]:
    if not path.exists():
        return {"valid": True, "detail": "default configuration will be created on first save", "path": str(path)}
    try:
        _parse(path)
        return {"valid": True, "detail": str(path), "path": str(path)}
    except (OSError, yaml.YAMLError, TypeError, ValueError) as exc:
        return {"valid": False, "detail": f"{path}: {exc}", "path": str(path)}


def save_config(config: NexusConfig, path: Path | None = None) -> Path:
    path = path or DEFAULT_CONFIG_PATH
    payload = yaml.safe_dump(config.model_dump(mode="json"), sort_keys=False)
    if path.exists():
        backup = path.with_suffix(path.suffix + ".bak")
        try:
            backup.write_text(path.read_text(encoding="utf-8"), encoding="utf-8")
            os.chmod(backup, 0o600)
        except OSError:
            pass
    _atomic_write(path, payload)
    return path

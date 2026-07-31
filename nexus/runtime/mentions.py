from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re

from nexus.exceptions import WorkspaceError


_MENTION = re.compile(r"(?:^|\s)@([A-Za-z0-9_./+\-]+)")


@dataclass(frozen=True, slots=True)
class MentionedFile:
    path: str
    content: str
    truncated: bool

    def to_dict(self) -> dict[str, object]:
        return {"path": self.path, "content": self.content, "truncated": self.truncated}


def _inside(workspace: Path, candidate: Path) -> bool:
    try:
        candidate.relative_to(workspace)
        return True
    except ValueError:
        return False


def resolve_mentions(
    text: str,
    workspace: Path,
    *,
    max_files: int = 5,
    max_bytes_per_file: int = 64_000,
) -> list[MentionedFile]:
    workspace = workspace.resolve()
    seen: set[str] = set()
    resolved: list[MentionedFile] = []
    for raw in _MENTION.findall(text):
        if raw in seen:
            continue
        seen.add(raw)
        candidate = (workspace / raw).resolve()
        if not _inside(workspace, candidate):
            raise WorkspaceError(f"Context mention escapes the workspace: @{raw}")
        if not candidate.is_file():
            continue
        data = candidate.read_bytes()
        truncated = len(data) > max_bytes_per_file
        data = data[:max_bytes_per_file]
        if b"\x00" in data:
            continue
        try:
            content = data.decode("utf-8")
        except UnicodeDecodeError:
            continue
        resolved.append(
            MentionedFile(
                path=str(candidate.relative_to(workspace)),
                content=content,
                truncated=truncated,
            )
        )
        if len(resolved) >= max_files:
            break
    return resolved


def context_block(files: list[MentionedFile]) -> str:
    if not files:
        return ""
    sections = ["Authorised workspace context explicitly attached by the user:"]
    for item in files:
        suffix = " [truncated]" if item.truncated else ""
        sections.append(f"\n--- @{item.path}{suffix} ---\n{item.content}")
    return "\n".join(sections)

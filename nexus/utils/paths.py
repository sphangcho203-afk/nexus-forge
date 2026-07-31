from pathlib import Path
from nexus.exceptions import WorkspaceError

SECRET_NAMES = {".env", "id_rsa", "id_ed25519", "credentials.json", "secrets.yaml"}

def resolve_in_workspace(path: str | Path, workspace: Path, *, protect_secrets: bool = True) -> Path:
    base = workspace.resolve()
    candidate = (base / path).resolve() if not Path(path).is_absolute() else Path(path).resolve()
    try:
        candidate.relative_to(base)
    except ValueError as exc:
        raise WorkspaceError(f"Path escapes workspace: {path}") from exc
    if protect_secrets and (candidate.name in SECRET_NAMES or ".ssh" in candidate.parts):
        raise WorkspaceError(f"Protected secret path: {candidate.name}")
    return candidate

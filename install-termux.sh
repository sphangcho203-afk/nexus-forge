#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail
umask 077

VERSION="0.5.0-alpha.31"
ROOT="${HOME}/.nexus"
VENV_ROOT="${ROOT}/venvs"
STAMP="$(date +%Y%m%dT%H%M%S)-$$"
NEW_VENV="${VENV_ROOT}/${VERSION}-${STAMP}"
NEW_RUNTIME_BINARY="${NEW_VENV}/libexec/nexus-ui"
ACTIVE_VENV="${ROOT}/venv"
BIN_DIR="${ROOT}/bin"
NEW_BINARY="${BIN_DIR}/nexus-ui.new"
ACTIVE_BINARY="${BIN_DIR}/nexus-ui"
ROLLBACK_MARKER="${ROOT}/install-rollback-${VERSION}"
LAUNCHER_DIR="${PREFIX:-${HOME}/.local}/bin"
ACTIVE_LAUNCHER="${LAUNCHER_DIR}/nexus"
NEW_LAUNCHER="${LAUNCHER_DIR}/.nexus.new"

printf '
◆ NEXUS // INSTALL %s · TERMUX

' "$VERSION"
printf '01 PACKAGE // VERIFYING
'
printf '   The installer changes no account, provider, or workspace settings.
'
printf '   First-run setup opens inside the NEXUS interface after installation.
'
printf '02 ENVIRONMENT // CHECKING
'
PYTHON_COMMAND="$(command -v python 2>/dev/null || true)"
[ -n "$PYTHON_COMMAND" ] || { echo 'Python is required: pkg install python'; exit 1; }
HOST_PYTHON="$("$PYTHON_COMMAND" - <<'PYBASE'
import os
import sys
base = getattr(sys, '_base_executable', None) or sys.executable
print(os.path.realpath(base))
PYBASE
)"
[ -x "$HOST_PYTHON" ] || { echo 'Could not resolve a stable base Python interpreter.'; exit 1; }
case "$HOST_PYTHON" in
  "$ACTIVE_VENV"/*) echo 'Base Python unexpectedly resolves inside the active NEXUS runtime.'; exit 1 ;;
esac
command -v stty >/dev/null || { echo 'stty is required and normally comes with Termux coreutils.'; exit 1; }

"$HOST_PYTHON" - <<'PY'
import sys
if sys.version_info < (3, 11):
    raise SystemExit("NEXUS requires Python 3.11 or newer")
print("Python", sys.version.split()[0], "ready")
PY

mkdir -p "$ROOT" "$VENV_ROOT" "$BIN_DIR" "$LAUNCHER_DIR"
chmod 700 "$ROOT" "$VENV_ROOT" "$BIN_DIR" 2>/dev/null || true

WHEEL="$(find wheels -maxdepth 1 -type f -name 'nexus_termux_agent-0.5.0a31-py3-none-any.whl' -print -quit 2>/dev/null)"
[ -n "$WHEEL" ] || { echo 'Bundled Alpha.31 wheel is missing. Refusing a partial installation.'; exit 1; }

ARCH="$(uname -m)"
SOURCE_BINARY=""
case "$ARCH" in
  aarch64|arm64)
    [ -f bin/nexus-ui-android-arm64 ] && SOURCE_BINARY="bin/nexus-ui-android-arm64"
    [ -z "$SOURCE_BINARY" ] && [ -f bin/nexus-ui-linux-arm64 ] && SOURCE_BINARY="bin/nexus-ui-linux-arm64"
    ;;
  x86_64|amd64)
    [ -f bin/nexus-ui-linux-amd64 ] && SOURCE_BINARY="bin/nexus-ui-linux-amd64"
    ;;
esac
[ -n "$SOURCE_BINARY" ] || { echo "No verified NEXUS UI binary for architecture: $ARCH"; exit 1; }

AVAILABLE_KB="$(df -Pk "$HOME" | awk 'NR==2 {print $4}')"
if [ "${AVAILABLE_KB:-0}" -lt 131072 ]; then
  echo 'At least 128 MiB of free storage is required for a rollback-safe upgrade.'
  exit 1
fi

# Record the currently active runtime before staging. Existing dependency packages
# may be reused through a read-only .pth bridge, which keeps upgrades working even
# when the phone is temporarily offline.
PREVIOUS_LINK=""
PREVIOUS_VENV=""
ACTIVE_DEP_PATHS=""
REUSE_ACTIVE_DEPS=0
if [ -L "$ACTIVE_VENV" ]; then
  PREVIOUS_LINK="$(readlink "$ACTIVE_VENV")"
elif [ -e "$ACTIVE_VENV" ]; then
  PREVIOUS_VENV="${VENV_ROOT}/legacy-${STAMP}"
fi

if [ -x "$ACTIVE_VENV/bin/python" ] && "$ACTIVE_VENV/bin/python" - <<'PYCURRENT' >/dev/null 2>&1
import httpx, platformdirs, prompt_toolkit, rich, typer, yaml
PYCURRENT
then
  CURRENT_MM="$("$HOST_PYTHON" -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')"
  ACTIVE_MM="$("$ACTIVE_VENV/bin/python" -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')"
  if [ "$CURRENT_MM" = "$ACTIVE_MM" ]; then
    ACTIVE_DEP_PATHS="$("$ACTIVE_VENV/bin/python" - <<'PYPATHS'
import os
import site
import sys
seen = []
for raw in sys.path:
    if not raw:
        continue
    path = os.path.realpath(raw)
    if "site-packages" not in path or not os.path.isdir(path) or path in seen:
        continue
    seen.append(path)
own = os.path.realpath(site.getsitepackages()[0])
if len(seen) > 1 and own in seen:
    seen.remove(own)
for path in seen:
    print(path)
PYPATHS
)"
    [ -n "$ACTIVE_DEP_PATHS" ] && REUSE_ACTIVE_DEPS=1
  fi
fi

cleanup_stage() {
  rm -rf "$NEW_VENV"
  rm -f "$NEW_BINARY" "$NEW_LAUNCHER"
}
trap cleanup_stage EXIT

printf 'Staging Python runtime...\n'
rm -rf "$NEW_VENV"
"$HOST_PYTHON" -m venv --system-site-packages "$NEW_VENV"
NEW_SITE="$("$NEW_VENV/bin/python" -c 'import site; print(site.getsitepackages()[0])')"
DEPENDENCY_PTH="${NEW_SITE}/_nexus_previous_runtime.pth"

if ! "$NEW_VENV/bin/python" - <<'PYDEPS' >/dev/null 2>&1
import httpx, platformdirs, prompt_toolkit, rich, typer, yaml
PYDEPS
then
  if [ "$REUSE_ACTIVE_DEPS" -eq 1 ]; then
    printf '%s\n' "$ACTIVE_DEP_PATHS" > "$DEPENDENCY_PTH"
  fi
fi

if "$NEW_VENV/bin/python" - <<'PYDEPS' >/dev/null 2>&1
import httpx, platformdirs, prompt_toolkit, rich, typer, yaml
PYDEPS
then
  "$NEW_VENV/bin/python" -m pip install --disable-pip-version-check --upgrade --force-reinstall --no-deps "$WHEEL"
else
  echo 'Required Python packages are not available locally; attempting an online dependency install.'
  "$NEW_VENV/bin/python" -m pip install --disable-pip-version-check --upgrade "$WHEEL" || {
    echo 'Dependency installation failed. Connect to the internet or keep the previous NEXUS environment installed, then retry.' >&2
    exit 1
  }
fi

printf 'Staging native interface...\n'
mkdir -p "$(dirname "$NEW_RUNTIME_BINARY")"
install -m 755 "$SOURCE_BINARY" "$NEW_RUNTIME_BINARY"
# Compatibility copy for older launchers. The runtime-coupled copy is
# authoritative and is promoted with the Python environment.
install -m 755 "$SOURCE_BINARY" "$NEW_BINARY"
SH_BIN="$(command -v sh)"
cat > "$NEW_LAUNCHER" <<LAUNCHER
#!${SH_BIN}
exec "\$HOME/.nexus/venv/bin/nexus" "\$@"
LAUNCHER
chmod 755 "$NEW_LAUNCHER"

printf 'Validating staged release...\n'
"$NEW_VENV/bin/nexus" version | grep -qx "$VERSION"
"$NEW_VENV/bin/nexus" health --json >/dev/null
"$NEW_RUNTIME_BINARY" --version | grep -qx "$VERSION"
"$NEW_BINARY" --version | grep -qx "$VERSION"
"$NEW_VENV/bin/nexus" components --json | "$NEW_VENV/bin/python" -c 'import json,sys; data=json.load(sys.stdin); assert data["status"] == "verified"'
if command -v timeout >/dev/null; then
  NEXUS_CORE_PYTHON="$NEW_VENV/bin/python" NEXUS_PROVIDER=mock NEXUS_MODEL=nexus-mock \
    timeout 20 "$NEW_RUNTIME_BINARY" --protocol-smoke --workspace "$PWD" >/dev/null
fi

printf 'Committing upgrade atomically...\n'
rm -rf "$ROLLBACK_MARKER"
mkdir -p "$ROLLBACK_MARKER"
if [ -f "$ACTIVE_BINARY" ]; then
  cp -p "$ACTIVE_BINARY" "$ROLLBACK_MARKER/nexus-ui"
fi
if [ -f "$ACTIVE_LAUNCHER" ]; then
  cp -p "$ACTIVE_LAUNCHER" "$ROLLBACK_MARKER/nexus-launcher"
fi

rollback() {
  status=$?
  set +e
  echo 'Upgrade commit failed; restoring the previous NEXUS runtime.' >&2
  rm -f "$ACTIVE_VENV"
  if [ -n "$PREVIOUS_LINK" ]; then
    ln -s "$PREVIOUS_LINK" "$ACTIVE_VENV"
  elif [ -n "$PREVIOUS_VENV" ] && [ -e "$PREVIOUS_VENV" ]; then
    mv "$PREVIOUS_VENV" "$ACTIVE_VENV"
  fi
  if [ -f "$ROLLBACK_MARKER/nexus-ui" ]; then
    install -m 755 "$ROLLBACK_MARKER/nexus-ui" "$ACTIVE_BINARY"
  else
    rm -f "$ACTIVE_BINARY"
  fi
  if [ -f "$ROLLBACK_MARKER/nexus-launcher" ]; then
    install -m 755 "$ROLLBACK_MARKER/nexus-launcher" "$ACTIVE_LAUNCHER"
  else
    rm -f "$ACTIVE_LAUNCHER"
  fi
  rm -f "$NEW_BINARY" "$NEW_LAUNCHER"
  [ "${status:-1}" -ne 0 ] || status=1
  exit "$status"
}
trap rollback ERR INT TERM

if [ -L "$ACTIVE_VENV" ]; then
  rm -f "$ACTIVE_VENV"
elif [ -e "$ACTIVE_VENV" ]; then
  mv "$ACTIVE_VENV" "$PREVIOUS_VENV"
  if [ -f "$DEPENDENCY_PTH" ]; then
    OLD_PREFIX="$ACTIVE_VENV" NEW_PREFIX="$PREVIOUS_VENV" "$HOST_PYTHON" - "$DEPENDENCY_PTH" <<'PYREWRITE'
import os
import sys
from pathlib import Path
path = Path(sys.argv[1])
old = os.environ["OLD_PREFIX"].rstrip("/")
new = os.environ["NEW_PREFIX"].rstrip("/")
lines = []
for line in path.read_text(encoding="utf-8").splitlines():
    if line == old or line.startswith(old + "/"):
        line = new + line[len(old):]
    lines.append(line)
path.write_text("\n".join(lines) + "\n", encoding="utf-8")
PYREWRITE
    "$NEW_VENV/bin/python" - <<'PYDEPS' >/dev/null
import httpx, platformdirs, prompt_toolkit, rich, typer, yaml
PYDEPS
  fi
fi

ln -s "$NEW_VENV" "$ACTIVE_VENV"
mv "$NEW_BINARY" "$ACTIVE_BINARY"
mv "$NEW_LAUNCHER" "$ACTIVE_LAUNCHER"
"$ACTIVE_VENV/bin/nexus" version | grep -qx "$VERSION"
"$ACTIVE_VENV/libexec/nexus-ui" --version | grep -qx "$VERSION"
"$ACTIVE_BINARY" --version | grep -qx "$VERSION"
"$ACTIVE_LAUNCHER" version | grep -qx "$VERSION"
"$ACTIVE_LAUNCHER" components --json | "$ACTIVE_VENV/bin/python" -c 'import json,sys; data=json.load(sys.stdin); assert data["status"] == "verified"'

trap - ERR INT TERM
trap - EXIT
rm -rf "$ROLLBACK_MARKER"

printf 'Installing branded Termux typography (reversible)...\n'
"$ACTIVE_LAUNCHER" font install >/dev/null || printf 'Font activation was skipped; run: nexus font install\n'

printf '\n◆ NEXUS // INSTALLED\n'
printf 'User data was not replaced. Any previous Termux font was backed up.\n'
printf 'Launch: nexus\n'
printf 'First run: complete the guided interface setup with arrow keys and Enter.\n'
printf 'Health check: nexus health\n'
printf 'Safe repair: nexus repair\n'
printf 'Support bundle: nexus support\n'

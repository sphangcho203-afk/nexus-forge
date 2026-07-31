#!/usr/bin/env sh
set -eu
umask 077

NEXUS_VERSION="0.5.0-alpha.34"
NEXUS_PACKAGE_VERSION="0.5.0a34"
NEXUS_SOURCE_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)

if [ -n "${TERMUX_VERSION:-}" ] || [ -d "/data/data/com.termux/files/usr" ]; then
  exec "$NEXUS_SOURCE_DIR/install-termux.sh" "$@"
fi

cd "$NEXUS_SOURCE_DIR"
printf '
◆ NEXUS // INSTALL %s

' "$NEXUS_VERSION"
printf '01 PACKAGE // VERIFYING
'
printf '   Account, provider, and workspace choices are configured inside NEXUS on first launch.
'

NEXUS_SYSTEM=$(uname -s)
NEXUS_MACHINE=$(uname -m)
case "$NEXUS_SYSTEM" in
  Linux) NEXUS_PLATFORM="linux" ;;
  Darwin) NEXUS_PLATFORM="darwin" ;;
  *) echo "Unsupported desktop platform: $NEXUS_SYSTEM"; exit 1 ;;
esac
case "$NEXUS_MACHINE" in
  x86_64|amd64) NEXUS_ARCH="amd64" ;;
  arm64|aarch64) NEXUS_ARCH="arm64" ;;
  *) echo "Unsupported architecture: $NEXUS_MACHINE"; exit 1 ;;
esac

NEXUS_PYTHON=""
NEXUS_FALLBACK_PYTHON=""
for NEXUS_CANDIDATE_NAME in python3 python; do
  NEXUS_CANDIDATE=$(command -v "$NEXUS_CANDIDATE_NAME" 2>/dev/null || true)
  [ -n "$NEXUS_CANDIDATE" ] || continue
  if ! "$NEXUS_CANDIDATE" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)' 2>/dev/null; then
    continue
  fi
  [ -n "$NEXUS_FALLBACK_PYTHON" ] || NEXUS_FALLBACK_PYTHON="$NEXUS_CANDIDATE"
  if "$NEXUS_CANDIDATE" -c 'import httpx, platformdirs, prompt_toolkit, rich, typer, yaml' 2>/dev/null; then
    NEXUS_PYTHON="$NEXUS_CANDIDATE"
    break
  fi
done
[ -n "$NEXUS_PYTHON" ] || NEXUS_PYTHON="$NEXUS_FALLBACK_PYTHON"
[ -n "$NEXUS_PYTHON" ] || {
  echo 'Python 3.11 or newer is required.'
  exit 1
}
NEXUS_HOST_PYTHON=$("$NEXUS_PYTHON" - <<'PYBASE'
import os
import sys
base = getattr(sys, "_base_executable", None) or sys.executable
print(os.path.realpath(base))
PYBASE
)
NEXUS_DEP_PATHS=$("$NEXUS_PYTHON" - <<'PYPATHS'
import os
import sys
seen = []
for raw in sys.path:
    if not raw:
        continue
    path = os.path.realpath(raw)
    if not os.path.isdir(path):
        continue
    if "site-packages" not in path and "dist-packages" not in path:
        continue
    if path not in seen:
        seen.append(path)
for path in seen:
    print(path)
PYPATHS
)
"$NEXUS_HOST_PYTHON" - <<'PYVERSION'
import sys
if sys.version_info < (3, 11):
    raise SystemExit("NEXUS requires Python 3.11 or newer")
print(f"02 ENVIRONMENT // PYTHON {sys.version.split()[0]} READY")
PYVERSION

NEXUS_WHEEL="wheels/nexus_termux_agent-${NEXUS_PACKAGE_VERSION}-py3-none-any.whl"
NEXUS_NATIVE="bin/nexus-ui-${NEXUS_PLATFORM}-${NEXUS_ARCH}"
[ -f "$NEXUS_WHEEL" ] || {
  echo "Bundled wheel is missing: $NEXUS_WHEEL"
  exit 1
}
[ -f "$NEXUS_NATIVE" ] || {
  echo "Bundled native interface is missing: $NEXUS_NATIVE"
  exit 1
}

NEXUS_ROOT="${NEXUS_HOME:-${HOME}/.nexus}"
NEXUS_VENV_ROOT="$NEXUS_ROOT/venvs"
NEXUS_STAMP="$(date +%Y%m%dT%H%M%S)-$$"
NEXUS_NEW_VENV="$NEXUS_VENV_ROOT/${NEXUS_VERSION}-${NEXUS_STAMP}"
NEXUS_ACTIVE_VENV="$NEXUS_ROOT/venv"
NEXUS_BIN_DIR="${NEXUS_INSTALL_BIN:-${HOME}/.local/bin}"
NEXUS_LAUNCHER="$NEXUS_BIN_DIR/nexus"
NEXUS_LAUNCHER_NEW="$NEXUS_BIN_DIR/.nexus.new"
NEXUS_LINK_NEW="$NEXUS_ROOT/.venv.new"
NEXUS_COMPAT_UI="$NEXUS_ROOT/bin/nexus-ui"

mkdir -p "$NEXUS_VENV_ROOT" "$NEXUS_BIN_DIR" "$NEXUS_ROOT/bin"
chmod 700 "$NEXUS_ROOT" "$NEXUS_VENV_ROOT" "$NEXUS_ROOT/bin" 2>/dev/null || true

nexus_cleanup_install() {
  rm -rf "$NEXUS_NEW_VENV"
  rm -f "$NEXUS_LAUNCHER_NEW" "$NEXUS_LINK_NEW"
}
trap nexus_cleanup_install EXIT HUP INT TERM

printf '03 RUNTIME // STAGING\n'
"$NEXUS_HOST_PYTHON" -m venv --system-site-packages "$NEXUS_NEW_VENV"
NEXUS_STAGE_PYTHON="$NEXUS_NEW_VENV/bin/python"
if ! "$NEXUS_STAGE_PYTHON" - <<'PYDEPS' >/dev/null 2>&1
import httpx, platformdirs, prompt_toolkit, rich, typer, yaml
PYDEPS
then
  NEXUS_STAGE_SITE=$("$NEXUS_STAGE_PYTHON" -c 'import site; print(site.getsitepackages()[0])')
  if [ -n "$NEXUS_DEP_PATHS" ]; then
    printf '%s
' "$NEXUS_DEP_PATHS" > "$NEXUS_STAGE_SITE/_nexus_local_dependencies.pth"
  fi
fi
if "$NEXUS_STAGE_PYTHON" - <<'PYDEPS' >/dev/null 2>&1
import httpx, platformdirs, prompt_toolkit, rich, typer, yaml
PYDEPS
then
  printf '03 RUNTIME // LOCAL DEPENDENCIES READY
'
  "$NEXUS_STAGE_PYTHON" -m pip install --disable-pip-version-check --upgrade --force-reinstall --no-deps "$NEXUS_WHEEL"
else
  printf 'Local dependencies are incomplete; attempting an online dependency install.
'
  "$NEXUS_STAGE_PYTHON" -m pip install --disable-pip-version-check --upgrade "$NEXUS_WHEEL" || {
    echo 'Dependency installation failed. The previous NEXUS installation remains active.' >&2
    exit 1
  }
fi
mkdir -p "$NEXUS_NEW_VENV/libexec"
install -m 755 "$NEXUS_NATIVE" "$NEXUS_NEW_VENV/libexec/nexus-ui"

printf '04 INTEGRITY // VERIFYING\n'
"$NEXUS_NEW_VENV/bin/nexus" version | grep -qx "$NEXUS_VERSION"
"$NEXUS_NEW_VENV/libexec/nexus-ui" --version | grep -qx "$NEXUS_VERSION"
"$NEXUS_NEW_VENV/bin/nexus" components --json |
  "$NEXUS_STAGE_PYTHON" -c 'import json,sys; assert json.load(sys.stdin)["status"] == "verified"'
if command -v timeout >/dev/null 2>&1; then
  NEXUS_CORE_PYTHON="$NEXUS_STAGE_PYTHON" NEXUS_PROVIDER=mock NEXUS_MODEL=nexus-mock \
    timeout 20 "$NEXUS_NEW_VENV/libexec/nexus-ui" --protocol-smoke --workspace "$NEXUS_SOURCE_DIR" >/dev/null
fi

NEXUS_SHELL=$(command -v sh)
{
  printf '#!%s\n' "$NEXUS_SHELL"
  printf 'exec "%s/bin/nexus" "$@"\n' "$NEXUS_NEW_VENV"
} >"$NEXUS_LAUNCHER_NEW"
chmod 755 "$NEXUS_LAUNCHER_NEW"

if [ -L "$NEXUS_ACTIVE_VENV" ]; then
  rm -f "$NEXUS_ACTIVE_VENV"
elif [ -e "$NEXUS_ACTIVE_VENV" ]; then
  mv "$NEXUS_ACTIVE_VENV" "$NEXUS_VENV_ROOT/legacy-${NEXUS_STAMP}"
fi
ln -s "$NEXUS_NEW_VENV" "$NEXUS_LINK_NEW"
mv -f "$NEXUS_LINK_NEW" "$NEXUS_ACTIVE_VENV"
install -m 755 "$NEXUS_NATIVE" "$NEXUS_COMPAT_UI"
mv -f "$NEXUS_LAUNCHER_NEW" "$NEXUS_LAUNCHER"

"$NEXUS_LAUNCHER" version | grep -qx "$NEXUS_VERSION"
trap - EXIT HUP INT TERM

printf '\n◆ NEXUS // INSTALLED\n'
printf 'Launch from any repository: nexus\n'
printf 'First launch opens the guided NEXUS setup interface.\n'
printf 'Authorize an official account: nexus auth login codex\n'
case ":${PATH}:" in
  *":${NEXUS_BIN_DIR}:"*) ;;
  *) printf 'Add this directory to PATH: %s\n' "$NEXUS_BIN_DIR" ;;
esac

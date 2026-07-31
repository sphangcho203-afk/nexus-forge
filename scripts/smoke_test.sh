#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TMP_ROOT="$(mktemp -d)"
trap 'rm -rf "$TMP_ROOT"' EXIT
cd "$ROOT"
export PYTHONPATH="$ROOT${PYTHONPATH:+:$PYTHONPATH}"
export XDG_CONFIG_HOME="$TMP_ROOT/config"
export XDG_DATA_HOME="$TMP_ROOT/data"
python -m nexus --help >/dev/null
python -m nexus version | grep -q '0.5.0-alpha.25'
python -m nexus doctor --json >/dev/null
python -m nexus health --json | python -c 'import json,sys; assert json.load(sys.stdin)["status"] in {"pass","warning"}'
python -m nexus components --json | python -c 'import json,sys; assert json.load(sys.stdin)["status"] == "verified"'
python -m nexus models --provider mock --json >/dev/null
python -m nexus plan "inspect this repository" --provider mock --json >/dev/null
python -m nexus run "inspect this repository" --provider mock --model nexus-mock --json >/dev/null
SUPPORT_PATH="$(python -m nexus support | head -n 1)"
[ -f "$SUPPORT_PATH" ]
SMOKE_OUTPUT="$(
  NEXUS_CORE_PYTHON="$(command -v python)" NEXUS_PROVIDER=mock NEXUS_MODEL=nexus-mock \
    ./bin/nexus-ui-linux-amd64 --protocol-smoke --workspace "$ROOT"
)"
grep -q 'STREAMED=Mock provider received:' <<<"$SMOKE_OUTPUT"
grep -q 'SIDE=Mock provider received:' <<<"$SMOKE_OUTPUT"
printf 'NEXUS 0.5.0-alpha.25 smoke test passed\n'

#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail
TARGET="${HOME}/.nexus/venv"
if [ -d "$TARGET" ]; then rm -rf -- "$TARGET"; echo "Removed $TARGET"; else echo "NEXUS virtual environment not found"; fi

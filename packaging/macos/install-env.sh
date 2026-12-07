#!/bin/sh
# Creates the app's Python environment inside the bundle: uv downloads a standalone
# Python 3.12 and the pinned dependencies (requirements.txt). Run by the package's
# postinstall; run it again with sudo to repair an installation.
set -eu
RES="$(cd "$(dirname "$0")" && pwd)"
export UV_PYTHON_INSTALL_DIR="$RES/python" UV_NO_CONFIG=1 UV_NO_CACHE=1 \
       UV_PYTHON_PREFERENCE=only-managed UV_PYTHON_DOWNLOADS=automatic
pkill -f "$RES/venv/" 2>/dev/null || true
echo "Local Transcriptor: downloading Python 3.12 and the dependencies (~450 MB)…"
"$RES/uv" venv --seed --allow-existing --python 3.12 "$RES/venv"
WHEEL="$(ls "$RES"/wheels/local_transcriptor-*.whl | head -n1)"
"$RES/uv" pip install --python "$RES/venv/bin/python3" -r "$RES/requirements.txt" \
  --reinstall-package local-transcriptor "$WHEEL"

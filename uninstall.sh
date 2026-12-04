#!/usr/bin/env bash
# Remove a source install (keeps settings, models and transcripts).
#   ./uninstall.sh [--venv PATH] [--purge]     --purge also deletes models and settings
set -uo pipefail
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
VENV="$DATA/local-transcriptor/venv"; PURGE=0
while [[ $# -gt 0 ]]; do
  case "$1" in --venv) VENV="$2"; shift 2 ;; --purge) PURGE=1; shift ;; *) shift ;; esac
done
"$HOME/.local/bin/local-transcriptor-ctl" quit 2>/dev/null
"$VENV/bin/local-transcriptor" unintegrate 2>/dev/null   # GNOME shortcuts + autostart
rm -f "$HOME/.local/bin/local-transcriptor" "$HOME/.local/bin/local-transcriptor-ctl" \
      "$DATA/applications/local-transcriptor.desktop" "$DATA/icons/hicolor/scalable/apps/local-transcriptor.svg"
if [[ "$VENV" == "$DATA/local-transcriptor/venv" ]]; then rm -rf "$VENV"; else "$VENV/bin/pip" uninstall -y local-transcriptor >/dev/null 2>&1; fi
if ((PURGE)); then
  rm -rf "$DATA/local-transcriptor" "${XDG_CONFIG_HOME:-$HOME/.config}/local-transcriptor"
  echo "Local Transcriptor removed together with models and settings (transcripts are kept)."
else
  echo "Local Transcriptor uninstalled. Settings, models and transcripts were kept."
fi

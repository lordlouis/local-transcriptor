#!/usr/bin/env bash
# Install from source (current user, no sudo).
# For a system-wide install use the .deb package (packaging/build-deb.sh).
#
#   ./install.sh                          # own venv in ~/.local/share/local-transcriptor/venv
#   ./install.sh --venv ~/my-venv         # reuse an existing venv
#   ./install.sh --diarization            # + speaker identification (CPU torch)
#   ./install.sh --model whisper-small-int8-ov
#   ./install.sh --model-path ~/models/whisper-large-v3-turbo-int8-ov   # no download
#   ./install.sh --llm ollama --llm-model llama3.2:3b                   # LLM (default: detect)
#   ./install.sh --language es --replace-legacy --no-autostart --no-keys --dev
set -euo pipefail

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV="${XDG_DATA_HOME:-$HOME/.local/share}/local-transcriptor/venv"
DEV=0; AUTOSTART=1; KEYS=1
SETUP_ARGS=()

while [[ $# -gt 0 ]]; do
  case "$1" in
    --venv) VENV="$2"; shift 2 ;;
    --dev) DEV=1; shift ;;
    --no-autostart) AUTOSTART=0; shift ;;
    --no-keys) KEYS=0; shift ;;
    --diarization|--replace-legacy|--no-download) SETUP_ARGS+=("$1"); shift ;;
    --model|--model-path|--ecapa-path|--dictate-key|--meeting-key|--llm|--llm-provider|--llm-model|--language)
      SETUP_ARGS+=("$1" "$2"); shift 2 ;;
    -h|--help) sed -n '2,12p' "$0"; exit 0 ;;
    *) echo "Unknown option: $1"; exit 2 ;;
  esac
done
((AUTOSTART)) && SETUP_ARGS+=(--autostart)
((KEYS)) && SETUP_ARGS+=(--shortcuts)

say() { printf '\033[1;34m==>\033[0m %s\n' "$*"; }

# --- System packages (only reports; never uses sudo) ---------------------------
need=()
for pair in "pactl:pulseaudio-utils" "parec:pulseaudio-utils" "notify-send:libnotify-bin" "wl-copy:wl-clipboard"; do
  command -v "${pair%%:*}" >/dev/null || need+=("${pair#*:}")
done
python3 -c "import venv, ensurepip" 2>/dev/null || need+=("python3-venv")
if ((${#need[@]})); then
  echo "Missing system packages. Install them with:"
  echo "  sudo apt install $(printf '%s\n' "${need[@]}" | sort -u | tr '\n' ' ')"
  exit 1
fi

# --- Python environment --------------------------------------------------------
if [[ ! -x "$VENV/bin/python" ]]; then
  say "Creating virtual environment in $VENV"
  python3 -m venv "$VENV"
fi
"$VENV/bin/pip" install -q --disable-pip-version-check --upgrade pip
say "Installing Local Transcriptor and dependencies (OpenVINO, ONNX Runtime, PySide6)…"
if ((DEV)); then
  "$VENV/bin/pip" install -q --disable-pip-version-check -e "$SRC[npu,dev]"
else
  "$VENV/bin/pip" install -q --disable-pip-version-check "$SRC[npu]"
fi

# --- Launchers -----------------------------------------------------------------
BIN="$HOME/.local/bin"
APPS="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
ICONS="${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor/scalable/apps"
mkdir -p "$BIN" "$APPS" "$ICONS"
ln -sf "$VENV/bin/local-transcriptor" "$BIN/local-transcriptor"
ln -sf "$VENV/bin/local-transcriptor-ctl" "$BIN/local-transcriptor-ctl"
install -m644 "$SRC/data/local-transcriptor.svg" "$ICONS/local-transcriptor.svg"
sed "s|@BIN@|$BIN|g" "$SRC/data/local-transcriptor.desktop" > "$APPS/local-transcriptor.desktop"
update-desktop-database "$APPS" 2>/dev/null || true
case ":$PATH:" in *":$BIN:"*) ;; *) echo "Add $BIN to your PATH (e.g. in ~/.profile)";; esac

# --- Models, extras, LLM, shortcuts and autostart ------------------------------
say "Configuring (models, LLM, shortcuts, autostart)…"
# install.sh is a full install: fetch Whisper unless --no-download or --model-path was given
[[ " ${SETUP_ARGS[*]} " == *" --no-download "* ]] || SETUP_ARGS+=(--download)
PATH="$BIN:$PATH" "$VENV/bin/local-transcriptor" setup "${SETUP_ARGS[@]}"

say "Diagnostics:"
"$VENV/bin/local-transcriptor" doctor || true
say "Done. Open «Local Transcriptor» from Activities or run: local-transcriptor --show"

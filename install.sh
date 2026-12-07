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
# Package names per distro live in localtranscriptor/distro.py (apt, dnf, yum, zypper,
# pacman, apk); this script only decides which logical dependencies are missing.

# Logical dependency for each command the app needs (see distro.PACKAGES).
REQUIRED_COMMANDS=(
  "pactl:pulse"
  "parec:pulse"
  "notify-send:notify"
  "wl-copy:wl-clipboard"
)

# Prints the logical dependencies whose command is missing, one per line.
missing_dependencies() {
  local pair
  for pair in "${REQUIRED_COMMANDS[@]}"; do
    command -v "${pair%%:*}" >/dev/null || echo "${pair#*:}"
  done
  python3 -c "import venv, ensurepip" 2>/dev/null || echo "venv"
}

# Prints the install command for this distro's package manager.
install_hint() {
  python3 "$SRC/localtranscriptor/distro.py" install "$@"
}

check_system_packages() {
  command -v python3 >/dev/null || { echo "Python 3.11 or newer is required (python3 not found)."; exit 1; }
  local missing
  mapfile -t missing < <(missing_dependencies | sort -u)
  if ((${#missing[@]})); then
    echo "Missing system packages. Install them with:"
    echo "  $(install_hint "${missing[@]}")"
    exit 1
  fi
}

check_system_packages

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

# Local Transcriptor

*[Leer en español](README.es.md)*

**Fully local** dictation and meeting transcription for **Linux (Ubuntu, Debian and derivatives), Windows and macOS**. Speech recognition
runs on the **Intel NPU** (or GPU/CPU) with OpenVINO. The app has a tray icon, global
shortcuts, and writes meeting minutes with the LLM you already use: Goose, Ollama,
LM Studio, llama.cpp, any OpenAI-compatible API, or a CLI such as Claude Code, Antigravity, Gemini CLI or Codex.

| System | Installer | Whisper runs on |
|---|---|---|
| Ubuntu 22.04+, Debian 12+ and derivatives (Linux Mint, Pop!_OS, Zorin…), x86-64 | `.deb` | Intel NPU → GPU → CPU |
| Other Linux distros (Fedora, Arch, openSUSE…) | from source: `./install.sh` | Intel NPU → GPU → CPU |
| Windows 10/11 (x64) | `-setup.exe` | Intel NPU → GPU → CPU |
| macOS 12 or newer (Apple Silicon) | `.pkg` | CPU |

Download them from [Releases](https://github.com/lordlouis/local-transcriptor/releases). The Windows and
macOS versions are new in 0.2.0: CI installs and tests them on both systems, but they have had little use on
real machines yet, so please report what works and what doesn't.

The interface is available in English and Spanish.

## Features

| Feature | How |
|---|---|
| **Dictation** into any window | Press the global shortcut, speak, press it again. Phrases are transcribed *while* you speak, so the text appears almost instantly. It is typed with `dotool`/`ydotool` or copied to the clipboard. If this app's own window has the focus, the text is only shown there (typing into it would press its buttons). |
| **Meeting / system audio** | Records your microphone and the audio output (Meet, Teams, Zoom…). It identifies speakers and saves `~/Transcripts/meeting_*.md` live. Without headphones, phrases your mic only picked up from the speakers are filtered out. |
| **LLM minutes** | Detects which LLMs are installed and lists their providers and models. The summary streams in and replaces "Participant N" with real names. Besides the built-in minutes prompt (editable per language) you can create your own prompts and pick one in the window. |
| **Microphone off** | Detects software mute (key, GNOME), 0 % volume and hardware switches (dead signal). It blocks dictation, warns you and changes the tray icon. |
| **Audio and video files** | *File → Transcribe audio or video file* (Ctrl+T) or drop the file on the window: mp3, m4a, wav, ogg, mp4, mkv, webm, mov… (FFmpeg via PyAV, bundled). Transcribed as fast as the hardware allows, with speaker identification, progress and cancel. |
| **Edit transcripts** | Rename participants (also during a meeting: later phrases of that voice keep the name), edit the text live or afterwards with undo/redo, find and replace (Ctrl+F / Ctrl+H). |
| **Summary instructions** | A box above the summary takes extra instructions for the LLM (what the meeting was about, what to focus on, the format). They are sent with the transcript, also for the automatic summary, until you clear them. The summary has a copy button (Markdown). |
| **No waiting for the engine** | Dictations and meetings can start while the speech engine is still loading: the audio is kept and transcribed in order once it is ready. The window shows the progress and an estimate based on the previous load. |
| **Vocabulary** | *Preferences → Vocabulary*: names, acronyms and technical terms Whisper tends to write wrong. Whisper gets them with each phrase as preceding text and prefers those spellings (in a test with Spanish speech: 22 → 27 of 31 terms right); the summary uses them too, with an optional definition per term (`term: definition`). Whisper reads about 600 characters of terms (the tab says how many fit). The NPU pipeline cannot take a prompt (OpenVINO limit), so with device AUTO Whisper runs on the integrated GPU while the vocabulary has words, and on the NPU when it is empty: see [Hardware placement](#hardware-placement). Words that sound like common ones (e.g. Spanish «CLABE» / «clave») can still come out as the common word; the summary fixes them. |
| **Endpoint for other programs** | Optional OpenAI-compatible API on `http://127.0.0.1:8182/v1/audio/transcriptions`, so Open WebUI, scripts or other apps can use the same Whisper (local connections only). With an optional API key (*Preferences → System*), programs must send it as `Authorization: Bearer …`. |
| **Light on memory** | The local model (~2 GB) is freed after 15 idle minutes and loads again in seconds when needed. |
| **Clean text** | Whisper sometimes gets stuck repeating a word ("so, so, so, …") or invents stock phrases ("Thank you.") from noise. A phrase that loops is transcribed again without the vocabulary, and whatever still loops is cut to three repetitions. Each phrase can produce only as much text as its length allows. Stock phrases from the system audio are dropped while only your microphone has speech (the other side sending back a faint copy of your voice). |
| **Diagnostics log** | Next to each transcript, a `.log` with the same name: engine, device and settings, and per phrase its length, level, transcription time, retries and what was dropped and why. Attach it when you report a problem. |
| **Past transcripts** | *File → Open transcript* (also opens the `.txt` files from the old `transcribir_sistema.py`). |

## Hardware placement

| Workload | Device |
|---|---|
| Whisper (OpenVINO INT8) | AUTO: the NPU; the integrated GPU while the vocabulary has words; else CPU. A discrete NVIDIA GPU is not used by default (through OpenVINO it was slower than real time). The window shows the device in use. |
| Silero VAD | CPU, ONNX Runtime with 1 thread (~0.1 ms per 32 ms block) |
| ECAPA voice embeddings (optional) | CPU with limited threads, in parallel with the NPU |
| LLM | the chosen backend (llama.cpp/Ollama on a dGPU, cloud…) |

Measured on a Core Ultra 7 255H on AC power (13 Spanish phrases, large-v3-turbo INT8):

| Whisper on | Speed (× real time) | Extra energy per minute of audio | Memory | Vocabulary |
|---|---|---|---|---|
| NPU | 0.32 | ~120–200 J | 1.6 GB | not used |
| integrated GPU | 0.06 | ~65 J | 0.7–0.9 GB | used (27/31 terms) |
| CPU | 0.52 | ~530 J | 2.1 GB | used |

In a real meeting Whisper only works in bursts, so on either device it adds about 1–3 W to the laptop.

### Cloud services (for slower computers)

If local Whisper is slow on your computer, choose *Cloud service or server* in Preferences →
Speech to text, pick a provider and paste its key. For each provider the app shows what it costs,
how it uses your vocabulary, what happens to your audio, and a link to create the key.

| Provider | Free | Vocabulary | Notes |
|---|---|---|---|
| **Groq** (`whisper-large-v3-turbo`) | free plan, no card: about 2,000 phrases and 8 h of audio a day | yes (as local Whisper) | the fastest; the default choice |
| **Google Gemini** (`gemini-transcribe-1`) | free plan, no card: 300 phrases a day (about 1 h of meeting) | yes, up to 1,000 terms | on the free plan Google uses your audio to improve its products |
| **Deepgram** (`nova-3`) | US$200 of credit, no card | yes, up to 100 key terms | |
| **OpenAI** (`gpt-transcribe`) | paid only | yes (prompt) | |
| **Mistral** (Voxtral) | paid only | yes (context bias) | |
| Local server / Custom | — | if it accepts a prompt | any OpenAI-compatible `/v1/audio/transcriptions`, e.g. a Whisper server on this machine shared with other apps |

Limits and prices as published in December 2026. The app sends one request per phrase, so a
one-hour meeting is a few hundred requests. With an empty key field the provider's usual
variable is used (`GROQ_API_KEY`, `GEMINI_API_KEY`, `DEEPGRAM_API_KEY`…). *Test connection*
sends one second of silence; if the service fails, local Whisper takes over (when its model is
downloaded). With a cloud service, your audio is sent to that provider.

## LLM backends

Detection runs at startup, in the setup wizard, and with `local-transcriptor llm`.
*Automatic* picks the first available backend in this order:

| Backend | Detected when | Providers / models listed from |
|---|---|---|
| **Goose** | `goose` is installed | providers enabled in `~/.config/goose/config.yaml` and `custom_providers/`; models from each provider's config or `/models` |
| **Ollama** | the server answers on `$OLLAMA_HOST` or `127.0.0.1:11434` | `/api/tags` |
| **OpenAI-compatible API** | LM Studio (:1234), llama.cpp (:8080), vLLM (:8000), Jan (:1337), LiteLLM (:4000) or text-generation-webui (:5000) is running; or Goose custom providers, `OPENAI_API_KEY` / `OPENROUTER_API_KEY` / `GROQ_API_KEY`, or `llm.extra_providers` are configured | `/v1/models` |
| **CLI command** | an AI CLI is installed: `claude` (Claude Code), `agy` (Google Antigravity), `gemini` (Gemini CLI), `codex` (OpenAI Codex), `copilot` (GitHub Copilot), `cursor-agent` (Cursor), `qwen` (Qwen Code), `opencode`, `llm` or `aichat`; or a custom command is set. The prompt goes on stdin; CLIs that ignore stdin (Antigravity, Copilot, Cursor, opencode) are told to read it from a temporary file, so long meetings fit. In a custom command, `{prompt}` passes it as an argument and `{prompt_file}` as a file | the CLI's own model list when it has one (`agy models`, `llm models`…) |

The main window lets you switch backend, provider and model at any time. The ⟳
buttons detect backends or list models again.

## Installation

### Ubuntu, Debian and derivatives: .deb package (recommended)

Download the `.deb` from [Releases](https://github.com/lordlouis/local-transcriptor/releases) and run:

```bash
sudo apt install ./local-transcriptor_0.4.0_amd64.deb
```

The package is small (~15 MB): it carries the app, [uv](https://docs.astral.sh/uv/) and a list of pinned
dependency versions. While installing it downloads Python 3.12 and those dependencies (~550 MB, OpenVINO,
ONNX Runtime and Qt) into `/opt/local-transcriptor`, so it needs internet. If that step fails, retry with
`sudo dpkg-reconfigure local-transcriptor`. It works on Ubuntu 22.04 and newer, Debian 12 and newer, and distros based on them (it is tested on Ubuntu).

The first time you open Local Transcriptor, a wizard:

1. checks dependencies, NPU/GPU and permissions. **Fix everything** solves what it can in one step:
   NPU and typing access (a udev rule, no group change or new login), missing packages, the
   `ydotool` service, the tray icon extension and the Whisper download. It asks for your password once,
2. downloads the Whisper model you choose (or uses a folder you already have),
3. shows the detected LLMs so you can pick one,
4. offers to create the global shortcuts and autostart for your user.

Speaker identification is on by default, but its packages (CPU torch and torchaudio, ~1.2 GB) are not
in the installer: the first meeting offers to install them. It only installs that: it does not download Whisper. Pass `--ecapa-path` to reuse an ECAPA model you already have.

```bash
local-transcriptor setup --diarization [--ecapa-path ~/models/ecapa-voxceleb]
```

### Any Linux distro: from source (no sudo)

```bash
git clone https://github.com/lordlouis/local-transcriptor && cd local-transcriptor
./install.sh                          # venv in ~/.local/share/local-transcriptor/venv
./install.sh --venv ~/my-venv         # or reuse an existing venv
./install.sh --diarization --replace-legacy
./install.sh --model-path ~/models/whisper-large-v3-turbo-int8-ov   # no download
./install.sh --llm ollama --llm-model llama3.2:3b --language en
```

To uninstall, run `sudo apt remove local-transcriptor` or `./uninstall.sh [--purge]`.

### Windows and macOS

Download from [Releases](https://github.com/lordlouis/local-transcriptor/releases):

- **Windows 10/11 x64**: `LocalTranscriptor-<version>-windows-x64-setup.exe`. Installs for your user
  (no administrator rights) in `%LOCALAPPDATA%\Programs\Local Transcriptor`, with Start menu entries for
  the app and for *diagnostics* (`doctor`). Uninstall it from *Settings → Apps*.
- **macOS 12+ on Apple Silicon**: `LocalTranscriptor-<version>-macos-arm64.pkg`. Installs
  `/Applications/Local Transcriptor.app` and the `local-transcriptor` command in `/usr/local/bin`.
  To uninstall, delete the app and that link.

Like the `.deb`, both installers are small (~20 MB) and download Python 3.12 and the pinned dependencies
(~450 MB) while installing, so they need internet. Run `install-env.cmd` in the installation folder
(Windows) or `sudo "/Applications/Local Transcriptor.app/Contents/Resources/install-env.sh"` (macOS) to
repair an installation.

The installers are not signed. Windows SmartScreen shows "Windows protected your PC": click *More info →
Run anyway*. macOS blocks the package the first time: right-click it, choose *Open*, and confirm.

| | Windows | macOS |
|---|---|---|
| Whisper | NPU (Core Ultra, current Intel driver) → GPU → CPU | CPU (OpenVINO on Apple Silicon); prefer *Small* or *Medium* |
| System audio for meetings | WASAPI loopback of the default output | needs a virtual device such as [BlackHole](https://existential.audio/blackhole/) receiving the meeting audio (Multi-Output Device); without it, only the mic is recorded |
| Typing the dictation, global shortcuts | built in (Ctrl+Alt+D / Ctrl+Alt+R) | built in (Ctrl+Option+D / R); grant *Accessibility* in System Settings → Privacy & Security |
| Microphone mute detection | dead signal only | dead signal only; macOS asks for microphone access |
| Speaker identification | `local-transcriptor setup --diarization` (installs CPU torch, ~1.2 GB) | same, run with `sudo` |

CI builds each installer on GitHub's Windows and macOS runners and checks it there (unit tests, a silent
install, a selftest of the installed app that transcribes speech synthesized by the OS, a GUI launch and,
on Windows, the uninstall). Real microphones, system
audio, global shortcuts and typing are not available on those runners, so they are untested on real
hardware: please report what works.

### System requirements (Linux)

| Needed for | Package |
|---|---|
| Python ≥ 3.11 with venv (source install only) | `python3-venv` |
| PipeWire/PulseAudio (`pactl`, `parec`) | `pulseaudio-utils` |
| Notifications / clipboard | `libnotify-bin`, `wl-clipboard` |
| Tray icon on GNOME | `gnome-shell-extension-appindicator` (enabled) |
| Typing the dictation | [dotool](https://git.sr.ht/~geb/dotool) with access to `/dev/uinput` (types accents with your layout; build it from source), or `ydotool` with its service running (plain ASCII only: text with accents goes to the clipboard) |
| Intel NPU (optional) | [linux-npu-driver](https://github.com/intel/linux-npu-driver); access comes from the package's udev rule (or *Fix everything*) |
| An LLM (optional) | [Goose](https://block.github.io/goose), [Ollama](https://ollama.com), LM Studio, llama.cpp… |

`local-transcriptor doctor` checks all of this and tells you how to fix what is missing.

The package names above are Debian/Ubuntu's. `install.sh`, `doctor` and *Fix everything* detect your
package manager (apt, dnf, yum, zypper, pacman or apk) and use its names; they are listed in
`localtranscriptor/distro.py`, the one place to edit to support another distro family.

## Commands

```bash
local-transcriptor --show                # open the window
local-transcriptor doctor                # diagnostics
local-transcriptor llm                   # detected LLM backends, providers and models
local-transcriptor setup [--model ID] [--model-path PATH] [--download|--no-download] [--diarization [--ecapa-path PATH]] [--shortcuts] [--autostart]
                         [--replace-legacy] [--llm BACKEND] [--llm-provider P] [--llm-model M] [--language en|es]
local-transcriptor models                # Whisper model catalog
local-transcriptor mic-watch             # test microphone-off detection
local-transcriptor unintegrate           # remove shortcuts and autostart
local-transcriptor-ctl dictate|meeting|meeting-sysonly|summary|show|quit
local-transcriptor selftest [--wav F --expect W…]   # end-to-end check of a build (CI)
```

## Configuration

Everything is editable in *Settings → Preferences* and stored in
`~/.config/local-transcriptor/config.json`:

| Setting | Default |
|---|---|
| Interface language | system language (English or Spanish) |
| Whisper model / custom path / models folder | `whisper-large-v3-turbo-int8-ov` in `~/.local/share/local-transcriptor/models` |
| Device | AUTO (NPU; integrated GPU while the vocabulary has words; CPU) |
| Engine | Local (Whisper in the app) or server/API: provider, URL, API key, model, local fallback |
| Speech language | `es` (or auto-detect) |
| Free the model's memory when idle | after 15 minutes (`stt.unload_after_min`, 0 = never) |
| Vocabulary | `vocabulary`: one term per line |
| Endpoint for other programs | off; port 8182 (`api_server`, `api_port`) |
| Check for new versions | once a day (`check_updates`) |
| Microphone, speech threshold, silences, max segment | default source, 0.5, 0.8 s / 0.6 s, 25 s |
| Speaker labels | "You" / "System" (or "Tú" / "Sistema" for Spanish speech) |
| Dictation output and keyboard | type; layout detected from GNOME |
| LLM | Automatic (see [LLM backends](#llm-backends)) |
| Ollama URL, local server scan, custom CLI command, temperature | *LLM* tab |
| Extra OpenAI-compatible providers | `llm.extra_providers` in the JSON (`name`, `base_url`, `models`, `api_key_env`, `request_params`) |
| Per-model request fields (e.g. `"reasoning_effort": "low"` for reasoning models) | taken from Goose custom providers' `request_params`, or `request_params` in `llm.extra_providers` (`"*"` = every model) |
| Speaker identification in system audio | on (`diarization.enabled`); its packages install on first use |
| Automatic summary when a meeting ends | on (`llm.auto_summary`) |
| Echo filter: drop mic phrases that are only the speakers' sound | `audio.echo_filter` (`true`) |
| Prompts | built-in minutes: `~/.config/local-transcriptor/prompts/summary.<lang>.md`; your own: `prompts/custom.json` |
| Shortcuts and autostart | *System* tab |
| Transcripts folder | `~/Transcripts` (`~/Transcripciones` with a Spanish interface) |

Text written into transcripts, such as speaker labels, headings and the summary prompt,
follows the speech language, not the interface language.

Environment variables:

- `LOCALTRANSCRIPTOR_LANG`: forces the interface language.
- `LOCALTRANSCRIPTOR_MODEL_DIRS`: extra folders to search for models.
- `HF_ENDPOINT`: a Hugging Face mirror.
- `OLLAMA_HOST`: the Ollama server address.
- `XDG_CONFIG_HOME` / `XDG_DATA_HOME`: where settings and data are stored.

## Development and releases

```bash
make install-dev     # editable install with pytest
make test
make deb             # dist/local-transcriptor_<version>_amd64.deb
```

End-to-end tests feed synthetic voices into the app as microphone and system audio and run the real
Whisper on this machine (dictation, meetings with echo, five file formats, the endpoint, idle unload).
They are skipped unless enabled:

```bash
COQUI_TOS_AGREED=1 python tests/e2e/make_voices.py   # once: Coqui XTTS voices, ~5 minutes
LT_E2E=1 python -m pytest tests/e2e -v                # LT_E2E_MODEL=<folder> for another model
```

When you push a `vX.Y.Z` tag to GitHub, `.github/workflows/release.yml` runs the tests,
builds the `.deb` and the Windows and macOS installers, installs each one on its runner to test it,
and publishes them on the Releases page. The installers pin the dependency versions listed in
`packaging/requirements/`; regenerate them with `packaging/requirements/compile.sh` after changing
`pyproject.toml`.

### Translations

Source strings are English and are wrapped in `tr()` (imported as `_`). Translations
live in `localtranscriptor/locale/<lang>.py` as plain dictionaries.
`tests/test_i18n.py` fails if a string has no translation or its `{placeholders}`
differ. To add a language:

1. copy `es.py`,
2. register it in `i18n.LANGUAGES`,
3. add its texts to `transcript.CONTENT` and `llm/prompts.DEFAULTS`.

## Project layout

```
localtranscriptor/
  app.py            startup, tray, notifications, single instance
  controller.py     orchestrator (dictation, meeting, summary) with Qt signals
  i18n.py, locale/  translations (English source, Spanish catalog)
  audio/            parec capture, VAD, segmentation, microphone state
  stt/              OpenVINO Whisper (NPU/GPU/CPU) or HTTP; ECAPA diarization
  llm/              backends (Goose, Ollama, OpenAI-compatible, CLI), clients, prompts
  models.py         model catalog and Hugging Face downloads
  doctor.py         dependency diagnostics
  platforms.py      OS differences (paths, default shortcuts)
  desktop.py        autostart and shortcuts (GNOME, Windows registry, macOS LaunchAgent)
  hotkeys.py        in-app global shortcuts on Windows/macOS (pynput)
  ui/               window, LLM picker, preferences, wizard, tray, icons
packaging/          build-deb.sh, package scripts, pyinstaller/ (Windows and macOS builds)
```

MIT license. Includes `silero_vad.onnx` (MIT, Silero Team).

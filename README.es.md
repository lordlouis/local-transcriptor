# Local Transcriptor

*[Read in English](README.md)*

Dictado y transcripción de reuniones **100 % local** para **Linux (Ubuntu, Debian y derivados), Windows y macOS**. El reconocimiento de
voz corre en la **NPU de Intel** (o GPU/CPU) con OpenVINO. La app tiene icono en la
bandeja, atajos globales y genera minutas con el LLM que ya usas: Goose, Ollama,
LM Studio, llama.cpp, cualquier API compatible con OpenAI o una CLI como Claude Code, Antigravity, Gemini CLI o Codex.

| Sistema | Instalador | Whisper corre en |
|---|---|---|
| Ubuntu 22.04+, Debian 12+ y derivados (Linux Mint, Pop!_OS, Zorin…), x86-64 | `.deb` | NPU Intel → GPU → CPU |
| Otras distros Linux (Fedora, Arch, openSUSE…) | desde el código: `./install.sh` | NPU Intel → GPU → CPU |
| Windows 10/11 (x64) | `-setup.exe` | NPU Intel → GPU → CPU |
| macOS 12 o más reciente (Apple Silicon) | `.pkg` | CPU |

Descárgalos desde [Releases](https://github.com/lordlouis/local-transcriptor/releases). Las versiones de
Windows y macOS son nuevas en la 0.2.0: el CI las instala y prueba en ambos sistemas, pero todavía se han usado
poco en equipos reales, así que reporta lo que funcione y lo que no.

La interfaz está en inglés y en español.

## Funciones

| Función | Cómo |
|---|---|
| **Dictado** a cualquier ventana | Atajo global, hablas, atajo otra vez. Las frases se transcriben *mientras* hablas, así que el texto sale casi al instante. Se escribe con `dotool`/`ydotool` o se copia al portapapeles. |
| **Reunión / audio del sistema** | Captura tu micrófono y la salida de audio (Meet, Teams, Zoom…). Identifica hablantes y guarda `~/Transcripciones/reunion_*.md` en vivo. Sin audífonos, filtra las frases que tu micrófono solo captó de las bocinas. |
| **Minuta con LLM** | Detecta los LLM instalados y muestra sus proveedores y modelos. La minuta aparece en streaming y reemplaza "Participante N" por nombres reales. Además del prompt de minuta incluido (editable por idioma) puedes crear tus propios prompts y elegir uno en la ventana. |
| **Micrófono apagado** | Detecta mute por software (tecla, GNOME), volumen 0 % e interruptor físico (señal nula). Bloquea el dictado, avisa y cambia el icono. |
| **Transcripciones anteriores** | *Archivo → Abrir transcripción* (también abre los `.txt` del antiguo `transcribir_sistema.py`). |

## Reparto de hardware

| Carga | Dispositivo |
|---|---|
| Whisper (OpenVINO INT8) | NPU → iGPU → CPU (automático o elegido en Preferencias) |
| Silero VAD | CPU, ONNX Runtime con 1 hilo (~0,1 ms por bloque de 32 ms) |
| Huellas de voz ECAPA (opcional) | CPU con hilos limitados, en paralelo con la NPU |
| LLM | el sistema elegido (llama.cpp/Ollama en dGPU, nube…) |

En lugar de Whisper dentro de la app, el motor puede ser un **servidor o API** con el endpoint
`/v1/audio/transcriptions` compatible con OpenAI: un servidor Whisper en este equipo compartido
con otras apps (p. ej. `127.0.0.1:8181`, así la NPU carga el modelo una sola vez), o un servicio
en la nube (Groq, OpenAI, Mistral o cualquier URL). La API key puede ser la clave o el nombre de
la variable de entorno que la contiene (`GROQ_API_KEY`…). *Probar conexión* envía un segundo de
silencio; si el servidor falla, entra el Whisper local. Con una API en la nube, tu audio se
envía a ese proveedor.

## Sistemas LLM

La detección corre al iniciar, en el asistente y con `local-transcriptor llm`.
*Automático* elige el primero disponible en este orden:

| Sistema | Se detecta si | Proveedores / modelos salen de |
|---|---|---|
| **Goose** | `goose` está instalado | proveedores activos en `~/.config/goose/config.yaml` y `custom_providers/`; modelos de la config de cada proveedor o de `/models` |
| **Ollama** | el servidor responde en `$OLLAMA_HOST` o `127.0.0.1:11434` | `/api/tags` |
| **API compatible con OpenAI** | está corriendo LM Studio (:1234), llama.cpp (:8080), vLLM (:8000), Jan (:1337), LiteLLM (:4000) o text-generation-webui (:5000); o hay proveedores personalizados de Goose, `OPENAI_API_KEY` / `OPENROUTER_API_KEY` / `GROQ_API_KEY` o `llm.extra_providers` | `/v1/models` |
| **Comando CLI** | hay un CLI de IA instalado: `claude` (Claude Code), `agy` (Google Antigravity), `gemini` (Gemini CLI), `codex` (OpenAI Codex), `copilot` (GitHub Copilot), `cursor-agent` (Cursor), `qwen` (Qwen Code), `opencode`, `llm` o `aichat`; o configuraste un comando propio. El prompt va por stdin; a los CLI que ignoran stdin (Antigravity, Copilot, Cursor, opencode) se les pide leerlo de un archivo temporal, así que caben reuniones largas. En un comando propio, `{prompt}` lo pasa como argumento y `{prompt_file}` como archivo | la lista de modelos del propio CLI cuando la tiene (`agy models`, `llm models`…) |

En la ventana principal cambias sistema, proveedor y modelo cuando quieras. Los botones
⟳ vuelven a detectar sistemas o a consultar modelos.

## Instalación

### Ubuntu, Debian y derivados: paquete .deb (recomendada)

Descarga el `.deb` de [Releases](https://github.com/lordlouis/local-transcriptor/releases) y ejecuta:

```bash
sudo apt install ./local-transcriptor_0.2.0_amd64.deb
```

El paquete es ligero (~15 MB): trae la app, [uv](https://docs.astral.sh/uv/) y una lista de versiones fijas
de las dependencias. Al instalarse descarga Python 3.12 y esas dependencias (~550 MB: OpenVINO, ONNX
Runtime y Qt) en `/opt/local-transcriptor`, así que necesita internet. Si ese paso falla, reintenta con
`sudo dpkg-reconfigure local-transcriptor`. Funciona en Ubuntu 22.04 o más reciente, Debian 12 o más reciente y las distros basadas en ellos (está probado en Ubuntu).

La primera vez que abres Local Transcriptor, un asistente:

1. revisa dependencias, NPU/GPU y permisos. **Arreglar todo** resuelve lo que puede en un solo paso:
   acceso a la NPU y a la escritura (una regla udev, sin cambiar de grupo ni volver a iniciar sesión),
   paquetes faltantes, el servicio `ydotool`, la extensión del icono de bandeja y la descarga de Whisper.
   Pide tu contraseña una sola vez,
2. descarga el modelo Whisper que elijas (o usa una carpeta que ya tengas),
3. muestra los LLM detectados para que elijas uno,
4. ofrece crear los atajos globales y el autoarranque de tu usuario.

La identificación de hablantes es opcional e instala torch y torchaudio para CPU (~1,2 GB). Sólo
hace eso: no descarga Whisper. Con `--ecapa-path` reutilizas un modelo ECAPA que ya tengas.

```bash
local-transcriptor setup --diarization [--ecapa-path ~/modelos/ecapa-voxceleb]
```

### Cualquier distro Linux: desde el código fuente (sin sudo)

```bash
git clone https://github.com/lordlouis/local-transcriptor && cd local-transcriptor
./install.sh                          # venv en ~/.local/share/local-transcriptor/venv
./install.sh --venv ~/mi-venv         # o reutilizar un venv existente
./install.sh --diarization --replace-legacy
./install.sh --model-path ~/modelos/whisper-large-v3-turbo-int8-ov   # sin descargar
./install.sh --llm ollama --llm-model llama3.2:3b --language es
```

Para desinstalar: `sudo apt remove local-transcriptor` o `./uninstall.sh [--purge]`.

### Windows y macOS

Descarga desde [Releases](https://github.com/lordlouis/local-transcriptor/releases):

- **Windows 10/11 x64**: `LocalTranscriptor-<versión>-windows-x64-setup.exe`. Se instala para tu usuario
  (sin permisos de administrador) en `%LOCALAPPDATA%\Programs\Local Transcriptor`, con accesos en el menú
  Inicio para la app y para el *diagnóstico* (`doctor`). Se desinstala desde *Configuración → Aplicaciones*.
- **macOS 12+ con Apple Silicon**: `LocalTranscriptor-<versión>-macos-arm64.pkg`. Instala
  `/Applications/Local Transcriptor.app` y el comando `local-transcriptor` en `/usr/local/bin`.
  Para desinstalar, borra la app y ese enlace.

Igual que el `.deb`, ambos instaladores son ligeros (~20 MB) y descargan Python 3.12 y las dependencias
fijadas (~450 MB) durante la instalación, así que necesitan internet. Para reparar una instalación ejecuta
`install-env.cmd` en la carpeta de instalación (Windows) o
`sudo "/Applications/Local Transcriptor.app/Contents/Resources/install-env.sh"` (macOS).

Los instaladores no están firmados. Windows SmartScreen muestra «Windows protegió tu PC»: haz clic en *Más
información → Ejecutar de todas formas*. macOS bloquea el paquete la primera vez: haz clic derecho, elige
*Abrir* y confirma.

| | Windows | macOS |
|---|---|---|
| Whisper | NPU (Core Ultra, driver de Intel actual) → GPU → CPU | CPU (OpenVINO en Apple Silicon); mejor *Small* o *Medium* |
| Audio del sistema en reuniones | loopback WASAPI de la salida predeterminada | necesita un dispositivo virtual como [BlackHole](https://existential.audio/blackhole/) que reciba el audio de la reunión (Dispositivo de salida múltiple); sin él sólo se graba el micrófono |
| Escribir el dictado, atajos globales | integrado (Ctrl+Alt+D / Ctrl+Alt+R) | integrado (Ctrl+Option+D / R); da permiso de *Accesibilidad* en Ajustes del Sistema → Privacidad y seguridad |
| Detección de micrófono apagado | sólo señal nula | sólo señal nula; macOS pide acceso al micrófono |
| Identificación de hablantes | `local-transcriptor setup --diarization` (instala torch para CPU, ~1.2 GB) | igual, con `sudo` |

El CI construye cada instalador en los runners de Windows y macOS de GitHub y lo revisa ahí (pruebas, una
instalación silenciosa, un selftest de la app instalada que transcribe voz sintetizada por el sistema, el
arranque de la ventana y, en Windows, la desinstalación).
Esos runners no tienen micrófono, audio del sistema, atajos ni escritura reales, así que eso no está
probado en hardware real: reporta lo que funcione.

### Requisitos del equipo (Linux)

| Necesario para | Paquete |
|---|---|
| Python ≥ 3.11 con venv (sólo instalación desde el código) | `python3-venv` |
| PipeWire/PulseAudio (`pactl`, `parec`) | `pulseaudio-utils` |
| Notificaciones / portapapeles | `libnotify-bin`, `wl-clipboard` |
| Icono de bandeja en GNOME | `gnome-shell-extension-appindicator` (activada) |
| Escribir el dictado | [dotool](https://git.sr.ht/~geb/dotool) con acceso a `/dev/uinput` (escribe tildes y ñ con tu distribución; se compila desde el código), o `ydotool` con su servicio activo (solo ASCII: el texto con tildes se copia al portapapeles) |
| NPU Intel (opcional) | [linux-npu-driver](https://github.com/intel/linux-npu-driver); el acceso lo da la regla udev del paquete (o *Arreglar todo*) |
| Un LLM (opcional) | [Goose](https://block.github.io/goose), [Ollama](https://ollama.com), LM Studio, llama.cpp… |

`local-transcriptor doctor` revisa todo esto y dice cómo arreglar lo que falte.

Los nombres de paquetes de arriba son los de Debian/Ubuntu. `install.sh`, `doctor` y *Arreglar todo*
detectan tu gestor de paquetes (apt, dnf, yum, zypper, pacman o apk) y usan sus nombres; están en
`localtranscriptor/distro.py`, el único lugar que hay que editar para soportar otra familia de distros.

## Comandos

```bash
local-transcriptor --show                # abrir la ventana
local-transcriptor doctor                # diagnóstico
local-transcriptor llm                   # sistemas LLM, proveedores y modelos detectados
local-transcriptor setup [--model ID] [--model-path RUTA] [--download|--no-download] [--diarization [--ecapa-path RUTA]] [--shortcuts] [--autostart]
                         [--replace-legacy] [--llm SISTEMA] [--llm-provider P] [--llm-model M] [--language en|es]
local-transcriptor models                # catálogo de modelos Whisper
local-transcriptor mic-watch             # probar la detección de micrófono apagado
local-transcriptor unintegrate           # quitar atajos y autoarranque
local-transcriptor-ctl dictate|meeting|meeting-sysonly|summary|show|quit
local-transcriptor selftest [--wav F --expect W…]   # revisión de punta a punta de un build (CI)
```

## Configuración

Todo se edita en *Ajustes → Preferencias* y se guarda en
`~/.config/local-transcriptor/config.json`:

| Qué | Por defecto |
|---|---|
| Idioma de la interfaz | el del sistema (inglés o español) |
| Modelo Whisper / ruta propia / carpeta de modelos | `whisper-large-v3-turbo-int8-ov` en `~/.local/share/local-transcriptor/models` |
| Dispositivo | AUTO (NPU → GPU → CPU) |
| Motor | Local (Whisper en la app) o servidor/API: proveedor, URL, API key, modelo, respaldo local |
| Idioma del habla | `es` (o detección automática) |
| Micrófono, umbral de voz, silencios, fragmento máximo | fuente predeterminada, 0,5, 0,8 s / 0,6 s, 25 s |
| Etiquetas de hablantes | "Tú" / "Sistema" (o "You" / "System" si hablas en inglés) |
| Salida del dictado y teclado | escribir; distribución detectada de GNOME |
| LLM | Automático (ver [Sistemas LLM](#sistemas-llm)) |
| URL de Ollama, búsqueda de servidores locales, comando CLI propio, temperatura | pestaña *LLM* |
| Proveedores OpenAI-compatibles extra | `llm.extra_providers` en el JSON (`name`, `base_url`, `models`, `api_key_env`, `request_params`) |
| Campos extra por modelo (p. ej. `"reasoning_effort": "low"` para modelos de razonamiento) | se toman de los `request_params` de los proveedores personalizados de Goose, o de `request_params` en `llm.extra_providers` (`"*"` = todos los modelos) |
| Filtro de eco: descarta frases del micrófono que solo son el sonido de las bocinas | `audio.echo_filter` (`true`) |
| Prompts | minuta incluida: `~/.config/local-transcriptor/prompts/summary.<idioma>.md`; los tuyos: `prompts/custom.json` |
| Atajos y autoarranque | pestaña *Sistema* |
| Carpeta de transcripciones | `~/Transcripciones` (`~/Transcripts` con la interfaz en inglés) |

El texto que se escribe en las transcripciones (etiquetas, encabezados y prompt de la
minuta) sigue el idioma del habla, no el de la interfaz.

Variables de entorno:

- `LOCALTRANSCRIPTOR_LANG`: fuerza el idioma de la interfaz.
- `LOCALTRANSCRIPTOR_MODEL_DIRS`: carpetas extra donde buscar modelos.
- `HF_ENDPOINT`: espejo de Hugging Face.
- `OLLAMA_HOST`: dirección del servidor de Ollama.
- `XDG_CONFIG_HOME` / `XDG_DATA_HOME`: dónde se guardan la configuración y los datos.

## Desarrollo y releases

```bash
make install-dev     # instalación editable con pytest
make test
make deb             # dist/local-transcriptor_<versión>_amd64.deb
```

Al subir una etiqueta `vX.Y.Z` a GitHub, `.github/workflows/release.yml` corre las
pruebas, construye el `.deb` y los instaladores de Windows y macOS, instala cada uno en su runner para
probarlo y los publica en la página de Releases. Los instaladores fijan las versiones de dependencias de
`packaging/requirements/`; regenéralas con `packaging/requirements/compile.sh` después de cambiar
`pyproject.toml`.

Para agregar un idioma, consulta la sección *Translations* del [README en inglés](README.md#translations).

Licencia MIT. Incluye `silero_vad.onnx` (MIT, Silero Team).

"""Spanish catalog. Keys are the exact English strings passed to ``tr()``."""
ES: dict[str, str] = {}

# stt/engines.py, hardware.py, output.py
ES.update({
    "Could not load Whisper on {devices}: {error}": "No se pudo cargar Whisper en {devices}: {error}",
    "Remote STT service": "Servicio STT remoto",
    "OpenVINO not available": "OpenVINO no disponible",
    "{cpu} ({threads} threads) | {devices}": "{cpu} ({threads} hilos) | {devices}",
    "typed": "escrito",
    "copied to clipboard": "copiado al portapapeles",
    " and ": " y ",
    "no output method available": "sin salida disponible",
})

# audio/
ES.update({
    "No microphone": "Sin micrófono",
    "Microphone muted": "Micrófono silenciado",
    "Microphone volume at 0 %": "Volumen del micrófono en 0 %",
    "Microphone has no signal (hardware switch off?)": "Micrófono sin señal (¿interruptor físico apagado?)",
    "Microphone on ({volume} %)": "Micrófono activo ({volume} %)",
    "Energy (fallback)": "Energía (respaldo)",
})

# models.py
ES.update({
    "Large v3 Turbo INT8 · best accuracy/speed (recommended with NPU)": "Large v3 Turbo INT8 · mejor precisión/velocidad (recomendado con NPU)",
    "Medium INT8 · machines without NPU": "Medium INT8 · equipos sin NPU",
    "Small INT8 · light, modest CPU": "Small INT8 · ligero, CPU modesta",
    "Base INT8 · smallest, lower accuracy": "Base INT8 · mínimo, menor precisión",
    "SHA256 mismatch in {file}": "Suma SHA256 incorrecta en {file}",
    "Unknown model: {model}": "Modelo desconocido: {model}",
    "No valid OpenVINO model in {path}": "No hay un modelo OpenVINO válido en {path}",
})
ES.update({
    "Local Transcriptor: dictate": "Local Transcriptor: dictar",
    "Local Transcriptor: meeting": "Local Transcriptor: reunión",
})

# llm/
ES.update({
    "Command not found: {cmd}": "No se encontró el comando: {cmd}",
    "{cmd} exited with code {code}: {error}": "{cmd} terminó con código {code}: {error}",
    "{cmd} took longer than {minutes} minutes and was stopped.": "{cmd} tardó más de {minutes} minutos y se detuvo.",
    "optional": "opcional",
    "API key": "Clave de API",
    "If set, programs must send it as their API key (Authorization: Bearer …). Keeps out other users and sandboxed apps on this computer.": "Si la defines, los programas deben enviarla como su clave de API (Authorization: Bearer …). Deja fuera a otros usuarios y apps aisladas de esta computadora.",
    "This is an agent that can read files on this computer. The transcript is marked as data and the agent runs read-only where it allows it, but someone in the meeting could still try to give it orders. For meetings with outside people, an API or local model is safer.": "Es un agente que puede leer archivos de esta computadora. La transcripción va marcada como datos y el agente corre en modo de solo lectura donde lo permite, pero alguien en la reunión aún podría intentar darle órdenes. Para reuniones con personas externas es más seguro usar una API o un modelo local.",
    "Goose default": "Predeterminado de Goose",
    "Provider '{name}' has no base URL": "El proveedor '{name}' no tiene URL base",
    "Choose a model for {name}": "Elige un modelo para {name}",
    "Could not connect to {url}: {error}": "No se pudo conectar con {url}: {error}",
    "not installed": "no instalado",
    "default: {provider}": "predeterminado: {provider}",
    "{n} models at {url}": "{n} modelos en {url}",
    "installed but not running (ollama serve)": "instalado pero detenido (ollama serve)",
    "no server or API key found": "no se encontró servidor ni API key",
    "Unknown provider: {name}": "Proveedor desconocido: {name}",
    "Custom: {cmd}": "Personalizado: {cmd}",
    "no supported CLI found": "no se encontró ninguna CLI compatible",
    "No CLI command configured": "No hay comando CLI configurado",
    "Unknown LLM backend: {name}": "Sistema LLM desconocido: {name}",
    "Automatic": "Automático",
    "OpenAI-compatible API": "API compatible con OpenAI",
    "CLI command": "Comando CLI",
    "No LLM found. Install Goose or Ollama, start a local server, or configure one in Preferences.":
        "No se encontró ningún LLM. Instala Goose u Ollama, inicia un servidor local o configura uno en Preferencias.",
})

# controller.py
ES.update({
    "Loading speech engine…": "Cargando motor de voz…",
    "Ready · {engine}": "Listo · {engine}",
    "The speech model has not been downloaded": "Falta descargar el modelo de voz",
    "STT error: {error}": "Error STT: {error}",
    "Microphone off": "Micrófono apagado",
    "{state}. Dictation is not receiving audio.": "{state}. El dictado no está recibiendo voz.",
    "{state}. Turn it on to dictate.": "{state}. Actívalo para dictar.",
    "A meeting transcription is in progress.": "Hay una transcripción de reunión en curso.",
    "Dictation": "Dictado",
    "Listening… press the shortcut again to finish": "Escuchando… pulsa el atajo de nuevo para terminar",
    "No speech detected": "No se detectó voz",
    "Finish the current dictation first.": "Termina primero el dictado en curso.",
    "{state}. System audio will be transcribed; your voice is added once the mic is on.":
        "{state}. Se transcribirá el audio del sistema; tu voz se añadirá al activarlo.",
    "Recording meeting → {path}": "Grabando reunión → {path}",
    "Loading speaker identification (CPU)…": "Cargando identificación de hablantes (CPU)…",
    "Speaker identification ready": "Identificación de hablantes lista",
    "Speaker identification disabled: {error}": "Identificación de hablantes desactivada: {error}",
    "Voice embedding failed: {error}": "Huella de voz falló: {error}",
    "Processing pending segments…": "Procesando fragmentos pendientes…",
    "No speech was transcribed in the meeting": "Reunión sin voz transcrita",
    "Merged into {n} participants": "Consolidación: {n} participantes",
    "Meeting saved": "Reunión guardada",
    "There is no transcript to summarize": "No hay transcripción para resumir",
})

# doctor.py
ES.update({
    "Python 3.11 or newer is required": "Se requiere Python 3.11 o superior",
    "Acceleration": "Aceleración",
    "only a remote STT service will work": "sólo funcionará un servicio STT remoto",
    "Devices": "Dispositivos",
    "none": "ninguno",
    "available": "disponible",
    "no permission": "sin permiso",
    "OpenVINO cannot see it": "OpenVINO no la ve",
    "sudo usermod -aG render $USER  (then log in again)": "sudo usermod -aG render $USER  (y vuelve a iniciar sesión)",
    "Install the driver: {url}": "Instala el driver: {url}",
    "not detected; Whisper will use GPU or CPU": "no detectada; Whisper usará GPU o CPU",
    "If your CPU is a Core Ultra, install {url}": "Si tu CPU es Core Ultra instala {url}",
    "the energy detector will be used": "se usará el detector por energía",
    "Models": "Modelos",
    "custom path": "ruta propia",
    "local-transcriptor setup  (downloads ~{size} MB)": "local-transcriptor setup  (descarga ~{size} MB)",
    "Speaker identification": "Identificación de hablantes",
    "Sound server": "Servidor de sonido",
    "Desktop": "Escritorio",
    "sudo usermod -aG input $USER  and the dotool udev rule (80-dotool.rules)":
        "sudo usermod -aG input $USER  y la regla udev de dotool (80-dotool.rules)",
    "systemctl --user enable --now ydotool  (or the ydotoold service)":
        "systemctl --user enable --now ydotool  (o el servicio ydotoold)",
    "Type text ({tool})": "Escribir texto ({tool})",
    "no permission / service stopped": "sin permisos / servicio detenido",
    "text with accents or ñ is copied to the clipboard instead": "el texto con tildes o ñ se copia al portapapeles",
    "to type it, build dotool: {url}": "para escribirlo, compila dotool: {url}",
    "Type text": "Escribir texto",
    "dictation will only be copied to the clipboard": "el dictado sólo se copiará al portapapeles",
    "or build dotool: {url}": "o compila dotool: {url}",
    "Clipboard (wl-copy)": "Portapapeles (wl-copy)",
    "Notifications": "Notificaciones",
    "Tray icon (AppIndicator)": "Icono de bandeja (AppIndicator)",
    "in use": "en uso",
    "Install Goose ({goose}) or Ollama ({ollama})": "Instala Goose ({goose}) u Ollama ({ollama})",
    "{errors} errors, {warnings} warnings": "{errors} errores, {warnings} avisos",
})

# __main__.py
ES.update({
    "dependency check": "diagnóstico de dependencias",
    "model catalog": "catálogo de modelos",
    "detected LLM backends and models": "sistemas LLM y modelos detectados",
    "accelerators": "aceleradores",
    "microphone test": "prueba del micrófono",
    "remove shortcuts and autostart": "quita atajos y autoarranque",
    "prepare this machine": "prepara el equipo",
    "catalog id (local-transcriptor models)": "id del catálogo (local-transcriptor models)",
    "use an existing OpenVINO model at this path": "usar un modelo OpenVINO ya existente en esta ruta",
    "install CPU torch + speechbrain and fetch ECAPA": "instala torch CPU + speechbrain y baja ECAPA",
    "use an existing ECAPA model folder (with --diarization)": "usa una carpeta ECAPA existente (con --diarization)",
    "create GNOME global shortcuts": "crea atajos globales de GNOME",
    "repoint the dictar_global.sh shortcut": "reapunta el atajo de dictar_global.sh",
    "start with the session": "iniciar con la sesión",
    "do not download the Whisper model": "no descargar el modelo Whisper",
    "LLM backend for summaries (default: detect)": "sistema LLM para los resúmenes (por defecto: detectar)",
    "provider within the backend": "proveedor dentro del sistema",
    "model name": "nombre del modelo",
    "interface language": "idioma de la interfaz",
    "Shortcuts and autostart removed.": "Atajos y autoarranque eliminados.",
    "Unknown model: {model}. See: local-transcriptor models": "Modelo desconocido: {model}. Usa: local-transcriptor models",
    "No valid OpenVINO Whisper model in {path}": "No hay un modelo OpenVINO Whisper válido en {path}",
    "LLM for summaries": "LLM para los resúmenes",
    "Downloading {repo} (~{size} MB) to {path}": "Descargando {repo} (~{size} MB) en {path}",
    "done": "listo",
    "(not downloaded)": "(sin descargar)",
    "→ local-transcriptor setup --download, or --model-path FOLDER to use a copy you have":
        "→ local-transcriptor setup --download, o --model-path CARPETA para usar una copia que ya tengas",
    "download the Whisper model if it is missing, even when other options are given":
        "descarga el modelo Whisper si falta, aunque se den otras opciones",
    "Whisper model: {path} {state}": "Modelo Whisper: {path} {state}",
    "Downloading the ECAPA speaker identification model…": "Descargando modelo ECAPA de identificación de hablantes…",
    "GNOME not available: bind «local-transcriptor-ctl dictate|meeting» by hand":
        "GNOME no disponible: configura los atajos a mano con «local-transcriptor-ctl dictate|meeting»",
    "Old shortcuts repointed: {n}": "Atajos antiguos reapuntados: {n}",
    "Shortcuts: dictation {dictate} · meeting {meeting}": "Atajos: dictado {dictate} · reunión {meeting}",
    "Autostart: {path}": "Autoarranque: {path}",
    "OFF": "APAGADO",
    "ON": "ENCENDIDO",
    "Press the microphone key/switch to test. Ctrl+C to quit.":
        "Pulsa la tecla/interruptor de micrófono para probar. Ctrl+C para salir.",
})

# app.py, ui/tray.py, ui/widgets.py
ES.update({
    "A recording is in progress. Stop it and quit?": "Hay una grabación en curso. ¿Detenerla y salir?",
    "Dictation {how}": "Dictado {how}",
    "Summary ready": "Resumen listo",
    "LLM error": "Error del LLM",
    "Speech engine": "Motor de voz",
    "ready": "listo",
    "dictating…": "dictando…",
    "transcribing meeting": "transcribiendo reunión",
    "processing…": "procesando…",
    "Open window": "Abrir ventana",
    "Dictate": "Dictar",
    "Transcribe meeting / system": "Transcribir reunión / sistema",
    "Summarize the last meeting": "Resumir la última reunión",
    "Microphone: checking…": "Micrófono: comprobando…",
    "Preferences…": "Preferencias…",
    "Quit": "Salir",
    "Stop dictation": "Terminar dictado",
    "Stop meeting": "Detener reunión",
    "microphone off": "micrófono apagado",
    "voice {pct}%": "voz {pct}%",
})

# ui/main_window.py
ES.update({
    "Summary with LLM": "Resumen con LLM",
    "Detect installed LLMs again": "Volver a detectar los LLM instalados",
    "backend default": "predeterminado del sistema",
    "List the provider's models again": "Volver a consultar los modelos del proveedor",
    "Summarize automatically when the meeting ends": "Resumir automáticamente al terminar la reunión",
    "Run with": "Ejecutar con",
    "Provider": "Proveedor",
    "Model": "Modelo",
    "Detecting installed LLMs…": "Detectando los LLM instalados…",
    "No LLM found": "No se encontró ningún LLM",
    "Local transcription": "Transcripción local",
    "Include my microphone": "Incluir mi micrófono",
    "Engine: loading…": "Motor: cargando…",
    "Microphone": "Micrófono",
    "System": "Sistema",
    "Live transcript": "Transcripción en vivo",
    "Copy": "Copiar",
    "Generate summary": "Generar resumen",
    "Cancel": "Cancelar",
    "Open file": "Abrir archivo",
    "The summary will appear here while it is generated…": "El resumen aparecerá aquí mientras se genera…",
    "Accelerators: {devices}": "Aceleradores: {devices}",
    "&File": "&Archivo",
    "Open transcript to summarize…": "Abrir transcripción para resumir…",
    "Open transcripts folder": "Abrir carpeta de transcripciones",
    "Hide to tray": "Ocultar a la bandeja",
    "&Settings": "A&justes",
    "System diagnostics…": "Diagnóstico del equipo…",
    "Speech model and setup wizard…": "Modelo de voz y asistente…",
    "Engine: {name}": "Motor: {name}",
    "Engine: error": "Motor: error",
    "Recording · {file}": "Grabando · {file}",
    "Processing…": "Procesando…",
    "Transcript · {file}": "Transcripción · {file}",
    "Generating with {llm}…": "Generando con {llm}…",
    "Summary saved to {path}": "Resumen guardado en {path}",
    "Open transcript": "Abrir transcripción",
    "Transcripts (*.md *.txt)": "Transcripciones (*.md *.txt)",
    "The file has no lines formatted as [hh:mm:ss] [Speaker] text":
        "El archivo no contiene líneas con formato [hh:mm:ss] [Hablante] texto",
})

# ui/settings_dialog.py, ui/setup_dialog.py, app.py
ES.update({
    "Choose folder": "Elegir carpeta",
    "Preferences · {app}": "Preferencias · {app}",
    "empty = use the catalog model": "vacío = usar el modelo del catálogo",
    "auto-detect": "detectar automáticamente",
    "Whisper device": "Dispositivo Whisper",
    "Catalog model": "Modelo del catálogo",
    "Custom model path": "Ruta de modelo propio",
    "Models folder": "Carpeta de modelos",
    "If the model is not downloaded, {app} will offer to download it.":
        "Si el modelo no está descargado, {app} ofrecerá descargarlo.",
    "Speech language": "Idioma del habla",
    "Speech to text": "Voz a texto",
    "System default": "Predeterminado del sistema",
    "Identify speakers in system audio (CPU)": "Identificar hablantes del audio del sistema (CPU)",
    "Speech threshold (VAD)": "Umbral de voz (VAD)",
    "Silence that ends a phrase (meeting)": "Silencio para cortar frase (reunión)",
    "Silence that ends a phrase (dictation)": "Silencio para cortar frase (dictado)",
    "Maximum segment length": "Duración máxima de fragmento",
    "Dead signal = mic off after": "Señal nula = mic apagado tras",
    "CPU threads for VAD/embeddings": "Hilos de CPU para VAD/huellas",
    "Label for your voice": "Etiqueta de tu voz",
    "Label for system audio": "Etiqueta del audio del sistema",
    "Type into the active window": "Escribir en la ventana activa",
    "Copy to clipboard": "Copiar al portapapeles",
    "Both": "Ambos",
    "automatic (from GNOME)": "automático (según GNOME)",
    "Dictation output": "Salida del dictado",
    "Keyboard layout (dotool)": "Distribución de teclado (dotool)",
    "Transcripts folder": "Carpeta de transcripciones",
    "Dictation and files": "Dictado y archivos",
    "Look for local servers (LM Studio, llama.cpp, vLLM, Jan…)": "Buscar servidores locales (LM Studio, llama.cpp, vLLM, Jan…)",
    "Use API keys from ~/.config/goose/secrets.yaml for direct calls":
        "Usar API keys de ~/.config/goose/secrets.yaml para llamadas directas",
    "Ollama URL": "URL de Ollama",
    "Custom CLI command": "Comando CLI personalizado",
    "Temperature (APIs)": "Temperatura (APIs)",
    "More OpenAI-compatible providers: \"llm.extra_providers\" in config.json.":
        "Más proveedores compatibles con OpenAI: \"llm.extra_providers\" en config.json.",
    "System language": "Idioma del sistema",
    "Start with the session": "Iniciar con la sesión",
    "Start hidden in the tray": "Iniciar oculto en la bandeja",
    "Interface language": "Idioma de la interfaz",
    "Dictation shortcut": "Atajo de dictado",
    "Meeting shortcut": "Atajo de reunión",
    "Shortcuts are registered in GNOME (Settings → Keyboard). Empty = no shortcut.":
        "Los atajos se registran en GNOME (Configuración → Teclado). Vacío = sin atajo.",
    "GNOME not available: bind «local-transcriptor-ctl dictate» in your desktop.":
        "GNOME no disponible: asigna «local-transcriptor-ctl dictate» en tu escritorio.",
    "Restore default template": "Restaurar plantilla de fábrica",
    "The interface language changes after restarting {app}.": "El idioma de la interfaz cambia al reiniciar {app}.",
    "Component": "Componente",
    "Detail / fix": "Detalle / solución",
    "Diagnostics · {app}": "Diagnóstico · {app}",
    "Dependencies, accelerators and permissions on this machine:":
        "Estado de dependencias, aceleradores y permisos del equipo:",
    "Check again": "Volver a comprobar",
    "Set up {app}": "Configurar {app}",
    "Welcome to {app}": "Bienvenido a {app}",
    "Let's check this machine and download what is needed.": "Revisemos tu equipo y descarguemos lo necesario.",
    "The speech model is missing": "Falta el modelo de voz",
    "Download it or choose an existing one.": "Descárgalo o elige uno existente.",
    "Interface language (applies after restarting the app)": "Idioma de la interfaz (se aplica al reiniciar la app)",
    "Speech model (Whisper OpenVINO)": "Modelo de voz (Whisper OpenVINO)",
    "Use existing: {path}": "Usar existente: {path}",
    "Download": "Descargar",
    "Cancel download": "Cancelar descarga",
    "Use existing folder…": "Usar carpeta existente…",
    "LLM for summaries (detected on this machine)": "LLM para los resúmenes (detectado en este equipo)",
    "Start {app} with the session (hidden in the tray)": "Iniciar {app} con la sesión (oculto en la bandeja)",
    "Reuse your current dictar_global.sh shortcut ({key}) for {app}":
        "Reutilizar tu atajo actual de dictar_global.sh ({key}) para {app}",
    "Desktop integration": "Integración con el escritorio",
    "Finish": "Terminar",
    "OpenVINO Whisper model folder": "Carpeta del modelo Whisper OpenVINO",
    "That folder does not contain an OpenVINO Whisper model (openvino_encoder_model.xml / decoder / tokenizer missing).":
        "Esa carpeta no contiene un modelo Whisper OpenVINO (faltan openvino_encoder_model.xml / decoder / tokenizer).",
    "✔ Ready at {path}": "✔ Listo en {path}",
    "Will be saved to {path}": "Se guardará en {path}",
    "Download cancelled (it will resume where it stopped)": "Descarga cancelada (se reanudará donde quedó)",
    "Error: {error}": "Error: {error}",
})

# LLM: empty answers, reasoning models
ES.update({
    "Summary cancelled": "Resumen cancelado",
    "Summary failed: {error}": "Falló el resumen: {error}",
    "{model} hit its token limit before writing an answer.":
        "{model} llegó a su límite de tokens antes de escribir la respuesta.",
    "{model} is reasoning… {seconds} s": "{model} está razonando… {seconds} s",
    "{model} returned no text": "{model} no devolvió texto",
    "{model} returned no text (finish reason: {reason}).": "{model} no devolvió texto (motivo de fin: {reason}).",
    '{model} spent its whole token limit reasoning and wrote no answer. Lower its reasoning effort '
    '(request_params, e.g. "reasoning_effort": "low") or choose another model.':
        '{model} gastó todo su límite de tokens razonando y no escribió respuesta. Baja su esfuerzo de '
        'razonamiento (request_params, p. ej. "reasoning_effort": "low") o elige otro modelo.',
})

# Setup wizard opened from the menu
ES.update({
    "Speech model": "Modelo de voz",
    "Choose the Whisper model this app loads.": "Elige el modelo Whisper que carga la app.",
})

# Windows / macOS
ES.update({
    "Accessibility permission": "Permiso de Accesibilidad",
    "Audio capture failed": "Falló la captura de audio",
    "Connect a microphone or allow access in the system privacy settings":
        "Conecta un micrófono o permite el acceso en la privacidad del sistema",
    "Create global shortcuts: {dictate} dictation · {meeting} meeting":
        "Crear atajos globales: {dictate} dictado · {meeting} reunión",
    "Global shortcuts unavailable": "Atajos globales no disponibles",
    "If your CPU is a Core Ultra, update the Intel NPU driver: {url}":
        "Si tu CPU es Core Ultra, actualiza el driver de la NPU de Intel: {url}",
    "Install BlackHole ({url}) and send the meeting audio to it with a Multi-Output Device":
        "Instala BlackHole ({url}) y envíale el audio de la reunión con un Dispositivo de salida múltiple",
    "Install a loopback device such as BlackHole and send the meeting audio to it. Recording the microphone only.":
        "Instala un dispositivo de loopback como BlackHole y envíale el audio de la reunión. "
        "Se grabará sólo el micrófono.",
    "System Settings → Privacy & Security → Accessibility → enable {app}":
        "Ajustes del Sistema → Privacidad y seguridad → Accesibilidad → activa {app}",
    "System audio": "Audio del sistema",
    "System audio (WASAPI loopback)": "Audio del sistema (loopback WASAPI)",
    "System audio not available": "Audio del sistema no disponible",
    "Type text and global shortcuts (pynput)": "Escribir texto y atajos globales (pynput)",
    "macOS asks for the Accessibility permission the first time.":
        "macOS pide el permiso de Accesibilidad la primera vez.",
    "macOS cannot record other apps by itself; meetings record the mic only":
        "macOS no puede grabar otras apps por sí solo; las reuniones graban sólo el micrófono",
    "needed to record audio": "necesario para grabar audio",
    "needed to type the dictation and to use global shortcuts": "necesario para escribir el dictado y usar atajos globales",
    "no output device": "sin dispositivo de salida",
    "none found": "no se encontró ninguno",
    "{app} listens for these shortcuts while it runs. Empty = no shortcut.":
        "{app} escucha estos atajos mientras está abierta. Vacío = sin atajo.",
    '&Help':
        '&Ayuda',
    '(asks for your password once)':
        '(pide tu contraseña una sola vez)',
    '(default)':
        '(predeterminado)',
    'About {app}':
        'Acerca de {app}',
    'About {app}…':
        'Acerca de {app}…',
    'Asking for the administrator password…':
        'Pidiendo la contraseña de administrador…',
    'Can be fixed automatically: {items}':
        'Se puede arreglar automáticamente: {items}',
    'Copy details':
        'Copiar detalles',
    'Data and models':
        'Datos y modelos',
    'Delete':
        'Borrar',
    'Delete the prompt «{name}»?':
        '¿Borrar el prompt «{name}»?',
    'Details for bug reports:':
        'Detalles para reportar errores:',
    'Done.':
        'Listo.',
    'Fix everything':
        'Arreglar todo',
    'Fixing…':
        'Arreglando…',
    'License: {license}':
        'Licencia: {license}',
    'Local dictation and meeting transcription with Whisper on your NPU, GPU or CPU, and summaries with the LLM you choose. Your audio never leaves this computer.':
        'Dictado y transcripción de reuniones locales con Whisper en tu NPU, GPU o CPU, y resúmenes con el LLM que elijas. Tu audio nunca sale de esta computadora.',
    'Log out and back in to finish (tray icon).':
        'Cierra sesión y vuelve a entrar para terminar (icono de bandeja).',
    'Meeting minutes':
        'Minuta de reunión',
    'Name':
        'Nombre',
    'Name (for example: Action items, Interview notes)':
        'Nombre (por ejemplo: Pendientes, Notas de entrevista)',
    'New prompt':
        'Nuevo prompt',
    'New…':
        'Nuevo…',
    'Prompt':
        'Prompt',
    'Prompts':
        'Prompts',
    'Releases and updates':
        'Versiones y actualizaciones',
    'Rename prompt':
        'Renombrar prompt',
    'Rename…':
        'Renombrar…',
    'Report a problem':
        'Reportar un problema',
    'Settings':
        'Configuración',
    'Some fixes failed.':
        'Algunos arreglos fallaron.',
    'Source code':
        'Código fuente',
    'The administrator step failed: {error}':
        'Falló el paso de administrador: {error}',
    'The prompt is sent on stdin, as an argument with {prompt}, or as a file to read with {prompt_file}; {model} is replaced by the chosen model.':
        'El prompt se envía por stdin, como argumento con {prompt}, o como archivo a leer con {prompt_file}; {model} se reemplaza por el modelo elegido.',
    'The transcript is too long for {cmd}, which takes the prompt as an argument. Use a CLI that reads it from stdin (Claude Code, Gemini CLI, Codex…).':
        'La transcripción es demasiado larga para {cmd}, que recibe el prompt como argumento. Usa un CLI que lo lea por stdin (Claude Code, Gemini CLI, Codex…).',
    'Use {{transcript}} where the transcript goes (otherwise it is added at the end). Saved to {path}':
        'Usa {{transcript}} donde va la transcripción (si no, se agrega al final). Se guarda en {path}',
    'Version for transcripts in':
        'Versión para transcripciones en',
    'Version {version}':
        'Versión {version}',
    'What the LLM does with the transcript. Edit or add prompts in Preferences → Prompts.':
        'Qué hace el LLM con la transcripción. Edita o agrega prompts en Preferencias → Prompts.',
    'cancelled':
        'cancelado',
    '{cmd} is a .cmd script: the prompt cannot be passed safely as an argument on Windows.':
        '{cmd} es un script .cmd: en Windows el prompt no se puede pasar como argumento de forma segura.',
    'Change it in Preferences → System.': 'Cámbialo en Preferencias → Sistema.',
    'Dictate into the focused application': 'Dictar en la aplicación con foco',
    'Global shortcut: {key}.': 'Atajo global: {key}.',
    'No global shortcut is set.': 'No hay atajo global configurado.',
    'Transcribe the meeting or system audio': 'Transcribir la reunión o el audio del sistema',
    'no shortcut': 'sin atajo',
    # --- speech engine: server or API
    'API key': 'API key',
    'Could not connect to {url}': 'No se pudo conectar a {url}',
    'Custom': 'Personalizado',
    'Local STT server': 'Servidor STT local',
    'Local Whisper': 'Whisper local',
    'Local server (this machine)': 'Servidor local (este equipo)',
    'Local, in this app (recommended)': 'Local, en esta app (recomendado)',
    'Read from {env}: {state}': 'Se lee de {env}: {state}',
    'Sending one second of silence…': 'Enviando un segundo de silencio…',
    'Speech-to-text engine': 'Motor de voz a texto',
    'Test connection': 'Probar conexión',
    'The service answered {code}: {body}': 'El servicio respondió {code}: {body}',
    'The service did not answer in time': 'El servicio no respondió a tiempo',
    'Transcription runs on the service at {url}. A local model is optional: it is only used when that service fails.': 'La transcripción se hace en el servicio de {url}. Un modelo local es opcional: solo se usa si ese servicio falla.',
    'URL': 'URL',
    'Using a speech server': 'Usando un servidor de voz',
    "Whisper runs on this machine's NPU, GPU or CPU. The audio never leaves it.": 'Whisper corre en la NPU, GPU o CPU de este equipo. El audio no sale de él.',
    'as the server decides': 'el que decida el servidor',
    'found': 'encontrada',
    'not set': 'no definida',
    '✔ It works · answered in {ms} ms': '✔ Funciona · respondió en {ms} ms',
    "Preparing Whisper for the {device}: about 2 minutes, only after installing or updating · {elapsed}":
        "Preparando Whisper para la {device}: unos 2 minutos, solo tras instalar o actualizar · {elapsed}",
    "Preparing Whisper for the {device} took too long": "Preparar Whisper para la {device} tardó demasiado",
    'All files (*)':
        'Todos los archivos (*)',
    'Audio and video ({exts})':
        'Audio y video ({exts})',
    'Cancel file transcription':
        'Cancelar transcripción del archivo',
    'Cancelled':
        'Cancelado',
    'Cancelling…':
        'Cancelando…',
    'Check for new versions once a day (one anonymous request to GitHub)':
        'Buscar versiones nuevas una vez al día (una consulta anónima a GitHub)',
    'Check for updates':
        'Buscar actualizaciones',
    'Checking…':
        'Consultando…',
    'Could not check: {error}':
        'No se pudo consultar: {error}',
    'Download the installer':
        'Descargar el instalador',
    'Downloading torch and speechbrain (~{mb} MB)…':
        'Descargando torch y speechbrain (~{mb} MB)…',
    'Edit':
        'Editar',
    'Edit the transcript text (also while recording)':
        'Editar el texto de la transcripción (también mientras graba)',
    'Endpoint for other programs: {url}':
        'Endpoint para otros programas: {url}',
    'Engine: freed (loads when needed)':
        'Motor: liberado (se carga al usarlo)',
    'Find':
        'Buscar',
    'Find and replace (Ctrl+F, Ctrl+H)':
        'Buscar y reemplazar (Ctrl+F, Ctrl+H)',
    'Find…':
        'Buscar…',
    'Finish the current recording first.':
        'Termina primero la grabación en curso.',
    'Free memory when idle for':
        'Liberar memoria tras estar sin uso',
    'Install speaker identification (~{mb} MB)…':
        'Instalar identificación de hablantes (~{mb} MB)…',
    'Installed ✔':
        'Instalada ✔',
    'Let other programs on this computer use the speech engine':
        'Permitir que otros programas de esta computadora usen el motor de voz',
    'Local Whisper is set as the backup, but its model is not downloaded: if the service fails, phrases are lost. Download it in Preferences → Speech to text.':
        'Whisper local está como respaldo, pero su modelo no está descargado: si el servicio falla, se pierden frases. Descárgalo en Preferencias → Voz a texto.',
    'Match case':
        'Mayúsculas/minúsculas',
    'Next (Enter)':
        'Siguiente (Enter)',
    'No speech was found in the file':
        'No se encontró voz en el archivo',
    'Open the download page':
        'Abrir la página de descarga',
    'OpenAI-compatible API at http://127.0.0.1:{port}/v1 (audio/transcriptions), for example for Open WebUI, scripts or another dictation app. Only this computer can connect; requests wait their turn with dictation and meetings.':
        'API compatible con OpenAI en http://127.0.0.1:{port}/v1 (audio/transcriptions), por ejemplo para Open WebUI, scripts u otra app de dictado. Solo esta computadora puede conectarse; las peticiones esperan su turno con el dictado y las reuniones.',
    'Participants':
        'Participantes',
    'Participants…':
        'Participantes…',
    'Port':
        'Puerto',
    'Port {port} is in use; the endpoint for other programs was not started ({error}).':
        'El puerto {port} está ocupado; no se inició el endpoint para otros programas ({error}).',
    'Preferences → Audio → Install speaker identification':
        'Preferencias → Audio → Instalar identificación de hablantes',
    'Previous (Shift+Enter)':
        'Anterior (Shift+Enter)',
    'Ready: the next meeting tells the participants apart.':
        'Listo: la próxima reunión distinguirá a los participantes.',
    'Rename the participants':
        'Renombrar a los participantes',
    'Replace':
        'Reemplazar',
    'Replace all':
        'Reemplazar todo',
    'Replace with':
        'Reemplazar con',
    'Save edits':
        'Guardar cambios',
    'Speaker identification installed':
        'Identificación de hablantes instalada',
    'Speaker identification is turned on but not installed, so this meeting labels the system audio as «{system}». Install it now (~{mb} MB)? The meeting keeps recording meanwhile.':
        'La identificación de hablantes está activada pero no instalada, así que esta reunión etiqueta el audio del sistema como «{system}». ¿Instalarla ahora (~{mb} MB)? La reunión sigue grabando mientras tanto.',
    'Speech engine freed from memory after {n} minutes without use; it loads again when needed':
        'Motor de voz liberado de la memoria tras {n} minutos sin uso; se vuelve a cargar cuando haga falta',
    'Tells the participants apart in the system audio (Participant 1, 2…), on the CPU. Downloads torch and speechbrain (~{mb} MB) into your user folder: it is kept when {app} is updated and needs no administrator password.':
        'Distingue a los participantes en el audio del sistema (Participante 1, 2…), en la CPU. Descarga torch y speechbrain (~{mb} MB) en tu carpeta de usuario: se conserva al actualizar {app} y no pide contraseña de administrador.',
    'The ECAPA model could not be downloaded (exit {code})':
        'No se pudo descargar el modelo ECAPA (salida {code})',
    'The endpoint for other programs was not started: the speech engine is set to that same address, and it would call itself.':
        'No se inició el endpoint para otros programas: el motor de voz apunta a esa misma dirección y se llamaría a sí mismo.',
    'The file could not be read':
        'No se pudo leer el archivo',
    'The installation failed (exit {code})':
        'La instalación falló (salida {code})',
    'The model takes about 2 GB of memory. Freed, it loads again in a few seconds the next time you dictate or record; audio is captured meanwhile, nothing is lost.':
        'El modelo ocupa unos 2 GB de memoria. Liberado, se vuelve a cargar en unos segundos la próxima vez que dictes o grabes; el audio se captura mientras tanto, no se pierde nada.',
    'The speech engine is not loaded':
        'El motor de voz no está cargado',
    'The transcript has no participants yet.':
        'La transcripción aún no tiene participantes.',
    'There is no transcript yet.':
        'Aún no hay transcripción.',
    'Transcribe audio or video file':
        'Transcribir archivo de audio o video',
    'Transcribe audio or video file…':
        'Transcribir archivo de audio o video…',
    'Transcribing {file}…':
        'Transcribiendo {file}…',
    'Transcribing · {file}':
        'Transcribiendo · {file}',
    'Transcript saved':
        'Transcripción guardada',
    'Transcript saved to {path}':
        'Transcripción guardada en {path}',
    'Type the real name of each participant. While recording, later phrases of that voice get the new name too.':
        'Escribe el nombre real de cada participante. Si está grabando, las siguientes frases de esa voz también reciben el nombre nuevo.',
    'Version {version} is available.':
        'Está disponible la versión {version}.',
    'Version {version} is available. Download it from Help → About.':
        'Está disponible la versión {version}. Descárgala desde Ayuda → Acerca de.',
    'Vocabulary':
        'Vocabulario',
    'What is new':
        'Novedades',
    'Whisper reads the first {used} of {total} terms (it only takes a short text); put the ones it gets wrong most at the top. The LLM gets all of them.':
        'Whisper lee los primeros {used} de {total} términos (solo acepta un texto corto); pon arriba los que más escribe mal. El LLM los recibe todos.',
    'Whole words':
        'Palabras completas',
    'You have the latest version ({version}).':
        'Tienes la versión más reciente ({version}).',
    'never':
        'nunca',
    'optional; not installed':
        'opcional; no instalada',
    '{name} ({n} phrases)':
        '{name} ({n} frases)',
    '{n} replacements':
        '{n} reemplazos',
    '{pct}% · {done} of {total} · {speed}× · {left} left':
        '{pct}% · {done} de {total} · {speed}× · faltan {left}',
    '{total} terms.':
        '{total} términos.',
    '⬆ Version {version} available':
        '⬆ Versión {version} disponible',
    'Engine: loading · about {n} s left':
        'Motor: cargando · faltan unos {n} s',
    'Engine: loading · almost ready':
        'Motor: cargando · casi listo',
    'Engine: loading · {n} s':
        'Motor: cargando · {n} s',
    'Listening… The speech engine is still loading: your words are kept and typed once it is ready. Press the shortcut again to finish.':
        'Escuchando… El motor de voz aún se está cargando: lo que digas se guarda y se escribe en cuanto esté listo. Vuelve a pulsar el atajo para terminar.',
    'Recording. The speech engine is still loading: the audio is kept and the text appears as soon as it is ready.':
        'Grabando. El motor de voz aún se está cargando: el audio se guarda y el texto aparece en cuanto esté listo.',
    'The speech engine could not be loaded. Check Preferences → Speech to text.':
        'No se pudo cargar el motor de voz. Revisa Preferencias → Voz a texto.',
    'Waiting for the speech engine to transcribe the dictation…':
        'Esperando al motor de voz para transcribir el dictado…',
    'Whisper is set to the NPU, which does not accept the vocabulary: Whisper will not use it (the summary still does). To use it, choose AUTO or a GPU as the Whisper device in Speech to text.':
        'Whisper está configurado en la NPU, que no acepta el vocabulario: Whisper no lo usará (el resumen sí). Para usarlo, elige AUTO o una GPU como dispositivo de Whisper en Voz a texto.',
    'Whisper runs on the integrated GPU because the vocabulary has words: the NPU cannot use it. With an empty vocabulary it runs on the NPU.':
        'Whisper corre en la GPU integrada porque el vocabulario tiene palabras: la NPU no puede usarlo. Con el vocabulario vacío corre en la NPU.',
    'With these words, Whisper runs on the {gpu} instead of the NPU. With an empty list it goes back to the NPU.':
        'Con estas palabras, Whisper corre en la {gpu} en lugar de la NPU. Con la lista vacía vuelve a la NPU.',
    'Words that Whisper tends to write wrong: names of people and companies, acronyms, technical terms. Write one per line, spelled exactly as you want it in the transcript.\n\nHow it is used: together with each phrase of audio, {app} gives Whisper this list as text heard just before it. Whisper then prefers these spellings when it hears something that sounds alike, for example «PostgreSQL» instead of «post gres cual», or «Kubernetes» instead of «kaburn heats». It also catches pronunciations you never wrote down. It works in dictation, meetings and audio/video files, with local Whisper and with every cloud service in the list (Groq, Gemini, Deepgram, OpenAI, Mistral) and with servers that accept a prompt (faster-whisper). On a computer with an NPU, the device AUTO runs Whisper on the integrated GPU while this list has words (the NPU cannot take it; in tests the integrated GPU was also faster and used less energy), and on the NPU when it is empty.\n\nThe LLM also gets the list, so the summary writes the names correctly. Nothing in the transcript is replaced afterwards.':
        'Palabras que Whisper suele escribir mal: nombres de personas y empresas, siglas, términos técnicos. Escribe una por línea, tal como la quieres en la transcripción.\n\nCómo se usa: junto con cada frase de audio, {app} le pasa a Whisper esta lista como si fuera texto dicho justo antes. Así Whisper prefiere estas formas de escribir cuando oye algo parecido, por ejemplo «PostgreSQL» en vez de «post gres cual», o «Kubernetes» en vez de «kaburn heats». También corrige pronunciaciones que nunca anotaste. Funciona en dictado, reuniones y archivos de audio/video, con Whisper local y con todos los servicios en la nube de la lista (Groq, Gemini, Deepgram, OpenAI, Mistral) y con servidores que acepten un prompt (faster-whisper). En un equipo con NPU, el dispositivo AUTO corre Whisper en la GPU integrada mientras esta lista tenga palabras (la NPU no puede recibirla; en las pruebas la GPU integrada además fue más rápida y gastó menos energía), y en la NPU cuando está vacía.\n\nEl LLM también recibe la lista, para que el resumen escriba bien los nombres. Después no se reemplaza nada en la transcripción.',
    'You can start a dictation or a meeting now: the audio is recorded and transcribed as soon as the engine is ready.':
        'Ya puedes empezar un dictado o una reunión: el audio se graba y se transcribe en cuanto el motor esté listo.',
    'recording, text comes when ready':
        'grabando, el texto llega al estar listo',
    'vocabulary':
        'vocabulario',
    'Copy the summary (Markdown)':
        'Copiar el resumen (Markdown)',
    'Copy the transcript':
        'Copiar la transcripción',
    'Extra instructions for the summary (optional): who took part (e.g. «Participants: Ana, Luis, Marco»), what it was about, what to focus on…':
        'Instrucciones adicionales para el resumen (opcional): quiénes participaron (p. ej. «Participantes: Ana, Luis, Marco»), de qué trató, en qué enfocarse…',
    'Redo':
        'Rehacer',
    'Redo (Ctrl+Shift+Z)':
        'Rehacer (Ctrl+Mayús+Z)',
    'Sent to the LLM with the transcript, also for the automatic summary at the end of a meeting. Kept until you clear it.':
        'Se envían al LLM junto con la transcripción, también en el resumen automático al terminar una reunión. Se conservan hasta que las borres.',
    'Summary copied':
        'Resumen copiado',
    'Undo':
        'Deshacer',
    'Undo (Ctrl+Z)':
        'Deshacer (Ctrl+Z)',
    'shown in this window only (it had the focus)':
        'solo se muestra en esta ventana (tenía el foco)',
    'Where Whisper runs. AUTO uses the NPU, or the integrated GPU while the vocabulary has words. Change it only to compare devices or if one fails.':
        'Dónde corre Whisper. AUTO usa la NPU, o la GPU integrada mientras el vocabulario tenga palabras. Cámbialo solo para comparar dispositivos o si uno falla.',
    'Bigger models make fewer mistakes but load slower and use more memory. ✔ = already downloaded.':
        'Los modelos grandes se equivocan menos, pero cargan más lento y usan más memoria. ✔ = ya descargado.',
    'A Whisper model in OpenVINO format that you got yourself; it replaces the catalog model.':
        'Un modelo de Whisper en formato OpenVINO que conseguiste por tu cuenta; reemplaza al del catálogo.',
    'Where downloaded models are kept (1–2 GB each). Move it to a disk with more space if needed.':
        'Dónde se guardan los modelos descargados (1–2 GB cada uno). Muévelo a un disco con más espacio si hace falta.',
    'The language people speak. A fixed language is faster and more accurate; auto-detect suits meetings that mix languages.':
        'El idioma que se habla. Con un idioma fijo es más rápido y preciso; la detección automática sirve para reuniones que mezclan idiomas.',
    'After this long without use the model is freed (about 2 GB). It loads again by itself; audio is not lost.':
        'Tras este tiempo sin uso se libera el modelo (unos 2 GB). Vuelve a cargarse solo; no se pierde audio.',
    'The microphone for dictation and for your voice in meetings.':
        'El micrófono para el dictado y para tu voz en las reuniones.',
    'How sure the detector must be that someone is talking. Raise it if noise turns into text; lower it if quiet words are lost.':
        'Qué tan seguro debe estar el detector de que alguien habla. Súbelo si el ruido se vuelve texto; bájalo si se pierden palabras dichas en voz baja.',
    'The pause that closes a phrase in meetings. Longer: fewer, more complete phrases, but text shows up later.':
        'La pausa que cierra una frase en reuniones. Más larga: frases menos y más completas, pero el texto aparece después.',
    'The same while dictating; each phrase is transcribed as soon as it closes.':
        'Lo mismo al dictar; cada frase se transcribe en cuanto se cierra.',
    'A phrase that goes on without a pause is cut at this length. Whisper reads at most 30 s at a time.':
        'Una frase que sigue sin pausa se corta a esta duración. Whisper lee como máximo 30 s a la vez.',
    'If the microphone sends pure silence this long (muted or unplugged), {app} warns you.':
        'Si el micrófono manda silencio absoluto durante este tiempo (silenciado o desconectado), {app} te avisa.',
    'Tells apart the people heard in system audio (Participant 1, 2…); the summary then puts names on them. Uses the CPU and about 1 GB of packages.':
        'Distingue a las personas que se oyen en el audio del sistema (Participante 1, 2…); el resumen luego les pone nombre. Usa la CPU y cerca de 1 GB de paquetes.',
    'CPU cores for voice detection and speaker identification. More is faster, but leaves less for other programs.':
        'Núcleos de CPU para detectar voz e identificar participantes. Más es más rápido, pero deja menos para otros programas.',
    'The name on your own lines in the transcript.':
        'El nombre en tus propias líneas de la transcripción.',
    'The name on system-audio lines when speakers are not identified.':
        'El nombre en las líneas del audio del sistema cuando no se identifican participantes.',
    'Where dictated text goes. While a {app} window has the focus, nothing is typed: the text stays in that window.':
        'A dónde va el texto dictado. Mientras una ventana de {app} tenga el foco no se teclea nada: el texto se queda en esa ventana.',
    'Where transcripts and summaries are saved, as Markdown files.':
        'Dónde se guardan las transcripciones y resúmenes, como archivos Markdown.',
    'Change it only if Ollama runs on another port or computer.':
        'Cámbiala solo si Ollama corre en otro puerto o en otra computadora.',
    'At startup, look on this computer for OpenAI-compatible servers and offer them as providers.':
        'Al iniciar, busca en esta computadora servidores compatibles con OpenAI y los ofrece como proveedores.',
    'Any program that reads a prompt and prints the answer, for an LLM that is not in the list.':
        'Cualquier programa que lea un prompt e imprima la respuesta, para un LLM que no está en la lista.',
    'Lower: more literal summaries. Higher: freer wording. 0.2–0.4 suits minutes.':
        'Más baja: resúmenes más literales. Más alta: redacción más libre. 0.2–0.4 va bien para minutas.',
    'Lets {app} call OpenAI, Anthropic and others directly with the keys Goose already has, without going through Goose.':
        'Permite que {app} llame directamente a OpenAI, Anthropic y otros con las claves que Goose ya tiene, sin pasar por Goose.',
    'Language of windows and menus. Summaries follow the language spoken in the meeting.':
        'Idioma de ventanas y menús. Los resúmenes siguen el idioma que se habla en la reunión.',
    'Opens {app} when you log in, so the shortcuts work right away.':
        'Abre {app} al iniciar sesión, para que los atajos funcionen desde el principio.',
    'Starts in the tray without showing the window.':
        'Inicia en la bandeja sin mostrar la ventana.',
    'Only if typed text comes out with wrong characters (é, ñ, @): your keyboard layout, for example latam or es.':
        'Solo si el texto tecleado sale con caracteres equivocados (é, ñ, @): tu distribución de teclado, por ejemplo latam o es.',
    'Groq · free plan':
        'Groq · plan gratuito',
    'Google Gemini · free plan':
        'Google Gemini · plan gratuito',
    'Free plan without a card: about 2,000 phrases and 8 hours of audio a day, 20 phrases a minute. Paid: about US$0.04 per hour of audio.':
        'Plan gratuito sin tarjeta: unas 2,000 frases y 8 horas de audio al día, 20 frases por minuto. De pago: unos US$0.04 por hora de audio.',
    'Yes: the same as local Whisper.':
        'Sí: igual que Whisper local.',
    'Your audio goes to Groq to be transcribed.':
        'Tu audio se envía a Groq para transcribirlo.',
    'Free plan without a card: gemini-transcribe-1 takes 300 phrases a day (about one hour of meeting) and 30 a minute. Paid: about US$0.14 per hour of audio.':
        'Plan gratuito sin tarjeta: gemini-transcribe-1 acepta 300 frases al día (cerca de una hora de reunión) y 30 por minuto. De pago: unos US$0.14 por hora de audio.',
    'Yes: as its custom vocabulary (up to 1,000 terms).':
        'Sí: como su vocabulario personalizado (hasta 1,000 términos).',
    'On the free plan Google uses your audio to improve its products, and people may review it. On the paid plan it does not.':
        'En el plan gratuito Google usa tu audio para mejorar sus productos y puede revisarlo una persona. En el de pago no.',
    'US$200 of credit when you sign up, without a card: several hundred hours. Then about US$0.26 per hour of audio.':
        'US$200 de crédito al registrarte, sin tarjeta: varios cientos de horas. Después, unos US$0.26 por hora de audio.',
    'Yes: as key terms (up to 100; they add about US$0.08 per hour).':
        'Sí: como términos clave (hasta 100; suman unos US$0.08 por hora).',
    'Your audio goes to Deepgram to be transcribed.':
        'Tu audio se envía a Deepgram para transcribirlo.',
    'Paid only (no free plan): about US$0.27–0.36 per hour of audio.':
        'Solo de pago (sin plan gratuito): unos US$0.27–0.36 por hora de audio.',
    'Yes: as its prompt.':
        'Sí: como su prompt.',
    'Your audio goes to OpenAI to be transcribed.':
        'Tu audio se envía a OpenAI para transcribirlo.',
    'Paid only: the free plan does not include the API. About US$0.18 per hour of audio.':
        'Solo de pago: el plan gratuito no incluye la API. Unos US$0.18 por hora de audio.',
    'Yes: as its context bias list.':
        'Sí: como su lista de contexto (context bias).',
    'Your audio goes to Mistral to be transcribed.':
        'Tu audio se envía a Mistral para transcribirlo.',
    'Free: a Whisper server you run, for example faster-whisper or whisper.cpp.':
        'Gratis: un servidor Whisper que corres tú, por ejemplo faster-whisper o whisper.cpp.',
    'Yes, if the server accepts a prompt.':
        'Sí, si el servidor acepta un prompt.',
    'The audio stays on this machine.':
        'El audio no sale de esta computadora.',
    'Any service with the OpenAI endpoint /v1/audio/transcriptions.':
        'Cualquier servicio con el endpoint de OpenAI /v1/audio/transcriptions.',
    'Yes, if the service accepts a prompt.':
        'Sí, si el servicio acepta un prompt.',
    'Cloud service or server':
        'Servicio en la nube o servidor',
    'For computers where local Whisper is slow: a cloud service transcribes the audio. Several have a free plan; you only paste a key.':
        'Para computadoras donde Whisper local va lento: un servicio en la nube transcribe el audio. Varios tienen plan gratuito; solo pegas una clave.',
    'If the service fails, use local Whisper':
        'Si el servicio falla, usar Whisper local',
    'Needs the local model downloaded. On a slow computer the phrases take longer, but none is lost.':
        'Necesita el modelo local descargado. En una computadora lenta las frases tardan más, pero no se pierde ninguna.',
    'paste your key here (or leave it empty if {env} is set)':
        'pega aquí tu clave (o déjalo vacío si {env} está definida)',
    'paste your key here, if the service asks for one':
        'pega aquí tu clave, si el servicio la pide',
    'Cost':
        'Costo',
    '✘ Paste the key first. {where}':
        '✘ Primero pega la clave. {where}',
    '(sign in, create the key and paste it below)':
        '(inicia sesión, crea la clave y pégala abajo)',
    'Get one at {site}.':
        'Consíguela en {site}.',
    'Get a key at {site} →':
        'Obtener una clave en {site} →',
    'The service answered something that is not JSON':
        'El servicio respondió algo que no es JSON',
})

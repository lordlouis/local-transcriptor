"""Persistent settings (~/.config/local-transcriptor/config.json on Linux; see platforms.py)."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

from . import APP_ID
from .platforms import config_dir, data_dir
from .private import private_dir, write_private

CONFIG_DIR = config_dir(APP_ID)
CONFIG_FILE = CONFIG_DIR / "config.json"
DATA_DIR = data_dir(APP_ID)
PROMPTS_DIR = CONFIG_DIR / "prompts"

SAMPLE_RATE = 16000


@dataclass
class STTConfig:
    # local: Whisper loaded in this process. remote: a server or API (see stt/remote.py).
    # ("auto", from older versions, is migrated by stt.remote.migrate_auto.)
    backend: str = "local"  # local | remote
    # Catalog model (see models.py); downloaded into models_dir when missing.
    model_id: str = "whisper-large-v3-turbo-int8-ov"
    # Explicit path to an existing OpenVINO model (takes precedence over model_id).
    model_path: str = ""
    device: str = "AUTO"  # AUTO (NPU>GPU>CPU) | NPU | GPU | CPU
    # Server or API: preset id from stt/remote.py PROVIDERS, endpoint, model and API key.
    remote_provider: str = "groq"  # the first one offered: a free plan and the fastest
    remote_url: str = "http://127.0.0.1:8181/v1/audio/transcriptions"
    remote_model: str = ""  # "" = the preset's first model
    # The key itself, or the name of an environment variable (or Goose secret) holding it.
    remote_api_key: str = ""
    # If the server or API fails, transcribe with the local Whisper (when it is downloaded).
    fallback_local: bool = True
    unload_after_min: int = 15  # free the local model's memory after N idle minutes (0 = keep it loaded)
    language: str = "es"  # Whisper language code; "" = auto-detect


@dataclass
class AudioConfig:
    mic_source: str = ""  # "" = PipeWire default source
    system_sink: str = ""  # "" = default output (+ .monitor)
    vad_threshold: float = 0.5
    silence_sec: float = 0.8
    max_segment_sec: float = 25.0
    dictation_silence_sec: float = 0.6
    # Seconds of exact digital silence (all samples = 0) to consider the mic switched off.
    dead_signal_sec: float = 1.5
    echo_filter: bool = True  # drop mic segments that are only the speakers' echo
    mic_label: str = ""  # "" = "You"/"Tú" depending on the language
    system_label: str = ""  # "" = "System"/"Sistema"


@dataclass
class DiarizationConfig:
    enabled: bool = True
    # True once the user set "enabled" in Preferences. Versions before 0.3 turned it off by
    # themselves when the extra packages were missing; such configs are switched back on.
    user_set: bool = False
    speaker_threshold: float = 0.40
    # Measured on a real 4-person meeting: centroids from phrases of 3 s or more give the right count
    # for distances 0.60-0.65 (0.58 split the person with the shortest phrases in two).
    cluster_distance: float = 0.62
    model_dir: str = ""  # "" = <models_dir>/ecapa-voxceleb (downloaded on demand)


@dataclass
class LLMConfig:
    # auto | goose | ollama | openai | command   (see llm/backends.py)
    # auto = first available: Goose > Ollama > OpenAI-compatible server > CLI command.
    backend: str = "auto"
    provider: str = ""  # "" = the backend's default (e.g. the provider configured in Goose)
    model: str = ""
    auto_summary: bool = True
    prompt: str = "summary"  # id from llm/prompts.py: "summary" (minutes) or one of the user's prompts
    temperature: float = 0.3
    ollama_url: str = ""  # "" = $OLLAMA_HOST or http://127.0.0.1:11434
    # Probe well-known local OpenAI-compatible servers (LM Studio, llama.cpp, vLLM, Jan…).
    scan_local_servers: bool = True
    # Extra OpenAI-compatible providers: [{"name", "base_url", "models", "api_key_env"}]
    extra_providers: list = field(default_factory=list)
    # Custom CLI for the "command" backend: the prompt goes to stdin, or replaces {prompt}
    # (argument) or {prompt_file} (instruction to read it from a file). {model} is replaced.
    command: str = ""
    # Read API keys from ~/.config/goose/secrets.yaml (e.g. MYPROVIDER_API_KEY).
    use_goose_secrets: bool = True


@dataclass
class DictationConfig:
    # type = type it like a keyboard (dotool/ydotool); clipboard = copy; both
    output: str = "type"
    xkb_layout: str = ""  # "" = detect from GNOME (org.gnome.desktop.input-sources)
    xkb_variant: str = ""


@dataclass
class AppConfig:
    stt: STTConfig = field(default_factory=STTConfig)
    audio: AudioConfig = field(default_factory=AudioConfig)
    diarization: DiarizationConfig = field(default_factory=DiarizationConfig)
    llm: LLMConfig = field(default_factory=LLMConfig)
    dictation: DictationConfig = field(default_factory=DictationConfig)
    # Names and terms, one per line ("term" or "term: definition"): see vocabulary.py
    vocabulary: str = ""
    # OpenAI-compatible endpoint for other programs (server.py), on 127.0.0.1 only
    check_updates: bool = True  # ask GitHub once a day whether there is a newer release
    update_checked: float = 0.0  # time of the last check
    update_notified: str = ""  # last version announced in a notification (once per version)
    api_server: bool = False
    api_port: int = 8182
    api_token: str = ""  # optional key other programs must send (Authorization: Bearer …)
    ui_language: str = "auto"  # auto | en | es
    output_dir: str = ""  # "" = ~/Transcripts (English) or ~/Transcripciones (Spanish)
    models_dir: str = ""  # "" = ~/.local/share/local-transcriptor/models
    cpu_threads: int = 4  # threads for VAD / voice embeddings (leave CPU for the system)
    start_hidden: bool = True

    # ------------------------------------------------------------------
    @property
    def models_path(self) -> Path:
        return Path(self.models_dir).expanduser() if self.models_dir else DATA_DIR / "models"

    @property
    def ecapa_path(self) -> Path:
        d = self.diarization.model_dir
        return Path(d).expanduser() if d else self.models_path / "ecapa-voxceleb"

    @property
    def output_path(self) -> Path:
        if self.output_dir:
            return Path(self.output_dir).expanduser()
        from .i18n import language

        return Path.home() / ("Transcripciones" if language() == "es" else "Transcripts")

    @property
    def content_language(self) -> str:
        from .i18n import content_language

        return content_language(self.stt.language)

    @property
    def mic_label(self) -> str:
        from .transcript import content_text

        return self.audio.mic_label or content_text(self.content_language, "you")

    @property
    def system_label(self) -> str:
        from .transcript import content_text

        return self.audio.system_label or content_text(self.content_language, "system")

    @staticmethod
    def exists() -> bool:
        return CONFIG_FILE.exists()

    @classmethod
    def load(cls) -> "AppConfig":
        cfg = cls()
        if CONFIG_FILE.exists():
            try:
                _merge(cfg, json.loads(CONFIG_FILE.read_text(encoding="utf-8")))
                if not cfg.diarization.enabled and not cfg.diarization.user_set:
                    cfg.diarization.enabled = True  # turned off by an older version, not by the user
                if cfg.diarization.cluster_distance == 0.58:  # the old default, saved by every older version
                    cfg.diarization.cluster_distance = DiarizationConfig.cluster_distance
            except (json.JSONDecodeError, OSError) as exc:  # corrupt config: keep defaults
                print(f"[{APP_ID}] invalid config, using defaults: {exc}")
        return cfg

    def save(self) -> None:
        # It holds API keys (remote_api_key, providers' api_key): only the user may read it.
        private_dir(CONFIG_DIR)
        tmp = CONFIG_FILE.with_suffix(".tmp")
        write_private(tmp, json.dumps(asdict(self), indent=2, ensure_ascii=False))
        tmp.replace(CONFIG_FILE)


def _merge(obj, data: dict) -> None:
    for f in fields(obj):
        if f.name not in data:
            continue
        cur = getattr(obj, f.name)
        val = data[f.name]
        if hasattr(cur, "__dataclass_fields__") and isinstance(val, dict):
            _merge(cur, val)
        else:
            setattr(obj, f.name, val)

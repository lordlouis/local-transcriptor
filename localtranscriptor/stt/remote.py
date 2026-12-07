"""Speech to text on a server or API: any OpenAI-compatible ``/v1/audio/transcriptions``.

The request is ``multipart/form-data`` with ``file`` and ``model`` (plus ``language``),
authenticated with ``Authorization: Bearer <key>`` when a key is set.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass

from ..i18n import tr as _

LOCAL_SERVER_URL = "http://127.0.0.1:8181/v1/audio/transcriptions"


@dataclass(frozen=True)
class STTProvider:
    id: str
    label: str
    url: str
    models: tuple[str, ...]
    key_env: str = ""  # usual environment variable for its key ("" = no key needed)


def providers() -> list[STTProvider]:
    # Built on each call so the labels follow the interface language.
    return [
        STTProvider("local-server", _("Local server (this machine)"), LOCAL_SERVER_URL, ()),
        STTProvider("groq", "Groq", "https://api.groq.com/openai/v1/audio/transcriptions",
                    ("whisper-large-v3-turbo", "whisper-large-v3"), "GROQ_API_KEY"),
        STTProvider("openai", "OpenAI", "https://api.openai.com/v1/audio/transcriptions",
                    ("gpt-4o-mini-transcribe", "gpt-4o-transcribe", "whisper-1"), "OPENAI_API_KEY"),
        STTProvider("mistral", "Mistral (Voxtral)", "https://api.mistral.ai/v1/audio/transcriptions",
                    ("voxtral-mini-latest",), "MISTRAL_API_KEY"),
        STTProvider("custom", _("Custom"), "", ()),
    ]


def provider(pid: str) -> STTProvider:
    return next((p for p in providers() if p.id == pid), providers()[-1])


_ENV_NAME = re.compile(r"^[A-Z][A-Z0-9_]*$")


def resolve_key(value: str) -> str:
    """The API key: the value itself, or the variable it names (environment, then Goose secrets)."""
    value = value.strip()
    if not value or not _ENV_NAME.match(value):
        return value
    if os.environ.get(value):
        return os.environ[value]
    try:
        from ..llm.providers import GOOSE_DIR, _yaml

        secret = _yaml(GOOSE_DIR / "secrets.yaml").get(value)
    except Exception:  # noqa: BLE001 - no Goose, no YAML module…
        secret = None
    return str(secret) if secret else ""


def is_env_name(value: str) -> bool:
    return bool(_ENV_NAME.match(value.strip()))


def model_for(stt_cfg) -> str:
    return stt_cfg.remote_model or next(iter(provider(stt_cfg.remote_provider).models), "") or "whisper"


def migrate_auto(stt_cfg) -> bool:
    """Older versions used "auto": the server at remote_url if it answered, else local Whisper.

    Make that choice explicit once. Returns True if the config changed.
    """
    if stt_cfg.backend not in ("local", "remote"):
        from .engines import RemoteWhisper

        stt_cfg.backend = "remote" if RemoteWhisper.is_alive(stt_cfg.remote_url) else "local"
        stt_cfg.remote_provider = "local-server" if stt_cfg.remote_url == LOCAL_SERVER_URL else "custom"
        return True
    return False


# Pasted into any assistant to pick a cloud provider.
HELP_PROMPT = {
    "es": (
        "Necesito un servicio de voz a texto (speech-to-text) en la nube compatible con el endpoint de OpenAI "
        "`POST /v1/audio/transcriptions` (multipart con `file` y `model`, autenticación `Authorization: Bearer`). "
        "Lo usaré para dictado y transcripción de reuniones en español e inglés, en fragmentos cortos de 2 a 30 "
        "segundos. Dame una tabla con los proveedores actuales que lo ofrezcan, con: URL exacta del endpoint, "
        "nombres de modelo vigentes, precio por minuto u hora, cuota gratuita y sus límites (peticiones por minuto "
        "y por día), y qué hacen con el audio (si lo guardan o lo usan para entrenar). Indica cuáles modelos han "
        "sido anunciados para retiro. Recomiéndame uno para uso personal de bajo costo y uno para máxima privacidad."
    ),
    "en": (
        "I need a cloud speech-to-text service compatible with OpenAI's `POST /v1/audio/transcriptions` endpoint "
        "(multipart with `file` and `model`, `Authorization: Bearer` authentication). I will use it for dictation "
        "and meeting transcription in English and Spanish, in short chunks of 2 to 30 seconds. Give me a table of "
        "the current providers that offer it, with: exact endpoint URL, current model names, price per minute or "
        "hour, free tier and its limits (requests per minute and per day), and what they do with the audio "
        "(whether they keep it or train on it). Point out which models have been announced for retirement. "
        "Recommend one for low-cost personal use and one for maximum privacy."
    ),
}

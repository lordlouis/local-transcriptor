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
    kind: str = "openai"  # openai (multipart /v1/audio/transcriptions) | gemini | deepgram
    key_url: str = ""  # where to create a key
    cost: str = ""  # free tier or price, in a few words
    vocab: str = ""  # how the vocabulary reaches it
    privacy: str = ""
    vocab_field: str = "prompt"  # openai kind: the form field for the vocabulary ("" = none)

    @property
    def fixed_url(self) -> bool:
        return self.id not in ("custom", "local-server")


def providers() -> list[STTProvider]:
    # Built on each call so the texts follow the interface language. Limits and prices as published
    # by each provider in December 2026: they change, so the texts say where to check them.
    return [
        STTProvider(
            "groq", _("Groq · free plan"), "https://api.groq.com/openai/v1/audio/transcriptions",
            ("whisper-large-v3-turbo", "whisper-large-v3"), "GROQ_API_KEY",
            key_url="https://console.groq.com/keys",
            cost=_("Free plan without a card: about 2,000 phrases and 8 hours of audio a day, 20 phrases a "
                   "minute. Paid: about US$0.04 per hour of audio."),
            vocab=_("Yes: the same as local Whisper."),
            privacy=_("Your audio goes to Groq to be transcribed.")),
        STTProvider(
            "gemini", _("Google Gemini · free plan"), "https://generativelanguage.googleapis.com/v1beta",
            ("gemini-transcribe-1", "gemini-2.5-flash-lite"), "GEMINI_API_KEY", kind="gemini",
            key_url="https://aistudio.google.com/apikey",
            cost=_("Free plan without a card: gemini-transcribe-1 takes 300 phrases a day (about one hour of "
                   "meeting) and 30 a minute. Paid: about US$0.14 per hour of audio."),
            vocab=_("Yes: as its custom vocabulary (up to 1,000 terms)."),
            privacy=_("On the free plan Google uses your audio to improve its products, and people may review "
                      "it. On the paid plan it does not.")),
        STTProvider(
            "deepgram", "Deepgram", "https://api.deepgram.com/v1/listen", ("nova-3",), "DEEPGRAM_API_KEY",
            kind="deepgram", key_url="https://console.deepgram.com/",
            cost=_("US$200 of credit when you sign up, without a card: several hundred hours. Then about "
                   "US$0.26 per hour of audio."),
            vocab=_("Yes: as key terms (up to 100; they add about US$0.08 per hour)."),
            privacy=_("Your audio goes to Deepgram to be transcribed.")),
        STTProvider(
            "openai", "OpenAI", "https://api.openai.com/v1/audio/transcriptions",
            ("gpt-transcribe", "gpt-4o-transcribe", "whisper-1"), "OPENAI_API_KEY",
            key_url="https://platform.openai.com/api-keys",
            cost=_("Paid only (no free plan): about US$0.27–0.36 per hour of audio."),
            vocab=_("Yes: as its prompt."),
            privacy=_("Your audio goes to OpenAI to be transcribed.")),
        STTProvider(
            "mistral", "Mistral (Voxtral)", "https://api.mistral.ai/v1/audio/transcriptions",
            ("voxtral-mini-transcribe-3", "voxtral-small-transcribe-3", "voxtral-mini-latest"), "MISTRAL_API_KEY",
            key_url="https://console.mistral.ai/api-keys",
            cost=_("Paid only: the free plan does not include the API. About US$0.18 per hour of audio."),
            vocab=_("Yes: as its context bias list."),
            privacy=_("Your audio goes to Mistral to be transcribed."), vocab_field="context_bias"),
        STTProvider("local-server", _("Local server (this machine)"), LOCAL_SERVER_URL, (),
                    cost=_("Free: a Whisper server you run, for example faster-whisper or whisper.cpp."),
                    vocab=_("Yes, if the server accepts a prompt."),
                    privacy=_("The audio stays on this machine.")),
        STTProvider("custom", _("Custom"), "", (),
                    cost=_("Any service with the OpenAI endpoint /v1/audio/transcriptions."),
                    vocab=_("Yes, if the service accepts a prompt.")),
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


def key_for(stt_cfg) -> str:
    """The key in Preferences, or else the provider's usual environment variable."""
    return resolve_key(stt_cfg.remote_api_key) or resolve_key(provider(stt_cfg.remote_provider).key_env)


def url_for(stt_cfg) -> str:
    p = provider(stt_cfg.remote_provider)
    return p.url if p.fixed_url else stt_cfg.remote_url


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


"""Tiny gettext-like layer: English source strings, translated through catalogs.

Usage::

    from .i18n import tr as _
    _("Recording… {secs} s", secs=3)

The UI language comes from ``AppConfig.ui_language`` ("auto" follows ``LANGUAGE``/``LANG``).
Content written into transcripts (speaker labels, headings, LLM prompts) follows
:func:`content_language`, i.e. the speech language when it is English or Spanish.
"""
from __future__ import annotations

import os

LANGUAGES = {"en": "English", "es": "Español"}
_lang = "en"
_catalog: dict[str, str] = {}


def system_language() -> str:
    for var in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG"):
        val = os.environ.get(var, "")
        if val:
            code = val.split(":")[0].split("_")[0].split(".")[0].lower()
            if code in LANGUAGES:
                return code
            if code not in ("c", "posix"):
                return "en"
    return "en"


def set_language(lang: str = "auto") -> str:
    global _lang, _catalog
    _lang = system_language() if lang in ("", "auto") else (lang if lang in LANGUAGES else "en")
    if _lang == "es":
        from .locale.es import ES

        _catalog = ES
    else:
        _catalog = {}
    return _lang


def language() -> str:
    return _lang


def tr(text: str, **kwargs) -> str:
    out = _catalog.get(text, text)
    return out.format(**kwargs) if kwargs else out


def content_language(speech_language: str) -> str:
    """Language for transcript labels/headings and the summary prompt."""
    code = (speech_language or "").split("-")[0].lower()
    return code if code in LANGUAGES else _lang


set_language(os.environ.get("LOCALTRANSCRIPTOR_LANG", "auto"))

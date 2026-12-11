"""The user's vocabulary: names, acronyms and technical terms, with optional definitions.

One entry per line, ``term`` or ``term: definition``. Used in two places:

* Whisper gets the terms as its initial prompt (context of "previous text"), so it
  spells them the way the user writes them. Whisper reads at most ~224 tokens of it.
* The LLM gets terms and definitions next to the transcript, to fix what Whisper
  still misheard and to understand the jargon.
"""
from __future__ import annotations

import re

WHISPER_MAX_CHARS = 600  # ~200 tokens: Whisper ignores what goes past 224
_SPLIT = re.compile(r"\s*[:=]\s*|\s+[-–—]\s+")


def parse(text: str) -> list[tuple[str, str]]:
    out, seen = [], set()
    for line in (text or "").splitlines():
        line = line.strip().lstrip("-*• ").strip()
        if not line or line.startswith("#"):
            continue
        parts = _SPLIT.split(line, maxsplit=1)
        term = parts[0].strip()
        if term and term.lower() not in seen:
            seen.add(term.lower())
            out.append((term, parts[1].strip() if len(parts) > 1 else ""))
    return out


# Whisper takes the prompt as text said before the audio: a natural sentence works much
# better than a bare list (tested: "Jithub" -> "GitHub").
_SENTENCE = {
    "en": ("In this conversation we talked about {terms}.", " and "),
    "es": ("En esta conversación se habló de {terms}.", " y "),
}


def _terms_used(text: str) -> list[str]:
    out, size = [], 0
    for term, _d in parse(text):
        size += len(term) + 2
        if size > WHISPER_MAX_CHARS:
            break
        out.append(term)
    return out


def terms_for_stt(text: str) -> list[str]:
    """The terms for services that take them as a list (Gemini, Deepgram, Mistral): all of them, no cut."""
    return [t for t, _d in parse(text)]


def whisper_prompt(text: str, lang: str | None = "en") -> str:
    """The terms in one sentence, cut at a whole term before the length Whisper can read."""
    terms = _terms_used(text)
    if not terms:
        return ""
    sentence, conj = _SENTENCE.get(lang or "en", _SENTENCE["en"])
    joined = terms[0] if len(terms) == 1 else ", ".join(terms[:-1]) + conj + terms[-1]
    return sentence.format(terms=joined)


def whisper_usage(text: str) -> tuple[int, int]:
    """(terms that reach Whisper, total terms)."""
    return len(_terms_used(text)), len(parse(text))


def is_prompt_echo(text: str, prompt: str) -> bool:
    """Whisper sometimes "hears" its prompt in silence or noise: drop that output."""
    t = re.sub(r"[\W_]+", " ", text).strip().lower()
    if not t or not prompt:
        return False
    p = re.sub(r"[\W_]+", " ", prompt).strip().lower()
    return t == p or (len(t) > 12 and t in p) or (len(p) > 20 and p in t and len(t) < len(p) * 1.3)


LLM_HEADER = {
    "en": "USER VOCABULARY (names and terms spelled as the user writes them; use these spellings in the minutes, "
          "also where the transcript misheard them):",
    "es": "VOCABULARIO DEL USUARIO (nombres y términos escritos como los escribe el usuario; usa esta escritura en la "
          "minuta, también donde la transcripción los escuchó mal):",
}


def llm_block(text: str, lang: str) -> str:
    entries = parse(text)
    if not entries:
        return ""
    lines = [f"- {t}: {d}" if d else f"- {t}" for t, d in entries]
    return LLM_HEADER.get(lang, LLM_HEADER["en"]) + "\n" + "\n".join(lines)

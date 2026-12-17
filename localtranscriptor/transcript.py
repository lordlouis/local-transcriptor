"""Transcript model and file writing."""
from __future__ import annotations

import datetime as dt
import re
import threading
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .private import open_private, private_dir

# Text written *into* transcript files follows the speech language, not the UI language.
CONTENT = {
    "en": {"you": "You", "system": "System", "participant": "Participant", "transcript": "Transcript",
           "summary": "Summary", "meeting": "meeting", "dictation": "dictation", "file": "transcript"},
    "es": {"you": "Tú", "system": "Sistema", "participant": "Participante", "transcript": "Transcripción",
           "summary": "Resumen", "meeting": "reunion", "dictation": "dictado", "file": "transcripcion"},
}


def content_text(lang: str, key: str) -> str:
    return CONTENT.get(lang, CONTENT["en"])[key]


@dataclass
class Segment:
    ts: str
    channel: str  # mic | system | dictation
    speaker: str
    text: str
    emb: np.ndarray | None = field(default=None, repr=False)
    dur: float = 0.0
    stt_seconds: float = 0.0

    def line(self) -> str:
        return f"[{self.ts}] [{self.speaker}] {self.text}"


class SessionLog:
    """Diagnostics next to the transcript (same name, ``.log``): engine, settings and what
    happened to each phrase (duration, level, timing, retries, what was dropped and why).

    It never holds more than the transcript itself does, and is opened only on first write.
    """

    def __init__(self, path: Path | None):
        self.path = path
        self._fh = None
        self._lock = threading.Lock()
        self.counts: dict[str, int] = {}

    def count(self, key: str) -> None:
        key = key.rstrip(":")
        self.counts[key] = self.counts.get(key, 0) + 1

    def write(self, line: str) -> None:
        if self.path is None:
            return
        with self._lock:
            try:
                if self._fh is None:
                    self._fh = open_private(self.path, "a")
                self._fh.write(f"{dt.datetime.now():%H:%M:%S.%f}"[:12] + "  " + line.rstrip() + "\n")
                self._fh.flush()
            except OSError:
                self.path = None  # a full or read-only disk must not stop the transcription

    def close(self) -> None:
        with self._lock:
            if self._fh:
                self._fh.close()
                self._fh = None


class Transcript:
    def __init__(self, out_dir: str | Path, kind: str = "meeting", lang: str = "en", source: str = ""):
        self.started = dt.datetime.now()
        self.kind = kind
        self.lang = lang
        self.segments: list[Segment] = []
        self.summary: str = ""
        self.aliases: dict[str, str] = {}  # speaker renamed by the user: applies to later segments too
        # A folder the user picked keeps its permissions; one created here is 0700. Files are 0600.
        out = private_dir(out_dir, tighten=False)
        # A transcribed file: "<file name>_transcripcion_<date>.md"; otherwise "reunion_<date>.md".
        stem = f"{Path(source).stem[:80]}_" if source else ""
        self.path = out / f"{stem}{content_text(lang, kind)}_{self.started:%Y-%m-%d_%H-%M-%S}.md"
        self._fh = None
        self.log = SessionLog(self.path.with_suffix(".log"))

    _LINE = re.compile(r"^\[(\d{2}:\d{2}:\d{2})\]\s*\[([^\]]+)\]\s*(.*?)\s*$")
    # "## Resumen" (Spanish), "## Minuta" (earlier versions / transcribir_sistema.py) or "## Summary".
    _SUMMARY = re.compile(r"^(?:-{3,}|={20,})\s*\n+##\s*(?:Minuta|Resumen|Summary)[^\n]*\n", re.MULTILINE)

    @classmethod
    def from_file(cls, path: str | Path, mic_labels: tuple[str, ...] = ("You", "Tú")) -> "Transcript":
        """Load an existing transcript (current format or the legacy transcribir_sistema.py one)."""
        path = Path(path)
        tr = cls.__new__(cls)
        tr.started = dt.datetime.fromtimestamp(path.stat().st_mtime)
        tr.kind, tr.lang, tr.path, tr._fh, tr.segments, tr.aliases = "meeting", "en", path, None, [], {}
        tr.log = SessionLog(None)  # opened from disk: only a new recording writes a log
        content = path.read_text(encoding="utf-8")
        if content.startswith(f"# {CONTENT['es']['transcript']}"):
            tr.lang = "es"
        parts = cls._SUMMARY.split(content, maxsplit=1)
        for line in parts[0].splitlines():
            m = cls._LINE.match(line.rstrip())
            if m:
                ch = "mic" if m.group(2) in mic_labels else "system"
                tr.segments.append(Segment(m.group(1), ch, m.group(2), m.group(3)))
        tr.summary = parts[1].strip() if len(parts) > 1 else ""
        return tr

    def _header(self) -> str:
        return f"# {content_text(self.lang, 'transcript')} · {self.started:%Y-%m-%d %H:%M}\n\n"

    def add(self, seg: Segment) -> None:
        seg.speaker = self.aliases.get(seg.speaker, seg.speaker)
        self.segments.append(seg)
        if self._fh is None:
            new = not self.path.exists() or self.path.stat().st_size == 0
            self._fh = open_private(self.path, "a")
            if new:  # after a rewrite() the header is already there
                self._fh.write(self._header())
        self._fh.write(seg.line() + "  \n")
        self._fh.flush()

    def text(self) -> str:
        return "\n".join(s.line() for s in self.segments)

    def rename_speakers(self, mapping: dict[str, str], remember: bool = False) -> None:
        """Rename speakers. ``remember``: also rename later segments (renamed by the user while recording)."""
        mapping = {k: v for k, v in mapping.items() if v and k != v}
        for s in self.segments:
            if s.speaker in mapping:
                s.speaker = mapping[s.speaker]
        if remember:
            for k, v in list(self.aliases.items()):  # A→B then B→C: A→C
                if v in mapping:
                    self.aliases[k] = mapping[v]
            self.aliases.update(mapping)

    def edited_text(self) -> str:
        return "\n".join(s.line() for s in self.segments)

    def apply_edit(self, text: str, mic_labels: tuple[str, ...]) -> None:
        """Replace the segments with the user's edited text ("[hh:mm:ss] [Speaker] text" per line).

        A line without that shape continues the previous segment. Voice data (embeddings)
        is kept when a segment keeps its time and speaker.
        """
        old = {(s.ts, s.speaker): s for s in self.segments}
        out: list[Segment] = []
        for line in text.splitlines():
            m = self._LINE.match(line.rstrip())
            if m:
                ts, spk, body = m.groups()
                prev = old.get((ts, spk))
                ch = prev.channel if prev else ("mic" if spk in mic_labels else "system")
                out.append(Segment(ts, ch, spk, body, prev.emb if prev else None, prev.dur if prev else 0.0))
            elif line.strip() and out:
                out[-1].text = (out[-1].text + " " + line.strip()).strip()
        self.segments = [s for s in out if s.text]

    def speakers(self) -> list[str]:
        seen: dict[str, None] = {}
        for s in self.segments:
            seen.setdefault(s.speaker, None)
        return list(seen)

    def rewrite(self) -> Path:
        """Rewrite the whole file (after merging speakers or adding the summary)."""
        self.close()
        with open_private(self.path, "w") as f:
            f.write(self._header())
            for s in self.segments:
                f.write(s.line() + "  \n")
            if self.summary:
                f.write(f"\n\n---\n\n## {content_text(self.lang, 'summary')}\n\n" + self.summary.strip() + "\n")
        return self.path

    def close(self) -> None:
        if self._fh:
            self._fh.close()
            self._fh = None

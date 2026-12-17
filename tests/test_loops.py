"""Whisper repetition loops, phantom phrases from the other side, and the session log."""
from __future__ import annotations

import types

import numpy as np

from localtranscriptor.stt.engines import (
    OpenVINOWhisper, STTEngine, STTResult, collapse_repeats, is_looping, max_tokens_for,
)

# Lines from a real meeting transcribed on the iGPU with a vocabulary.
LOOPED = [
    "Bueno, pues, " + "pues, " * 120 + "pues",
    "y pues empiezo a revisar código prácticamente pues ahorita ya " + "le " * 150 + "le",
    "¿Al día? " * 60 + "¿Al día",
    "No, " * 140 + "no",
]
SPEECH = [
    "Como estudio de sistemas prácticamente se volvió obsoleto, entonces a mí me gusta investigar más de cosas "
    "que me interesan, a veces de ciberseguridad más que nada, pero me paso haciendo proyectos de que pueda "
    "ayudar a las personas, por ejemplo, ahorita ya me metí a hacer un proyecto a una prima.",
    "No, no, no, no está bien.",
    "Sí, sí, sí.",
    "Gracias.",
    "Ahí me escuchan, ¿verdad?",
]


def test_loops_are_found_and_cut():
    for text in LOOPED:
        assert is_looping(text)
        out = collapse_repeats(text)
        assert len(out) < 120 and not is_looping(out)
    assert collapse_repeats(LOOPED[0]) == "Bueno, pues, pues, pues…"
    assert collapse_repeats(LOOPED[1]).endswith("pues ahorita ya le le le…")
    assert collapse_repeats(LOOPED[2]) == "¿Al día? ¿Al día? ¿Al día?…"


def test_real_speech_is_left_alone():
    for text in SPEECH:
        assert not is_looping(text)
        assert collapse_repeats(text) == text


def test_token_limit_follows_the_phrase():
    assert max_tokens_for(2.0) < 60  # a loop on a short phrase ends early
    assert max_tokens_for(25.0) >= 300  # very fast speech still fits
    assert max_tokens_for(60.0) <= 440


class _Pipe:
    """A WhisperPipeline stand-in that loops when given the vocabulary prompt."""

    def __init__(self):
        self.calls = []

    def get_generation_config(self):
        return types.SimpleNamespace(initial_prompt=None)

    def generate(self, audio, cfg):
        self.calls.append((cfg.initial_prompt, cfg.max_new_tokens))
        text = LOOPED[0] if cfg.initial_prompt else "Bueno, pues, vamos a empezar."
        return types.SimpleNamespace(texts=[text])


def _whisper(pipe):
    import threading

    w = OpenVINOWhisper.__new__(OpenVINOWhisper)
    w.pipe, w.language, w._prompt_ok, w._lock = pipe, "es", True, threading.Lock()
    return w


def test_a_loop_is_transcribed_again_without_the_vocabulary():
    pipe = _Pipe()
    res = _whisper(pipe).transcribe(np.zeros(16000 * 3, np.int16).tobytes(), "es", "En esta conversación…")
    assert res.text == "Bueno, pues, vamos a empezar."
    assert [p for p, _n in pipe.calls] == ["En esta conversación…", None]
    assert all(n == max_tokens_for(3.0) for _p, n in pipe.calls)
    assert res.notes and res.notes[0].startswith("loop")


def _controller(tmp_path, text):
    from localtranscriptor import controller as C
    from localtranscriptor.config import AppConfig
    from localtranscriptor.transcript import Transcript

    class Fake(STTEngine):
        name, device = "Fake", "CPU"

        def transcribe(self, pcm, language=None, prompt=""):
            return STTResult(text, 0.2, len(pcm) / 32000)

    cfg = AppConfig()
    cfg.output_dir = str(tmp_path)
    cfg.diarization.enabled = False
    ctl = C.Controller(cfg)
    ctl.stt = Fake()
    ctl.transcript = Transcript(tmp_path, "meeting", "es")
    ctl._log_start(ctl.transcript, [("mic", "mic0"), ("system", "monitor0")])
    return ctl


def test_stock_phrase_from_the_other_side_while_you_talk_is_dropped(tmp_path):
    pcm = (np.random.default_rng(0).normal(0, 300, 16000 * 2)).astype(np.int16).tobytes()
    ctl = _controller(tmp_path, "Sí, está bien.")
    ctl._meeting_task("system", pcm, "10:09:07", mic_overlap=0.9)
    assert not ctl.transcript.segments
    ctl._meeting_task("system", pcm, "10:09:20", mic_overlap=0.0)  # nobody else talking: it was said
    assert [s.text for s in ctl.transcript.segments] == ["Sí, está bien."]
    log = ctl.transcript.log.path.read_text(encoding="utf-8")
    assert "DROPPED (phantom" in log and "90%" in log


def test_session_log_next_to_the_transcript(tmp_path):
    pcm = (np.random.default_rng(0).normal(0, 3000, 16000 * 4)).astype(np.int16).tobytes()
    ctl = _controller(tmp_path, LOOPED[1])
    ctl._meeting_task("mic", pcm, "10:14:34")
    tr = ctl.transcript
    assert tr.segments[0].text.endswith("le le le…")
    assert tr.log.path == tr.path.with_suffix(".log")
    log = tr.log.path.read_text(encoding="utf-8")
    assert "speech engine: Fake · CPU" in log and "channel system: monitor0" in log
    assert "[10:14:34] mic" in log and "4.0s" in log and "dB" in log
    assert "↳ loop cut" in log

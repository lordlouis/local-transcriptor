"""Orchestrator: capture -> VAD (CPU) -> Whisper (NPU) -> transcript -> LLM.

Exposes Qt signals so the UI, tray and notifications react without blocking. All
heavy work runs in threads.
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path
import sys
import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor

from PySide6.QtCore import QObject, Signal

from .audio import devices
from .audio.capture import AudioCapture, SignalWatchdog
from .audio.echo import SYSTEM_PHANTOM_PHRASES, SystemActivity, active_fraction, echo_score, is_phantom
from .audio.segmenter import VADSegmenter
from .audio.vad import create_vad, rms_level
from . import APP_NAME
from .config import AppConfig
from .i18n import tr as _
from .llm.backends import create_client
from .llm.clients import LLMClient, LLMError
from .llm.prompts import fill_prompt, load_prompt, parse_summary
from .output import deliver
from .stt.engines import ModelMissing, STTEngine, clean_text, collapse_repeats, create_engine, is_looping
from . import __version__
from .transcript import Segment, Transcript, content_text

IDLE, DICTATION, MEETING, PROCESSING, FILE = "idle", "dictation", "meeting", "processing", "file"


def level_dbfs(pcm: bytes) -> float:
    """Loudness of a phrase (RMS, dB below full scale): phantom text comes from quiet audio."""
    import numpy as np

    x = np.frombuffer(pcm, dtype=np.int16).astype(np.float32)
    rms = float(np.sqrt(np.mean(x**2))) if len(x) else 0.0
    return 20 * np.log10(max(rms, 1.0) / 32768)


_LOAD_WAIT = 900  # seconds a phrase waits for the engine (the first NPU compile takes ~2 minutes)


def _load_times() -> Path:
    from .config import DATA_DIR

    return DATA_DIR / "stt-load-times.json"


def load_estimate(key: str) -> float:
    """How long the last load of this model on this device took (0: never loaded, or remote)."""
    import json

    try:
        return float(json.loads(_load_times().read_text()).get(key, 0)) if key else 0.0
    except (OSError, ValueError, AttributeError):
        return 0.0


def save_load_time(key: str, seconds: float) -> None:
    import json

    try:
        data = json.loads(_load_times().read_text())
        data = data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        data = {}
    data[key] = round(seconds, 1)
    try:
        _load_times().parent.mkdir(parents=True, exist_ok=True)
        _load_times().write_text(json.dumps(data))
    except OSError:
        pass


def _release_memory() -> None:
    """Give freed memory back to the system (glibc keeps it otherwise)."""
    import gc

    gc.collect()
    if sys.platform.startswith("linux"):
        try:
            import ctypes

            ctypes.CDLL("libc.so.6").malloc_trim(0)
        except OSError:
            pass


def keep_user_names(segments: list, before: list[str], prefix: str, exclude: tuple[str, ...] = ()) -> None:
    """After re-clustering, give each new "Participant N" the name the user typed for most of its segments."""
    import re
    from collections import Counter

    generic = re.compile(rf"^{re.escape(prefix)} \d+$")
    votes: dict[str, Counter] = {}
    for s, old in zip(segments, before):
        if generic.match(s.speaker) and not generic.match(old) and old not in exclude:
            votes.setdefault(s.speaker, Counter())[old] += 1
    names = {label: c.most_common(1)[0][0] for label, c in votes.items()}
    for s in segments:
        if s.speaker in names:
            s.speaker = names[s.speaker]


class Controller(QObject):
    stt_loading = Signal(float)  # expected seconds (0: unknown)
    stt_ready = Signal(str, str)  # name, device
    stt_error = Signal(str)
    stt_unloaded = Signal()  # freed after being idle; it loads again when needed
    model_missing = Signal(str)  # expected model path
    mic_state = Signal(object)  # devices.MicState
    level = Signal(str, float, float)  # channel, level 0..1, speech prob
    segment = Signal(object)  # Segment
    mode_changed = Signal(str)
    status = Signal(str)
    notify = Signal(str, str)
    dictation_done = Signal(str, str)
    summary_started = Signal(str)
    summary_chunk = Signal(str)
    summary_done = Signal(str, str)  # minutes, file path
    summary_error = Signal(str)
    speakers_changed = Signal()
    diarization_missing = Signal()  # enabled, but torch/speechbrain are not installed
    file_progress = Signal(float, float)  # seconds transcribed, total seconds of the file

    def __init__(self, cfg: AppConfig):
        super().__init__()
        self.cfg = cfg
        self.mode = IDLE
        self.stt: STTEngine | None = None
        self.vad_name = ""
        self.transcript: Transcript | None = None
        self.last_transcript: Transcript | None = None
        self._stt_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="stt")
        self._pipe_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="pipe")
        self._captures: list[AudioCapture] = []
        self._segmenters: list[VADSegmenter] = []
        self._pending: list[Future] = []
        self._dictation_futures: list[Future] = []
        self._speaker_id = None
        self._llm: LLMClient | None = None
        self._summary_cancelled = False
        self.summary_notes = ""  # extra instructions for the LLM, typed in the window
        self.own_window_active = False  # set by app.py: one of this app's windows has the keyboard focus
        self._file_cancel = False
        self.api = None  # server.TranscriptionServer while the endpoint is on
        self._stt_loaded = threading.Event()
        self._stt_swap = threading.Lock()  # loading / unloading the engine
        self._idle_unloaded = False
        self._last_use = time.monotonic()
        self._busy = 0  # transcriptions running right now
        self._busy_lock = threading.Lock()
        self._system = SystemActivity()
        self.echo_dropped = 0
        self._level_t: dict[str, float] = {}
        self._lock = threading.Lock()
        self.mic = devices.MicMonitor(self._on_mic_state, cfg.audio.mic_source)

    # ------------------------------------------------------------ startup
    def start(self) -> None:
        self.mic.start()
        threading.Thread(target=self._load_stt, name="stt-load", daemon=True).start()
        threading.Thread(target=self._idle_watch, name="idle", daemon=True).start()
        self.apply_api_server()

    # ------------------------------------------------------------ endpoint for other programs
    def apply_api_server(self) -> None:
        """Start, stop or move the OpenAI-compatible endpoint to match the settings."""
        from .server import TranscriptionServer, points_at

        want = self.cfg.api_server and self.cfg.api_port
        if self.api is not None and (not want or self.api.port != self.cfg.api_port
                                     or self.api.token != self.cfg.api_token.strip()):
            self.api.close()
            self.api = None
        if not want or self.api is not None:
            return
        if self.cfg.stt.backend == "remote" and points_at(self.cfg.stt.remote_url, self.cfg.api_port):
            self.notify.emit(APP_NAME, _("The endpoint for other programs was not started: the speech engine is set "
                                         "to that same address, and it would call itself."))
            return
        try:
            self.api = TranscriptionServer(self.cfg.api_port, self._api_transcribe, self.cfg.api_token)
            self.status.emit(_("Endpoint for other programs: {url}", url=self.api.url))
        except OSError as exc:
            self.notify.emit(APP_NAME, _("Port {port} is in use; the endpoint for other programs was not started "
                                         "({error}).", port=self.cfg.api_port, error=exc))

    def _api_transcribe(self, pcm: bytes, language: str | None, prompt: str):
        from .vocabulary import is_prompt_echo, whisper_prompt

        lang = language or self.cfg.stt.language
        prompt = prompt or whisper_prompt(self.cfg.vocabulary, lang or self.cfg.content_language)
        with self._busy_lock:
            self._busy += 1
        try:
            if self.stt is None and not self._idle_unloaded:  # first load (NPU compile) still running
                self._stt_loaded.wait(600)
            res = self._engine().transcribe(pcm, lang, prompt)
        finally:
            with self._busy_lock:
                self._busy -= 1
            self._last_use = time.monotonic()
        if prompt and is_prompt_echo(res.text, prompt):
            res.text = ""
        res.text = clean_text(collapse_repeats(res.text))
        return res

    def _stt_usable(self) -> bool:
        """For start_*: the engine is loaded, or is loading (now or again after being freed).

        While it loads, audio is recorded as usual: its phrases wait for the engine and are
        transcribed in order once it is ready, so nothing said meanwhile is lost.
        """
        if self.stt is not None:
            return True
        if self._idle_unloaded:
            self._wake_stt()
        elif self._stt_loaded.is_set():  # the load finished without an engine (error or no model)
            self.notify.emit(APP_NAME, _("The speech engine could not be loaded. Check Preferences → "
                                         "Speech to text."))
            return False
        return True

    def _wait_engine(self) -> None:
        """Before finishing a recording: let the phrases queued while the engine loads get their turn."""
        if self.stt is None:
            self._stt_loaded.wait(_LOAD_WAIT)

    def _wake_stt(self) -> None:
        with self._stt_swap:
            if self.stt is None and self._idle_unloaded:
                self._idle_unloaded = False
                threading.Thread(target=self._load_stt, name="stt-load", daemon=True).start()

    def _engine(self):
        """The engine for one transcription, loading it again if it was freed (waits up to 5 minutes)."""
        self._last_use = time.monotonic()
        if self.stt is None:
            self._wake_stt()
            if not self._stt_loaded.wait(_LOAD_WAIT) or self.stt is None:
                raise RuntimeError(_("The speech engine is not loaded"))
        return self.stt

    def _idle_watch(self) -> None:
        """Free the local model's memory (about 2 GB) after some minutes without use."""
        while True:
            time.sleep(30)
            self._maybe_unload()

    def _maybe_unload(self) -> bool:
        minutes = self.cfg.stt.unload_after_min
        if (minutes <= 0 or self.stt is None or self.mode != IDLE or self._busy
                or time.monotonic() - self._last_use < minutes * 60 or not self._is_local(self.stt)):
            return False
        with self._stt_swap:
            if self._busy or self.mode != IDLE or self.stt is None:
                return False
            stt, self.stt = self.stt, None
            self._stt_loaded.clear()
            self._idle_unloaded = True
        stt.close()
        del stt
        _release_memory()
        self.stt_unloaded.emit()
        self.status.emit(_("Speech engine freed from memory after {n} minutes without use; it loads again when "
                           "needed", n=minutes))
        return True

    @staticmethod
    def _is_local(stt) -> bool:
        from .stt.engines import FallbackEngine, OpenVINOWhisper

        # Remote engines hold almost no memory; a remote one with local backup does once the backup loaded.
        return isinstance(stt, OpenVINOWhisper) or (isinstance(stt, FallbackEngine) and stt.local is not None)

    def _load_key(self) -> str:
        from .stt.engines import stt_device

        if self.cfg.stt.backend == "remote":
            return ""
        from .models import whisper_path

        return f"{whisper_path(self.cfg).name}-{stt_device(self.cfg)[0]}"

    def _load_stt(self) -> None:
        key = self._load_key()
        self.stt_loading.emit(load_estimate(key))
        self.status.emit(_("Loading speech engine…"))
        t0 = time.monotonic()
        try:
            self.stt = create_engine(self.cfg, self.status.emit)
            self._last_use = time.monotonic()
            if key and getattr(self.stt, "device", "") and key.endswith("-" + self.stt.device):
                save_load_time(key, self._last_use - t0)
            self.stt_ready.emit(self.stt.name, self.stt.device)
            self.status.emit(_("Ready · {engine}", engine=self.stt.name))
            if self.transcript is not None:
                self.transcript.log.write(f"speech engine ready after {time.monotonic() - t0:.0f} s: "
                                          f"{self._engine_desc()}")
        except ModelMissing as exc:
            self.status.emit(_("The speech model has not been downloaded"))
            self.model_missing.emit(str(exc))
        except Exception as exc:  # noqa: BLE001
            self.stt_error.emit(str(exc))
            self.status.emit(_("STT error: {error}", error=exc))
        finally:
            self._stt_loaded.set()  # wake whoever waits, loaded or not

    def reload_stt(self) -> None:
        with self._stt_swap:
            self._idle_unloaded = False
            self._stt_loaded.clear()
            if self.stt:
                self.stt.close()
                self.stt = None
        threading.Thread(target=self._load_stt, daemon=True).start()

    def shutdown(self) -> None:
        if self.api is not None:
            self.api.close()
        self._stop_captures()
        self.mic.stop()
        if self._llm:
            self._llm.cancel()
        self._stt_pool.shutdown(wait=False, cancel_futures=True)
        self._pipe_pool.shutdown(wait=False, cancel_futures=True)
        if self.transcript:
            self.transcript.rewrite()

    # ------------------------------------------------------------ microphone
    def _on_mic_state(self, st: devices.MicState) -> None:
        self.mic_state.emit(st)
        if self.mode == DICTATION and st.is_off:
            self.notify.emit(_("Microphone off"), _("{state}. Dictation is not receiving audio.", state=st.describe()))

    def _mic_off_guard(self) -> bool:
        st = self.mic.refresh()
        if st.muted or st.volume_pct == 0 or not st.available:
            self.notify.emit(_("Microphone off"), _("{state}. Turn it on to dictate.", state=st.describe()))
            return True
        return False

    def _set_mode(self, m: str) -> None:
        self.mode = m
        self.mode_changed.emit(m)

    def _emit_level(self, ch: str, block, prob: float) -> None:
        now = time.monotonic()
        if now - self._level_t.get(ch, 0) >= 0.06:
            self._level_t[ch] = now
            self.level.emit(ch, rms_level(block), prob)

    # ------------------------------------------------------------ dictation
    def toggle_dictation(self) -> None:
        if self.mode == DICTATION:
            self.stop_dictation()
        elif self.mode == IDLE:
            self.start_dictation()
        else:
            self.notify.emit(APP_NAME, _("A meeting transcription is in progress."))

    def start_dictation(self) -> None:
        if not self._stt_usable():
            return
        if self._mic_off_guard():
            return
        a = self.cfg.audio
        self._dictation_futures = []
        seg = VADSegmenter(
            create_vad(), lambda pcm: self._dictation_futures.append(self._stt_pool.submit(self._stt, pcm)),
            threshold=a.vad_threshold, silence_sec=a.dictation_silence_sec, max_sec=a.max_segment_sec,
        )
        wd = SignalWatchdog(a.dead_signal_sec, self.mic.set_no_signal)

        def on_block(block):
            wd.feed(block)
            prob = seg.feed(block)
            self._emit_level("mic", block, prob)

        cap = AudioCapture(devices.resolve_mic(a.mic_source), on_block, "mic", self._capture_error)
        self._captures, self._segmenters = [cap], [seg]
        cap.start()
        self._set_mode(DICTATION)
        if self.stt is None:
            self.notify.emit(_("Dictation"), _("Listening… The speech engine is still loading: your words are "
                                               "kept and typed once it is ready. Press the shortcut again to "
                                               "finish."))
        else:
            self.notify.emit(_("Dictation"), _("Listening… press the shortcut again to finish"))

    def stop_dictation(self) -> None:
        self._stop_captures()
        self._set_mode(PROCESSING)
        futures = list(self._dictation_futures)
        threading.Thread(target=self._finish_dictation, args=(futures,), daemon=True).start()

    def _finish_dictation(self, futures: list[Future]) -> None:
        if futures and self.stt is None:
            self.status.emit(_("Waiting for the speech engine to transcribe the dictation…"))
        self._wait_engine()
        parts = []
        for f in futures:
            try:
                t = f.result(timeout=300)
                if t:
                    parts.append(t)
            except Exception as exc:  # noqa: BLE001
                self.status.emit(_("STT error: {error}", error=exc))
        text = " ".join(parts).strip()
        self.mic.set_no_signal(False)
        if text:
            d = self.cfg.dictation
            if self.own_window_active and d.output != "clipboard":
                # Typed into this app's own window, the keystrokes would press its buttons (a space
                # clicks the focused one). The text stays in the window's transcript only: nothing is
                # typed, and the user's clipboard is left alone.
                how = _("shown in this window only (it had the focus)")
            else:
                how = deliver(text, d.output, d.xkb_layout, d.xkb_variant)
            self.segment.emit(Segment(dt.datetime.now().strftime("%H:%M:%S"), "dictation", _("Dictation"), text))
            self.dictation_done.emit(text, how)
        else:
            self.notify.emit(_("Dictation"), _("No speech detected"))
        self._set_mode(IDLE)

    def _stt(self, pcm: bytes) -> str:
        return clean_text(self._recognize(pcm).text)

    def _recognize(self, pcm: bytes):
        """Whisper with the user's vocabulary; output that only repeats the vocabulary is dropped."""
        from .vocabulary import is_prompt_echo, whisper_prompt

        prompt = whisper_prompt(self.cfg.vocabulary, self.cfg.stt.language or self.cfg.content_language)
        with self._busy_lock:
            self._busy += 1
        try:
            res = self._engine().transcribe(pcm, self.cfg.stt.language, prompt)
        finally:
            with self._busy_lock:
                self._busy -= 1
            self._last_use = time.monotonic()
        if prompt and is_prompt_echo(res.text, prompt):
            res.notes.append(f"dropped: it only repeated the vocabulary ({res.text[:80]!r})")
            res.text = ""
        if is_looping(res.text):  # still a loop (or a cloud service's): keep the phrase, cut the loop
            res.notes.append(f"loop cut: {res.text[:120]!r}…")
            res.text = collapse_repeats(res.text)
        return res

    # ------------------------------------------------------------ session log
    def _log_start(self, tr: Transcript, channels: list[tuple[str, str]]) -> None:
        from .vocabulary import whisper_usage

        c, a = self.cfg, self.cfg.audio
        used, total = whisper_usage(c.vocabulary)
        tr.log.write(f"Local Transcriptor {__version__} · {sys.platform} · {tr.kind} · {tr.path.name}")
        tr.log.write(f"speech engine: {self._engine_desc()}")
        tr.log.write(f"language: {c.stt.language or 'auto'} · vocabulary: {used} of {total} terms reach Whisper")
        tr.log.write(f"VAD: {self.vad_name or '?'} · threshold {a.vad_threshold} · silence {a.silence_sec} s · "
                     f"max phrase {a.max_segment_sec} s · echo filter {'on' if a.echo_filter else 'off'} · "
                     f"speaker identification {'on' if c.diarization.enabled else 'off'}")
        for ch, dev in channels:
            tr.log.write(f"channel {ch}: {dev or 'default'}")
        tr.log.write("columns: phrase start · channel · seconds of audio · level dBFS · seconds of STT · "
                     "speaker: text")

    def _engine_desc(self) -> str:
        e = self.stt
        if e is None:
            return "loading (phrases wait for it)"
        s = self.cfg.stt
        model = s.model_path or s.model_id if s.backend == "local" else f"{s.remote_provider} {s.remote_model}"
        prompt = getattr(e, "_prompt_ok", None)
        extra = "" if prompt is None else f" · vocabulary prompt {'yes' if prompt else 'no (device rejects it)'}"
        return f"{e.name} · {getattr(e, 'device', '?')} · {model}{extra}"

    def _log_phrase(self, tr: Transcript | None, ts: str, ch: str, pcm: bytes, res=None,
                    speaker: str = "", text: str = "", dropped: str = "") -> None:
        if tr is None:
            return
        stt = f"{res.seconds:5.2f}" if res is not None else "    -"
        head = f"[{ts}] {ch:6} {len(pcm) / 32000:5.1f}s {level_dbfs(pcm):6.1f} dB  stt {stt}s  "
        if dropped:
            tr.log.count(dropped.split(":")[0])
            tr.log.write(head + f"DROPPED ({dropped})" + (f": {text!r}" if text else ""))
        else:
            tr.log.count("phrases")
            tr.log.write(head + f"{speaker}: {text}")
        for note in (res.notes if res is not None else []):
            tr.log.count(note.split(" ")[0])
            tr.log.write("    ↳ " + note)

    # ------------------------------------------------------------ meeting
    def toggle_meeting(self, include_mic: bool = True) -> None:
        if self.mode == MEETING:
            self.stop_meeting()
        elif self.mode == IDLE:
            self.start_meeting(include_mic)
        else:
            self.notify.emit(APP_NAME, _("Finish the current dictation first."))

    def start_meeting(self, include_mic: bool = True) -> None:
        if not self._stt_usable():
            return
        a = self.cfg.audio
        self.transcript = Transcript(self.cfg.output_path, "meeting", self.cfg.content_language)
        self._pending = []
        if self.cfg.diarization.enabled and self._speaker_id is None:
            from .extras import diarization_available

            if diarization_available():
                threading.Thread(target=self._load_diarization, daemon=True).start()
            else:
                self.diarization_missing.emit()

        system_dev = devices.resolve_monitor(a.system_sink)
        channels = [("system", system_dev)] if system_dev else []
        if not system_dev:
            # macOS without BlackHole (or similar): only the microphone can be recorded
            self.notify.emit(_("System audio not available"),
                             _("Install a loopback device such as BlackHole and send the meeting audio to it. "
                               "Recording the microphone only."))
            include_mic = True
        if include_mic:
            channels.insert(0, ("mic", devices.resolve_mic(a.mic_source)))
            st = self.mic.refresh()
            if st.is_off:
                self.notify.emit(_("Microphone off"),
                                 _("{state}. System audio will be transcribed; your voice is added once the mic is on.",
                                   state=st.describe()))
        self._captures, self._segmenters = [], []
        self._system = SystemActivity()
        self._mic_activity = SystemActivity()
        self.echo_dropped = 0
        for ch, dev in channels:
            self._add_channel(ch, dev)
        self._log_start(self.transcript, channels)
        self._set_mode(MEETING)
        self.status.emit(_("Recording meeting → {path}", path=self.transcript.path))
        if self.stt is None:
            self.notify.emit(APP_NAME, _("Recording. The speech engine is still loading: the audio is kept and "
                                         "the text appears as soon as it is ready."))

    def _add_channel(self, ch: str, dev: str) -> None:
        a = self.cfg.audio
        ts_holder = {"t": None}
        def on_phrase(pcm: bytes) -> None:
            echo, now = None, time.monotonic()
            if ch == "mic" and a.echo_filter:
                # Scored now, against the system audio of these same seconds: the phrase may wait for
                # the engine (still loading) longer than that history is kept.
                echo = echo_score(pcm, now, self._system)
            mic_overlap = active_fraction(self._mic_activity, now - len(pcm) / 32000, now) if ch == "system" else 0.0
            self._pending.append(self._pipe_pool.submit(self._meeting_task, ch, pcm, ts_holder["t"], echo,
                                                        mic_overlap))

        seg = VADSegmenter(create_vad(), on_phrase, threshold=a.vad_threshold, silence_sec=a.silence_sec,
                           max_sec=a.max_segment_sec)
        wd = SignalWatchdog(a.dead_signal_sec, self.mic.set_no_signal) if ch == "mic" else None

        def on_block(block):
            if wd:
                wd.feed(block)
            was = seg.speaking
            prob = seg.feed(block)
            if ch == "system":
                self._system.feed(block, prob)
            else:
                self._mic_activity.feed(block, prob)
            if seg.speaking and not was:
                ts_holder["t"] = dt.datetime.now().strftime("%H:%M:%S")
            self._emit_level(ch, block, prob)

        cap = AudioCapture(dev, on_block, ch, self._capture_error)
        cap.start()
        self._captures.append(cap)
        self._segmenters.append(seg)
        self.vad_name = getattr(seg.vad, "name", "")

    def _capture_error(self, err: str) -> None:
        self.notify.emit(_("Audio capture failed"), err[:300])

    def load_diarization(self) -> None:
        """Load speaker identification now (it was just installed): later segments get speakers."""
        if self._speaker_id is None:
            threading.Thread(target=self._load_diarization, daemon=True).start()

    def _load_diarization(self) -> None:
        try:
            from .stt.diarization import SpeakerIdentifier

            d = self.cfg.diarization
            self.status.emit(_("Loading speaker identification (CPU)…"))
            self._speaker_id = SpeakerIdentifier(
                str(self.cfg.ecapa_path), d.speaker_threshold, threads=self.cfg.cpu_threads,
                prefix=content_text(self.cfg.content_language, "participant"))
            self.status.emit(_("Speaker identification ready"))
        except Exception as exc:  # noqa: BLE001 - this meeting goes on without it (the setting is kept)
            self.status.emit(_("Speaker identification disabled: {error}", error=exc))
            self.notify.emit(_("Speaker identification"), _("Speaker identification disabled: {error}",
                                                             error=str(exc)[:200]))

    def _meeting_task(self, ch: str, pcm: bytes, ts: str | None, echo: tuple[float, float] | None = None,
                      mic_overlap: float = 0.0) -> None:
        ts = ts or dt.datetime.now().strftime("%H:%M:%S")
        tr = self.transcript
        system_talking = False
        if echo is not None:
            # Without headphones the mic hears the speakers; Whisper turns that into phantom text.
            corr, active = echo
            system_talking = active >= 0.3
            if system_talking and corr >= 0.6:
                self.echo_dropped += 1
                self._log_phrase(tr, ts, ch, pcm, dropped=f"echo: correlation {corr:.2f} with the system audio, "
                                                          f"which had speech {active:.0%} of the time")
                return
        emb, dur, speaker = None, len(pcm) / 32000, self.cfg.mic_label if ch == "mic" else self.cfg.system_label
        if ch == "system" and self._speaker_id is not None:
            try:
                emb, dur = self._speaker_id.embedding(pcm)  # CPU, in parallel with the NPU
                with self._lock:
                    speaker = self._speaker_id.identify(emb, dur, self.cfg.system_label)
            except Exception as exc:  # noqa: BLE001
                self.status.emit(_("Voice embedding failed: {error}", error=exc))
        try:
            res = self._recognize(pcm)
        except Exception as exc:  # noqa: BLE001
            self.status.emit(_("STT error: {error}", error=exc))
            self._log_phrase(tr, ts, ch, pcm, dropped=f"error: {exc}")
            return
        text = clean_text(res.text)
        if not text or self.transcript is None:
            self._log_phrase(tr, ts, ch, pcm, res, dropped="empty" if not res.text.strip() else "stock phrase",
                             text=res.text.strip())
            return
        if system_talking and is_phantom(text):
            self.echo_dropped += 1
            self._log_phrase(tr, ts, ch, pcm, res, text=text,
                             dropped=f"phantom: stock phrase while the system audio had speech {echo[1]:.0%}")
            return
        if ch == "system" and mic_overlap >= 0.5 and is_phantom(text, SYSTEM_PHANTOM_PHRASES):
            # While you talk, the other side's microphone sends back a faint copy of your voice.
            self.echo_dropped += 1
            self._log_phrase(tr, ts, ch, pcm, res, text=text,
                             dropped=f"phantom: stock phrase while your microphone had speech {mic_overlap:.0%}")
            return
        self._log_phrase(tr, ts, ch, pcm, res, speaker=speaker, text=text)
        seg = Segment(ts, ch, speaker, text, emb, dur, res.seconds)
        with self._lock:
            self.transcript.add(seg)
        self.segment.emit(seg)

    # ------------------------------------------------------------ audio/video file
    def transcribe_file(self, path: str) -> None:
        """Transcribe an audio or video file as fast as the hardware allows (not in real time)."""
        if self.mode != IDLE:
            self.notify.emit(APP_NAME, _("Finish the current recording first."))
            return
        if not self._stt_usable():
            return
        self._file_cancel = False
        self.transcript = Transcript(self.cfg.output_path, "file", self.cfg.content_language, source=path)
        if self.cfg.diarization.enabled and self._speaker_id is None:
            from .extras import diarization_available

            if diarization_available():
                self._load_diarization()  # this thread waits: every segment needs it
        self._set_mode(FILE)
        threading.Thread(target=self._transcribe_file, args=(path,), name="file", daemon=True).start()

    def cancel_file(self) -> None:
        self._file_cancel = True

    def _transcribe_file(self, path: str) -> None:
        from .audio.capture import BLOCK_SAMPLES
        from .audio.decode import DecodeError, duration, iter_pcm
        from .config import SAMPLE_RATE

        a, tr = self.cfg.audio, self.transcript
        assert tr is not None
        total = duration(path)
        self.status.emit(_("Transcribing {file}…", file=Path(path).name))
        jobs: list[tuple[float, Future]] = []  # (end second, result) in file order
        pos = {"n": 0, "start": 0}

        def on_segment(pcm: bytes) -> None:
            ts = str(dt.timedelta(seconds=int(pos["start"] / SAMPLE_RATE))).zfill(8)
            jobs.append((pos["n"] / SAMPLE_RATE, self._pipe_pool.submit(self._file_task, pcm, ts)))

        # Same phrase cuts as a meeting: shorter phrases keep one speaker each (better identification).
        seg = VADSegmenter(create_vad(), on_segment, threshold=a.vad_threshold, silence_sec=a.silence_sec,
                           max_sec=a.max_segment_sec)
        self.vad_name = getattr(seg.vad, "name", "")
        self._log_start(tr, [("file", path)])
        try:
            for chunk in iter_pcm(path):
                for i in range(0, len(chunk) - BLOCK_SAMPLES + 1, BLOCK_SAMPLES):
                    was = seg.speaking
                    seg.feed(chunk[i:i + BLOCK_SAMPLES])
                    if seg.speaking and not was:
                        pos["start"] = max(0, pos["n"] - int(0.3 * SAMPLE_RATE))  # pre-roll
                    pos["n"] += BLOCK_SAMPLES
                if self._file_cancel:
                    break
                while len(jobs) > 64 and not jobs[0][1].done():  # don't decode far ahead of Whisper
                    time.sleep(0.05)
                self._drain(jobs, tr, total)
            seg.flush()
        except DecodeError as exc:
            self.notify.emit(_("The file could not be read"), str(exc)[:300])
        for end, fut in jobs:
            if self._file_cancel:
                fut.cancel()
        self._drain(jobs, tr, total, wait=True)
        self.transcript = None
        if not tr.segments:
            self.status.emit(_("No speech was found in the file"))
            self._set_mode(IDLE)
            return
        self._finish_transcript(tr, _("Transcript saved"))

    def _drain(self, jobs: list, tr: Transcript, total: float, wait: bool = False) -> None:
        """Add finished segments in file order."""
        while jobs and (wait or jobs[0][1].done()):
            end, fut = jobs.pop(0)
            try:
                seg = fut.result()
            except Exception:  # noqa: BLE001 - cancelled or failed: the status bar already said why
                seg = None
            if seg is not None:
                with self._lock:
                    tr.add(seg)
                self.segment.emit(seg)
            self.file_progress.emit(end, total)

    def _file_task(self, pcm: bytes, ts: str) -> Segment | None:
        if self._file_cancel:
            return None
        emb, dur, speaker = None, len(pcm) / 32000, self.cfg.system_label
        if self._speaker_id is not None:
            try:
                emb, dur = self._speaker_id.embedding(pcm)
                with self._lock:
                    speaker = self._speaker_id.identify(emb, dur, self.cfg.system_label)
            except Exception as exc:  # noqa: BLE001
                self.status.emit(_("Voice embedding failed: {error}", error=exc))
        tr = self.transcript
        try:
            res = self._recognize(pcm)
        except Exception as exc:  # noqa: BLE001
            self.status.emit(_("STT error: {error}", error=exc))
            self._log_phrase(tr, ts, "file", pcm, dropped=f"error: {exc}")
            return None
        text = clean_text(res.text)
        if not text:
            self._log_phrase(tr, ts, "file", pcm, res, dropped="empty" if not res.text.strip() else "stock phrase",
                             text=res.text.strip())
            return None
        self._log_phrase(tr, ts, "file", pcm, res, speaker=speaker, text=text)
        return Segment(ts, "system", speaker, text, emb, dur, res.seconds)

    def stop_meeting(self) -> None:
        self._stop_captures()
        self._set_mode(PROCESSING)
        threading.Thread(target=self._finish_meeting, daemon=True).start()

    def _finish_meeting(self) -> None:
        self.status.emit(_("Processing pending segments…"))
        self._wait_engine()
        for f in list(self._pending):
            try:
                f.result(timeout=180)
            except Exception:  # noqa: BLE001
                pass
        tr = self.transcript
        self.transcript = None
        self.mic.set_no_signal(False)
        if tr is None or not tr.segments:
            self.status.emit(_("No speech was transcribed in the meeting"))
            self._set_mode(IDLE)
            return
        self._finish_transcript(tr, _("Meeting saved"))

    def _finish_transcript(self, tr: Transcript, saved: str) -> None:
        if self._speaker_id is not None:
            from .stt.diarization import consolidate

            prefix = content_text(tr.lang, "participant")
            before = [s.speaker for s in tr.segments]
            n = consolidate(tr.segments, self.cfg.diarization.cluster_distance, prefix)
            keep_user_names(tr.segments, before, prefix, (self.cfg.system_label, self.cfg.mic_label))
            tr.log.write(f"speaker identification: {n} participants (cluster distance "
                         f"{self.cfg.diarization.cluster_distance})")
            if n:
                self.status.emit(_("Merged into {n} participants", n=n))
                self.speakers_changed.emit()
            self._speaker_id.speakers.clear()
        path = tr.rewrite()
        tr.log.write("end: " + ", ".join(f"{k} {v}" for k, v in sorted(tr.log.counts.items())))
        tr.log.close()
        self.last_transcript = tr
        self.notify.emit(saved, str(path))
        self._set_mode(IDLE)
        if self.cfg.llm.auto_summary:
            self.summarize(tr)

    def _stop_captures(self) -> None:
        for c in self._captures:
            c.stop()
        for s in self._segmenters:
            s.flush()
        self._captures, self._segmenters = [], []

    # ------------------------------------------------------------ LLM
    def summarize(self, tr: Transcript | None = None) -> None:
        tr = tr or self.transcript or self.last_transcript
        if tr is None or not tr.segments:
            self.summary_error.emit(_("There is no transcript to summarize"))
            return
        threading.Thread(target=self._summarize, args=(tr,), name="llm", daemon=True).start()

    def cancel_summary(self) -> None:
        self._summary_cancelled = True
        if self._llm:
            self._llm.cancel()

    def _summarize(self, tr: Transcript) -> None:
        try:
            self._summary_cancelled = False
            self._llm = create_client(self.cfg.llm)
            label = self._llm.label
            self.summary_started.emit(label)
            self._llm.on_thinking = lambda s: self.status.emit(
                _("{model} is reasoning… {seconds} s", model=label, seconds=int(s)))
            prompt = fill_prompt(load_prompt(self.cfg.llm.prompt, tr.lang, self.cfg.vocabulary,
                                             self.summary_notes), tr.text())
            t0 = time.monotonic()
            out = self._llm.complete(prompt, self.summary_chunk.emit)
            tr.log.write(f"summary: {label} · {time.monotonic() - t0:.0f} s · {len(prompt)} characters in, "
                         f"{len(out)} out")
            if not out.strip():
                if self._summary_cancelled:
                    self.summary_error.emit(_("Summary cancelled"))
                else:
                    self.summary_error.emit(_("{model} returned no text", model=label))
                return
        except (LLMError, OSError) as exc:
            tr.log.write(f"summary failed: {exc}")
            self.summary_error.emit(str(exc))
            return
        except Exception as exc:  # noqa: BLE001 - never fail silently in the worker thread
            tr.log.write(f"summary failed: {type(exc).__name__}: {exc}")
            self.summary_error.emit(_("Summary failed: {error}", error=f"{type(exc).__name__}: {exc}"))
            return
        finally:
            self._llm = None
            if tr is not self.transcript:
                tr.log.close()
        repl, minutes = parse_summary(out)
        if repl:
            tr.rename_speakers(repl)
            self.speakers_changed.emit()
        tr.summary = minutes
        path = tr.rewrite() if tr is not self.transcript else tr.path
        self.summary_done.emit(minutes, str(path))

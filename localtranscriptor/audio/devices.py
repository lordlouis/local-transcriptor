"""PipeWire/PulseAudio devices and microphone state monitoring.

The microphone can be "off" in three different ways, and all three are detected:
  1. Muted in software (keyboard mute key, GNOME quick settings, pavucontrol):
     PipeWire flags the source with ``Mute: yes``.
  2. Capture volume at 0 %.
  3. A hardware/privacy switch that cuts the signal without telling PipeWire: the
     source delivers samples that are exactly zero. ``SignalWatchdog`` detects this
     while capturing.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import threading
import time
from dataclasses import dataclass
from typing import Callable

from .. import APP_ID
from ..i18n import tr as _


def _pactl(*args: str, timeout: float = 3.0) -> str:
    return subprocess.run(
        ["pactl", *args], capture_output=True, text=True, timeout=timeout, check=False
    ).stdout.strip()


def default_source() -> str:
    return _pactl("get-default-source")


def default_sink() -> str:
    return _pactl("get-default-sink")


def resolve_mic(name: str = "") -> str:
    return name or default_source()


def resolve_monitor(sink: str = "") -> str:
    sink = sink or default_sink()
    return sink if sink.endswith(".monitor") else f"{sink}.monitor"


def list_sources() -> list[tuple[str, str]]:
    """[(name, description)] of real input sources (monitors excluded)."""
    out = _pactl("list", "sources")
    result, name = [], None
    for line in out.splitlines():
        line = line.strip()
        if line.startswith("Name:") or line.startswith("Nombre:"):
            name = line.split(":", 1)[1].strip()
        elif (line.startswith("Description:") or line.startswith("Descripción:")) and name:
            if not name.endswith(".monitor"):
                result.append((name, line.split(":", 1)[1].strip()))
            name = None
    return result


@dataclass
class MicState:
    source: str = ""
    muted: bool = False
    volume_pct: int = 100
    available: bool = True  # False when there is no source or pactl fails
    no_signal: bool = False  # hardware switch detected by the watchdog

    @property
    def is_off(self) -> bool:
        return (not self.available) or self.muted or self.volume_pct == 0 or self.no_signal

    def describe(self) -> str:
        if not self.available:
            return _("No microphone")
        if self.muted:
            return _("Microphone muted")
        if self.volume_pct == 0:
            return _("Microphone volume at 0 %")
        if self.no_signal:
            return _("Microphone has no signal (hardware switch off?)")
        return _("Microphone on ({volume} %)", volume=self.volume_pct)


def query_mic_state(source: str = "") -> MicState:
    src = source or "@DEFAULT_SOURCE@"
    try:
        name = source or default_source()
        if not name:
            return MicState(available=False)
        mute = _pactl("get-source-mute", src)
        vol = _pactl("get-source-volume", src)
    except (OSError, subprocess.SubprocessError):
        return MicState(available=False)
    if not mute:
        return MicState(source=name, available=False)
    m = re.findall(r"(\d+)%", vol)
    volume = min(int(x) for x in m) if m else 100
    return MicState(source=name, muted=mute.lower().endswith(("yes", "sí", "si")), volume_pct=volume)


class MicMonitor:
    """Watch the microphone state in the background.

    Uses ``pactl subscribe`` (immediate events when the mute key is pressed) plus a
    fallback poll every ``poll_sec`` in case an event is missed.
    """

    def __init__(self, on_change: Callable[[MicState], None], source: str = "", poll_sec: float = 3.0):
        self.on_change = on_change
        self.source = source
        self.poll_sec = poll_sec
        self._state = MicState(available=False)
        self._no_signal = False
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._proc: subprocess.Popen | None = None
        self._threads: list[threading.Thread] = []

    @property
    def state(self) -> MicState:
        return self._state

    def start(self) -> None:
        self.refresh()
        if shutil.which("pactl"):
            t = threading.Thread(target=self._subscribe_loop, name="mic-subscribe", daemon=True)
            t.start()
            self._threads.append(t)
        t = threading.Thread(target=self._poll_loop, name="mic-poll", daemon=True)
        t.start()
        self._threads.append(t)

    def stop(self) -> None:
        self._stop.set()
        if self._proc and self._proc.poll() is None:
            self._proc.terminate()

    def set_no_signal(self, value: bool) -> None:
        """Called by the capture watchdog when it sees exact zeros."""
        if value != self._no_signal:
            self._no_signal = value
            self.refresh(force=True)

    def refresh(self, force: bool = False) -> MicState:
        st = query_mic_state(self.source)
        st.no_signal = self._no_signal and not st.muted
        with self._lock:
            changed = force or st != self._state
            self._state = st
        if changed:
            try:
                self.on_change(st)
            except Exception as exc:  # noqa: BLE001
                print(f"[{APP_ID}] error reporting mic state: {exc}")
        return st

    # ------------------------------------------------------------------
    def _subscribe_loop(self) -> None:
        while not self._stop.is_set():
            try:
                self._proc = subprocess.Popen(
                    ["pactl", "subscribe"], stdout=subprocess.PIPE, text=True, bufsize=1
                )
                assert self._proc.stdout
                for line in self._proc.stdout:
                    if self._stop.is_set():
                        break
                    low = line.lower()
                    # "Event 'change' on source #66" / "on server" (default changed); localized pactl too
                    if "source" in low or "server" in low or "fuente" in low or "servidor" in low:
                        self.refresh()
            except OSError:
                pass
            if not self._stop.is_set():
                time.sleep(2)

    def _poll_loop(self) -> None:
        while not self._stop.wait(self.poll_sec):
            self.refresh()

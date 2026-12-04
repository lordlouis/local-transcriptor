"""Cut the audio stream into phrases using VAD probabilities."""
from __future__ import annotations

from collections import deque
from typing import Callable

import numpy as np

from ..config import SAMPLE_RATE
from .capture import BLOCK_SAMPLES


def _blocks(sec: float) -> int:
    return max(1, int(sec * SAMPLE_RATE / BLOCK_SAMPLES))


class VADSegmenter:
    """State machine: silence -> speech -> (sustained silence | max length) -> emit segment.

    ``on_segment(pcm_bytes)`` is called with each complete phrase. ``feed`` returns the
    block's speech probability so meters can be drawn.
    """

    def __init__(
        self,
        vad,
        on_segment: Callable[[bytes], None],
        threshold: float = 0.5,
        silence_sec: float = 0.8,
        max_sec: float = 25.0,
        min_speech_sec: float = 0.35,
        pre_roll_sec: float = 0.3,
    ):
        self.vad = vad
        self.on_segment = on_segment
        self.threshold = threshold
        self.max_silence = _blocks(silence_sec)
        self.max_blocks = _blocks(max_sec)
        self.min_blocks = _blocks(min_speech_sec)
        self.pre_roll: deque[bytes] = deque(maxlen=_blocks(pre_roll_sec))
        self.buffer: list[bytes] = []
        self.speaking = False
        self.silence = 0
        self.voiced = 0

    def feed(self, block: np.ndarray) -> float:
        prob = self.vad(block)
        raw = block.tobytes()
        if prob >= self.threshold:
            if not self.speaking:
                self.speaking = True
                self.buffer.extend(self.pre_roll)
                self.pre_roll.clear()
            self.silence = 0
            self.voiced += 1
            self.buffer.append(raw)
        elif self.speaking:
            self.buffer.append(raw)
            self.silence += 1
            if self.silence >= self.max_silence:
                self._emit()
        else:
            self.pre_roll.append(raw)

        if self.speaking and len(self.buffer) >= self.max_blocks:
            self._emit()
        return prob

    def flush(self) -> None:
        if self.speaking:
            self._emit()

    def _emit(self) -> None:
        if self.voiced >= self.min_blocks:
            self.on_segment(b"".join(self.buffer))
        self.buffer = []
        self.speaking = False
        self.silence = 0
        self.voiced = 0

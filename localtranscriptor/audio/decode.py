"""Decode any audio or video file (or bytes) to 16 kHz mono int16 with PyAV (FFmpeg)."""
from __future__ import annotations

import io
from collections.abc import Iterator
from pathlib import Path

import numpy as np

from ..config import SAMPLE_RATE

# For the file dialog; FFmpeg reads many more.
AUDIO_VIDEO_EXT = ("mp3", "wav", "m4a", "aac", "ogg", "oga", "opus", "flac", "wma", "amr", "aiff", "aif",
                   "mp4", "m4v", "mkv", "webm", "mov", "avi", "wmv", "3gp", "mpeg", "mpg", "ts")


class DecodeError(RuntimeError):
    pass


def duration(src: str | Path | bytes) -> float:
    """Seconds of audio (0 if unknown)."""
    import av

    try:
        with av.open(io.BytesIO(src) if isinstance(src, bytes) else str(src)) as c:
            if c.duration:
                return c.duration / av.time_base
            s = c.streams.audio[0]
            return float(s.duration * s.time_base) if s.duration else 0.0
    except (av.error.FFmpegError, IndexError, OSError):
        return 0.0


def iter_pcm(src: str | Path | bytes, chunk: int = SAMPLE_RATE) -> Iterator[np.ndarray]:
    """Yield int16 arrays of ``chunk`` samples (the last one shorter): 16 kHz, mono."""
    import av

    try:
        container = av.open(io.BytesIO(src) if isinstance(src, bytes) else str(src))
    except (av.error.FFmpegError, OSError) as exc:
        raise DecodeError(str(exc)) from exc
    with container:
        if not container.streams.audio:
            raise DecodeError("no audio track")
        stream = container.streams.audio[0]
        stream.thread_type = "AUTO"
        resampler = av.AudioResampler(format="s16", layout="mono", rate=SAMPLE_RATE)
        buf = np.zeros(0, dtype=np.int16)

        def frames():
            try:
                for frame in container.decode(stream):
                    yield from resampler.resample(frame)
            except av.error.FFmpegError as exc:  # a damaged tail: keep what was decoded
                if not buf.size:
                    raise DecodeError(str(exc)) from exc
            yield from resampler.resample(None)

        for f in frames():
            buf = np.concatenate([buf, f.to_ndarray().reshape(-1)])
            while len(buf) >= chunk:
                yield buf[:chunk]
                buf = buf[chunk:]
        if len(buf):
            yield buf


def decode_all(src: str | Path | bytes) -> np.ndarray:
    parts = list(iter_pcm(src))
    return np.concatenate(parts) if parts else np.zeros(0, dtype=np.int16)

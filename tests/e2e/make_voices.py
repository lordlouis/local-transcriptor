"""Generate the synthetic voices for the end-to-end tests (Coqui XTTS v2, Spanish).

    COQUI_TOS_AGREED=1 python tests/e2e/make_voices.py [output dir]

Output (default ~/.cache/local-transcriptor-tests/voices): one 16 kHz mono WAV per line
of script.json. The tests skip when the folder is missing. Takes ~5 minutes on CPU.
"""
from __future__ import annotations

import json
import sys
import wave
from pathlib import Path

import numpy as np

HERE = Path(__file__).parent
DEFAULT_OUT = Path.home() / ".cache" / "local-transcriptor-tests" / "voices"


def main() -> None:
    from TTS.api import TTS

    out = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_OUT
    out.mkdir(parents=True, exist_ok=True)
    script = json.loads((HERE / "script.json").read_text(encoding="utf-8"))
    tts = TTS("tts_models/multilingual/multi-dataset/xtts_v2").to("cpu")
    for line in script["dictation"] + script["meeting"]:
        path = out / f"{line['id']}.wav"
        if path.exists():
            continue
        audio = np.asarray(tts.tts(text=line["text"], language="es", speaker=line["voice"]), dtype=np.float32)
        sr = tts.synthesizer.output_sample_rate
        idx = np.linspace(0, len(audio) - 1, int(len(audio) * 16000 / sr))  # to 16 kHz
        pcm = (np.clip(np.interp(idx, np.arange(len(audio)), audio), -1, 1) * 32767).astype(np.int16)
        with wave.open(str(path), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(16000)
            w.writeframes(pcm.tobytes())
        print(path.name, flush=True)


if __name__ == "__main__":
    main()

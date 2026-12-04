"""Voice activity detection (VAD) on CPU.

Priority: Silero VAD through ONNX Runtime on CPU (1 thread, no torch) -> Silero
through torch -> energy detector. Each instance keeps its own recurrent state, so
create one per channel.
"""
from __future__ import annotations

import os

import numpy as np

from .. import APP_ID
from ..config import SAMPLE_RATE
from ..i18n import tr as _


def _silero_onnx_path() -> str | None:
    bundled = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "silero_vad.onnx")
    if os.path.exists(bundled):  # bundled (MIT, github.com/snakers4/silero-vad)
        return bundled
    try:
        import importlib.util

        spec = importlib.util.find_spec("silero_vad")
        if spec and spec.origin:
            path = os.path.join(os.path.dirname(spec.origin), "data", "silero_vad.onnx")
            if os.path.exists(path):
                return path
    except Exception:  # noqa: BLE001
        pass
    return None


class SileroOnnxVAD:
    name = "Silero VAD (ONNX · CPU)"

    def __init__(self, path: str):
        import onnxruntime as ort

        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 1
        opts.inter_op_num_threads = 1
        opts.log_severity_level = 3
        self.sess = ort.InferenceSession(path, sess_options=opts, providers=["CPUExecutionProvider"])
        self.sr = np.array(SAMPLE_RATE, dtype=np.int64)
        self.reset()

    def reset(self) -> None:
        self.state = np.zeros((2, 1, 128), dtype=np.float32)
        self.context = np.zeros((1, 64), dtype=np.float32)

    def __call__(self, block: np.ndarray) -> float:
        x = (block.astype(np.float32) / 32768.0).reshape(1, -1)
        x = np.concatenate([self.context, x], axis=1)
        out, self.state = self.sess.run(None, {"input": x, "state": self.state, "sr": self.sr})
        self.context = x[:, -64:]
        return float(out[0][0])


class SileroTorchVAD:
    name = "Silero VAD (torch · CPU)"

    def __init__(self):
        import torch
        from silero_vad import load_silero_vad

        self.torch = torch
        self.model = load_silero_vad()

    def reset(self) -> None:
        self.model.reset_states()

    def __call__(self, block: np.ndarray) -> float:
        with self.torch.no_grad():
            t = self.torch.from_numpy(block.astype(np.float32) / 32768.0)
            return float(self.model(t, SAMPLE_RATE).item())


class EnergyVAD:
    @property
    def name(self) -> str:
        return _("Energy (fallback)")

    def __init__(self, floor: float = 300.0):
        self.floor = floor

    def reset(self) -> None:
        pass

    def __call__(self, block: np.ndarray) -> float:
        rms = float(np.sqrt(np.mean(block.astype(np.float32) ** 2)))
        return min(1.0, rms / (self.floor * 2))


def create_vad():
    path = _silero_onnx_path()
    if path:
        try:
            return SileroOnnxVAD(path)
        except Exception as exc:  # noqa: BLE001
            print(f"[{APP_ID}] Silero ONNX not available ({exc}); trying torch")
    try:
        return SileroTorchVAD()
    except Exception as exc:  # noqa: BLE001
        print(f"[{APP_ID}] Silero torch not available ({exc}); using energy VAD")
    return EnergyVAD()


def rms_level(block: np.ndarray) -> float:
    """0..1 level for UI meters (roughly logarithmic)."""
    rms = float(np.sqrt(np.mean(block.astype(np.float32) ** 2))) / 32768.0
    if rms <= 1e-5:
        return 0.0
    db = 20 * np.log10(rms)  # -100..0
    return float(np.clip((db + 60) / 60, 0.0, 1.0))

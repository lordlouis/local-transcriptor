"""Accelerator detection and workload placement.

Default placement (designed for Intel Core Ultra with NPU):
  * NPU  -> Whisper (STT): low power, frees CPU/GPU.
  * CPU  -> Silero VAD (ONNX, ~0.1 ms per block) and ECAPA voice embeddings.
  * GPU  -> Whisper fallback when there is no NPU; local LLMs (llama.cpp on a dGPU).
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache

from .i18n import tr as _


@dataclass
class HardwareInfo:
    cpu_name: str = "CPU"
    cpu_threads: int = os.cpu_count() or 1
    ov_devices: dict = field(default_factory=dict)  # {"NPU": "Intel(R) AI Boost", ...}
    openvino_version: str = ""

    @property
    def has_npu(self) -> bool:
        return "NPU" in self.ov_devices

    def best_stt_device(self, preferred: str = "AUTO") -> str:
        if preferred and preferred != "AUTO":
            if preferred in self.ov_devices or any(d.startswith(preferred) for d in self.ov_devices):
                return preferred
        for dev in ("NPU", "GPU", "CPU"):
            if any(d == dev or d.startswith(dev + ".") for d in self.ov_devices):
                return dev
        return "CPU"

    def summary(self) -> str:
        devs = ", ".join(f"{k}: {v}" for k, v in self.ov_devices.items()) or _("OpenVINO not available")
        return _("{cpu} ({threads} threads) | {devices}", cpu=self.cpu_name, threads=self.cpu_threads, devices=devs)


@lru_cache(maxsize=1)
def detect() -> HardwareInfo:
    info = HardwareInfo()
    try:
        with open("/proc/cpuinfo", encoding="utf-8") as fh:
            for line in fh:
                if line.startswith("model name"):
                    info.cpu_name = line.split(":", 1)[1].strip()
                    break
    except OSError:
        import platform

        info.cpu_name = platform.processor() or platform.machine() or "CPU"
    try:
        import openvino as ov

        core = ov.Core()
        info.openvino_version = ov.__version__ if hasattr(ov, "__version__") else ov.get_version()
        for dev in core.available_devices:
            try:
                info.ov_devices[dev] = core.get_property(dev, "FULL_DEVICE_NAME")
            except Exception:  # noqa: BLE001 - some plugins do not expose a name
                info.ov_devices[dev] = dev
    except Exception:  # noqa: BLE001 - OpenVINO is optional
        pass
    return info


def limit_cpu_threads(n: int) -> None:
    """Keep numpy/torch/onnx from grabbing every core."""
    for var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
        os.environ.setdefault(var, str(n))

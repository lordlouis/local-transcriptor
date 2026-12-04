"""Model catalog, lookup and download (no extra dependencies: httpx only).

The Whisper models are published already converted to OpenVINO by Intel on Hugging
Face (``OpenVINO`` organization) and run on NPU, GPU and CPU.
"""
from __future__ import annotations

import hashlib
import os
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import httpx

from .config import AppConfig
from .i18n import tr as _

HF = os.environ.get("HF_ENDPOINT", "https://huggingface.co").rstrip("/")


@dataclass(frozen=True)
class ModelInfo:
    id: str
    repo: str
    size_mb: int
    _description: str

    @property
    def description(self) -> str:
        return _(self._description)


WHISPER_MODELS = [
    ModelInfo("whisper-large-v3-turbo-int8-ov", "OpenVINO/whisper-large-v3-turbo-int8-ov", 830,
              "Large v3 Turbo INT8 · best accuracy/speed (recommended with NPU)"),
    ModelInfo("whisper-medium-int8-ov", "OpenVINO/whisper-medium-int8-ov", 785, "Medium INT8 · machines without NPU"),
    ModelInfo("whisper-small-int8-ov", "OpenVINO/whisper-small-int8-ov", 260, "Small INT8 · light, modest CPU"),
    ModelInfo("whisper-base-int8-ov", "OpenVINO/whisper-base-int8-ov", 85, "Base INT8 · smallest, lower accuracy"),
]
REQUIRED_FILES = ("openvino_encoder_model.xml", "openvino_decoder_model.xml", "openvino_tokenizer.xml")


def catalog_entry(model_id: str) -> ModelInfo | None:
    return next((m for m in WHISPER_MODELS if m.id == model_id), None)


def is_valid_model_dir(path: Path) -> bool:
    return path.is_dir() and all((path / f).exists() for f in REQUIRED_FILES)


def whisper_path(cfg: AppConfig) -> Path:
    """Where the configured Whisper model is (or will be downloaded to)."""
    if cfg.stt.model_path:
        return Path(cfg.stt.model_path).expanduser()
    return cfg.models_path / cfg.stt.model_id


def whisper_ready(cfg: AppConfig) -> bool:
    return is_valid_model_dir(whisper_path(cfg))


def find_existing_models(extra_dirs: list[str] | None = None) -> list[Path]:
    """Find OpenVINO Whisper models already on disk (to avoid downloading twice)."""
    dirs = [Path(d).expanduser() for d in (extra_dirs or [])]
    dirs += [Path(d).expanduser() for d in os.environ.get("LOCALTRANSCRIPTOR_MODEL_DIRS", "").split(":") if d]
    hf_cache = Path(os.environ.get("HF_HOME", Path.home() / ".cache/huggingface")) / "hub"
    found = []
    for base in dirs:
        if base.is_dir():
            found += [p for p in base.iterdir() if "whisper" in p.name.lower() and is_valid_model_dir(p)]
    if hf_cache.is_dir():
        for repo in hf_cache.glob("models--OpenVINO--whisper-*"):
            for snap in (repo / "snapshots").glob("*"):
                if is_valid_model_dir(snap):
                    found.append(snap)
    return found


class DownloadCancelled(Exception):
    pass


def download_repo(repo: str, dest: Path, progress: Callable[[int, int, str], None] | None = None,
                  cancelled: Callable[[], bool] = lambda: False) -> Path:
    """Download a Hugging Face repo into ``dest`` (atomic: uses a .partial folder)."""
    with httpx.Client(follow_redirects=True, timeout=httpx.Timeout(60, connect=15)) as client:
        r = client.get(f"{HF}/api/models/{repo}/tree/main")
        r.raise_for_status()
        files = [f for f in r.json() if f.get("type") == "file" and not f["path"].startswith(".")]
        total = sum(int(f.get("size", 0)) for f in files)
        tmp = dest.with_name(dest.name + ".partial")
        tmp.mkdir(parents=True, exist_ok=True)
        done = 0
        for f in files:
            target = tmp / f["path"]
            size = int(f.get("size", 0))
            if target.exists() and target.stat().st_size == size:  # resume interrupted downloads
                done += size
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            sha = hashlib.sha256() if f.get("lfs") else None
            with client.stream("GET", f"{HF}/{repo}/resolve/main/{f['path']}") as resp:
                resp.raise_for_status()
                with open(target.with_suffix(target.suffix + ".tmp"), "wb") as out:
                    for chunk in resp.iter_bytes(1 << 20):
                        if cancelled():
                            raise DownloadCancelled()
                        out.write(chunk)
                        if sha:
                            sha.update(chunk)
                        done += len(chunk)
                        if progress:
                            progress(done, total, f["path"])
            if sha and sha.hexdigest() != f["lfs"]["oid"]:
                raise IOError(_("SHA256 mismatch in {file}", file=f["path"]))
            target.with_suffix(target.suffix + ".tmp").replace(target)
        if dest.exists():
            shutil.rmtree(dest)
        tmp.replace(dest)
    return dest


def download_whisper(cfg: AppConfig, progress=None, cancelled=lambda: False) -> Path:
    info = catalog_entry(cfg.stt.model_id)
    if info is None:
        raise ValueError(_("Unknown model: {model}", model=cfg.stt.model_id))
    return download_repo(info.repo, cfg.models_path / info.id, progress, cancelled)


def ensure_whisper(cfg: AppConfig, progress=None) -> Path:
    path = whisper_path(cfg)
    if is_valid_model_dir(path):
        return path
    if cfg.stt.model_path:
        raise FileNotFoundError(_("No valid OpenVINO model in {path}", path=path))
    return download_whisper(cfg, progress)

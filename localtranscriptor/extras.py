"""Optional components installed in the user's data folder, outside the app's environment.

Speaker identification needs torch + speechbrain (~700 MB). They go to
``<data dir>/extras/py3XX`` instead of the app's Python environment, so they:

* survive app updates (the .deb and the installers recreate that environment),
* install without administrator rights (the environment is in /opt or /Applications),
* can be installed from a button in the app.

``activate()`` appends the folder to ``sys.path`` (after the app's own packages, which
take precedence).
"""
from __future__ import annotations

import importlib
import importlib.util
import os
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

from .config import DATA_DIR

TORCH_CPU_INDEX = "https://download.pytorch.org/whl/cpu"
# torch and torchaudio from the CPU index: from PyPI, Linux gets the CUDA build (~2.5 GB).
# Exact versions (the set the app was tested with). With uv, only torch and torchaudio may
# come from the PyTorch index ("explicit" index in a generated pyproject.toml) and the rest
# only from PyPI: no "unsafe-best-match" picking the highest version across both, so an
# upload to either index under a name the other one serves cannot slip in (dependency
# confusion), and the PyTorch mirror's old copies of requests/urllib3 are not used.
TORCH_FROM_INDEX = ("torch", "torchaudio")
DIARIZATION = ["torch==2.15.0", "torchaudio==2.11.1", "speechbrain==1.1.2", "scipy==1.18.1"]
DIARIZATION_MB = 700


def extras_dir() -> Path:
    return DATA_DIR / "extras" / f"py{sys.version_info.major}{sys.version_info.minor}"


def activate() -> None:
    d = str(extras_dir())
    if Path(d).is_dir() and d not in sys.path:
        sys.path.append(d)
        importlib.invalidate_caches()


def diarization_available() -> bool:
    activate()
    return all(importlib.util.find_spec(m) is not None for m in ("torch", "speechbrain", "scipy"))


def _uv() -> str | None:
    """The uv bundled with the installers, or one on PATH."""
    base = Path(sys.prefix).parent
    for c in (base / "bin" / "uv", base / "uv.exe", base / "uv"):
        if c.is_file() and os.access(c, os.X_OK):
            return str(c)
    return shutil.which("uv")


def requirements_project(packages: list[str]) -> str:
    """pyproject.toml for ``uv pip install -r``: ``packages``, with torch/torchaudio pinned to the CPU index."""
    deps = ", ".join(f'"{p}"' for p in packages)
    sources = "\n".join(f'{name} = {{ index = "pytorch-cpu" }}' for name in TORCH_FROM_INDEX)
    return ('[project]\nname = "local-transcriptor-extras"\nversion = "0"\nrequires-python = ">=3.11"\n'
            f"dependencies = [{deps}]\n\n"
            f'[[tool.uv.index]]\nname = "pytorch-cpu"\nurl = "{TORCH_CPU_INDEX}"\nexplicit = true\n\n'
            f"[tool.uv.sources]\n{sources}\n")


def _requirements_dir(target: Path) -> Path:
    return target.with_name(target.name + ".req")


def install_command(target: Path, packages: list[str]) -> list[str]:
    uv = _uv()
    if uv:
        req = _requirements_dir(target)
        req.mkdir(parents=True, exist_ok=True)
        (req / "pyproject.toml").write_text(requirements_project(packages), encoding="utf-8")
        return [uv, "pip", "install", "--python", sys.executable, "--target", str(target),
                "-r", str(req / "pyproject.toml")]
    # pip has no per-package index: the exact versions above are what keeps it to the tested set.
    return [sys.executable, "-m", "pip", "install", "--target", str(target),
            "--extra-index-url", TORCH_CPU_INDEX, *packages]


def _no_window() -> dict:
    return {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}


def _run(cmd: list[str], log: Callable[[str], None], env: dict | None = None,
         cancelled: Callable[[], bool] = lambda: False) -> int:
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                            errors="replace", env=env, **_no_window())
    assert proc.stdout
    for line in proc.stdout:
        if cancelled():
            proc.terminate()
            break
        if line.strip():
            log(line.rstrip())
    return proc.wait()


class InstallError(RuntimeError):
    pass


def install_diarization(ecapa_dir: Path, log: Callable[[str], None] = print,
                        cancelled: Callable[[], bool] = lambda: False) -> None:
    """Install torch + speechbrain into extras_dir() and download the ECAPA model."""
    from .i18n import tr as _

    final = extras_dir()
    if not diarization_available():
        tmp = final.with_name(final.name + ".partial")
        shutil.rmtree(tmp, ignore_errors=True)
        tmp.parent.mkdir(parents=True, exist_ok=True)
        env = {**os.environ, "UV_NO_CONFIG": "1"}
        log(_("Downloading torch and speechbrain (~{mb} MB)…", mb=DIARIZATION_MB))
        try:
            rc = _run(install_command(tmp, DIARIZATION), log, env, cancelled)
        finally:
            shutil.rmtree(_requirements_dir(tmp), ignore_errors=True)
        if cancelled():
            shutil.rmtree(tmp, ignore_errors=True)
            raise InstallError(_("Cancelled"))
        if rc != 0:
            shutil.rmtree(tmp, ignore_errors=True)
            raise InstallError(_("The installation failed (exit {code})", code=rc))
        # Keep anything already in the folder (another optional component), add the new files.
        if final.exists():
            shutil.copytree(tmp, final, dirs_exist_ok=True)
            shutil.rmtree(tmp, ignore_errors=True)
        else:
            tmp.rename(final)
        activate()
    if not (ecapa_dir / "embedding_model.ckpt").exists():
        log(_("Downloading the ECAPA speaker identification model…"))
        env = {**os.environ, "PYTHONPATH": str(final)}
        rc = _run([sys.executable, "-c",
                   "import sys; from speechbrain.inference.speaker import EncoderClassifier as E;"
                   "E.from_hparams(source='speechbrain/spkrec-ecapa-voxceleb', savedir=sys.argv[1])",
                   str(ecapa_dir)], log, env, cancelled)
        if rc != 0:
            raise InstallError(_("The ECAPA model could not be downloaded (exit {code})", code=rc))
    log(_("Speaker identification installed"))


def remove_diarization() -> None:
    shutil.rmtree(extras_dir(), ignore_errors=True)

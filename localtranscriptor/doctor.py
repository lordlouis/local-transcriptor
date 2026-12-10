"""Machine check: what works, what is missing and how to fix it.

Used from the terminal (``local-transcriptor doctor``), the first-run wizard and
*Settings → Diagnostics*.
"""
from __future__ import annotations

import importlib.util
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass, field

from .config import AppConfig
from .fixes import appindicator_uuid
from .i18n import tr as _
from .platforms import IS_LINUX, IS_MAC, IS_WINDOWS

OK, WARN, FAIL = "ok", "warn", "fail"


@dataclass
class Check:
    area: str
    name: str
    status: str
    detail: str = ""
    fix: str = ""
    actions: list[str] = field(default_factory=list)  # automatic fixes, see fixes.py


def _mod(name: str) -> bool:
    return importlib.util.find_spec(name) is not None


def _install(*deps: str) -> str:
    """Install command for this distro, e.g. "sudo dnf install libnotify" (names in distro.PACKAGES)."""
    from . import distro

    return distro.install_hint(*deps)


def _install_actions(*deps: str) -> list[str]:
    """Automatic fix: install the packages, when the package manager is known."""
    from . import distro

    return [f"pkg:{d}" for d in deps] if distro.manager() else []


def run_checks(cfg: AppConfig | None = None) -> list[Check]:
    from . import models
    from .hardware import detect

    cfg = cfg or AppConfig.load()
    c: list[Check] = []
    pip = f"{sys.executable} -m pip install"

    # --- Python
    py = "Python"
    c.append(Check(py, f"Python {sys.version.split()[0]}", OK if sys.version_info >= (3, 11) else FAIL,
                   sys.executable, _("Python 3.11 or newer is required")))
    for mod, pkg in (("PySide6", "PySide6-Essentials"), ("numpy", "numpy"), ("httpx", "httpx"), ("yaml", "PyYAML")):
        c.append(Check(py, pkg, OK if _mod(mod) else FAIL, "", f"{pip} {pkg}"))

    # --- Acceleration
    acc = _("Acceleration")
    hw = detect()
    ov = _mod("openvino_genai")
    c.append(Check(acc, "OpenVINO GenAI", OK if ov else WARN,
                   f"OpenVINO {hw.openvino_version}" if ov else _("only a remote STT service will work"),
                   f"{pip} openvino-genai"))
    c.append(Check(acc, _("Devices"), OK if hw.ov_devices else WARN, ", ".join(hw.ov_devices) or _("none")))
    accel = "/dev/accel/accel0"
    if IS_MAC:
        pass  # Apple Silicon: OpenVINO runs Whisper on the CPU
    elif IS_WINDOWS:
        c.append(Check(acc, "Intel NPU", OK if hw.has_npu else WARN,
                       _("available") if hw.has_npu else _("not detected; Whisper will use GPU or CPU"),
                       "" if hw.has_npu else _("If your CPU is a Core Ultra, update the Intel NPU driver: {url}",
                                               url="https://www.intel.com/content/www/us/en/download/794734/")))
    elif os.path.exists(accel):
        rw = os.access(accel, os.R_OK | os.W_OK)
        c.append(Check(acc, "Intel NPU", OK if (rw and hw.has_npu) else WARN,
                       _("available") if hw.has_npu else (_("no permission") if not rw else _("OpenVINO cannot see it")),
                       _("sudo usermod -aG render $USER  (then log in again)") if not rw else
                       _("Install the driver: {url}", url="https://github.com/intel/linux-npu-driver/releases"),
                       ["udev"] if not rw else []))
    else:
        c.append(Check(acc, "Intel NPU", WARN, _("not detected; Whisper will use GPU or CPU"),
                       _("If your CPU is a Core Ultra, install {url}", url="https://github.com/intel/linux-npu-driver")))
    c.append(Check(acc, "Silero VAD (ONNX)", OK if _mod("onnxruntime") else WARN,
                   "" if _mod("onnxruntime") else _("the energy detector will be used"), f"{pip} onnxruntime"))

    # --- Models
    mdl = _("Models")
    wp = models.whisper_path(cfg)
    ready = models.is_valid_model_dir(wp)
    info = models.catalog_entry(cfg.stt.model_id)
    c.append(Check(mdl, f"Whisper ({cfg.stt.model_id if not cfg.stt.model_path else _('custom path')})",
                   OK if ready else WARN, str(wp),
                   "" if ready else _("local-transcriptor setup  (downloads ~{size} MB)",
                                      size=info.size_mb if info else "?"),
                   [] if ready or cfg.stt.backend == "remote" else ["whisper"]))
    from .extras import diarization_available

    diar = diarization_available()
    c.append(Check(mdl, _("Speaker identification"), OK if diar else WARN,
                   "speechbrain + torch (CPU)" if diar else _("optional; not installed"),
                   _("Preferences → Audio → Install speaker identification")))

    if IS_LINUX:
        _linux_audio_desktop(c)
    else:
        _audio_desktop_win_mac(c, cfg)

    # --- LLM
    from .llm.backends import backend_label, detect as detect_llm, resolve_backend

    statuses = detect_llm(cfg.llm)
    chosen = resolve_backend(cfg.llm, statuses)
    any_ok = any(s.available for s in statuses.values())
    for bid, st in statuses.items():
        mark = "  ← " + _("in use") if bid == chosen else ""
        c.append(Check("LLM", backend_label(bid), OK if st.available else (WARN if not any_ok else OK),
                       st.detail + mark,
                       "" if st.available or any_ok else
                       _("Install Goose ({goose}) or Ollama ({ollama})",
                         goose="https://block.github.io/goose", ollama="https://ollama.com")))
    if not any_ok:
        c[-1].status = WARN
    return c


def _linux_audio_desktop(c: list[Check]) -> None:
    # --- Audio
    aud = "Audio"
    for cmd in ("pactl", "parec"):
        c.append(Check(aud, cmd, OK if shutil.which(cmd) else FAIL, "", _install("pulse"), _install_actions("pulse")))
    if shutil.which("pactl"):
        info_srv = subprocess.run(["pactl", "info"], capture_output=True, text=True,
                                  env=dict(os.environ, LC_ALL="C")).stdout
        c.append(Check(aud, _("Sound server"), OK if "PipeWire" in info_srv or "Pulse" in info_srv else WARN,
                       next((ln.split(":", 1)[1].strip() for ln in info_srv.splitlines() if "Server Name" in ln), "?")))

    # --- Desktop
    dsk = _("Desktop")
    tool = None
    uinput = os.access("/dev/uinput", os.W_OK)
    if shutil.which("dotool"):
        tool = ("dotool", uinput, _("sudo usermod -aG input $USER  and the dotool udev rule (80-dotool.rules)"),
                ["udev"])
    elif shutil.which("ydotool"):
        sock = os.environ.get("YDOTOOL_SOCKET", f"/run/user/{os.getuid()}/.ydotool_socket")
        tool = ("ydotool", os.path.exists(sock) or os.path.exists("/tmp/.ydotool_socket"),
                _("systemctl --user enable --now ydotool  (or the ydotoold service)"),
                ([] if uinput else ["udev"]) + ["ydotool"])
    if tool:
        detail = "" if tool[1] else _("no permission / service stopped")
        fix = tool[2]
        if tool[0] == "ydotool" and tool[1]:
            detail = _("text with accents or ñ is copied to the clipboard instead")
            fix = _("to type it, build dotool: {url}", url="https://git.sr.ht/~geb/dotool")
        c.append(Check(dsk, _("Type text ({tool})", tool=tool[0]), OK if tool[1] else WARN, detail, fix,
                       [] if tool[1] else tool[3]))
    else:
        c.append(Check(dsk, _("Type text"), WARN, _("dictation will only be copied to the clipboard"),
                       _install("ydotool") + "  ·  " + _("or build dotool: {url}", url="https://git.sr.ht/~geb/dotool"),
                       _install_actions("ydotool") + ["udev", "ydotool"] if _install_actions("ydotool") else []))
    c.append(Check(dsk, _("Clipboard (wl-copy)"), OK if shutil.which("wl-copy") else WARN, "", _install("wl-clipboard"),
                   _install_actions("wl-clipboard")))
    c.append(Check(dsk, _("Notifications"), OK if shutil.which("notify-send") else WARN, "", _install("notify"),
                   _install_actions("notify")))
    if shutil.which("gnome-extensions"):
        run = lambda *a: subprocess.run(["gnome-extensions", "list", *a], capture_output=True, text=True).stdout
        has = "appindicator" in run("--enabled").lower()
        installed = "appindicator" in run().lower()
        c.append(Check(dsk, _("Tray icon (AppIndicator)"), OK if has else WARN, "",
                       _install("appindicator") + " && gnome-extensions enable " + appindicator_uuid(),
                       ([] if installed else _install_actions("appindicator")) + ["appindicator"]))


def _audio_desktop_win_mac(c: list[Check], cfg: AppConfig) -> None:
    from .audio import devices
    from .output import mac_accessibility_trusted

    pip = f"{sys.executable} -m pip install"
    aud = "Audio"
    if not _mod("soundcard"):
        c.append(Check(aud, "soundcard", FAIL, _("needed to record audio"), f"{pip} soundcard"))
    else:
        mic = devices.resolve_mic(cfg.audio.mic_source)
        c.append(Check(aud, _("Microphone"), OK if mic else WARN, mic or _("none found"),
                       _("Connect a microphone or allow access in the system privacy settings")))
        system = devices.resolve_monitor(cfg.audio.system_sink)
        if IS_WINDOWS:
            c.append(Check(aud, _("System audio (WASAPI loopback)"), OK if system.split(":", 1)[1] else WARN,
                           system.split(":", 1)[1] or _("no output device")))
        else:
            c.append(Check(aud, _("System audio"), OK if system else WARN,
                           system or _("macOS cannot record other apps by itself; meetings record the mic only"),
                           "" if system else _("Install BlackHole ({url}) and send the meeting audio to it "
                                               "with a Multi-Output Device", url="https://existential.audio/blackhole/")))

    dsk = _("Desktop")
    c.append(Check(dsk, _("Type text and global shortcuts (pynput)"), OK if _mod("pynput") else WARN,
                   "" if _mod("pynput") else _("dictation will only be copied to the clipboard"), f"{pip} pynput"))
    if IS_MAC:
        trusted = mac_accessibility_trusted()
        c.append(Check(dsk, _("Accessibility permission"), OK if trusted else WARN,
                       "" if trusted else _("needed to type the dictation and to use global shortcuts"),
                       _("System Settings → Privacy & Security → Accessibility → enable {app}", app="Local Transcriptor")))


def missing_python_packages(checks: list[Check]) -> list[str]:
    return [ch.name for ch in checks if ch.area == "Python" and ch.status == FAIL and not ch.name.startswith("Python")]


def print_report(checks: list[Check]) -> int:
    icons = {OK: "\033[32m✔\033[0m", WARN: "\033[33m!\033[0m", FAIL: "\033[31m✘\033[0m"}
    area = None
    for ch in checks:
        if ch.area != area:
            area = ch.area
            print(f"\n\033[1m{area}\033[0m")
        line = f"  {icons[ch.status]} {ch.name}"
        if ch.detail:
            line += f"  \033[2m{ch.detail}\033[0m"
        print(line)
        if ch.status != OK and ch.fix:
            print(f"      → {ch.fix}")
    fails = sum(ch.status == FAIL for ch in checks)
    warns = sum(ch.status == WARN for ch in checks)
    print("\n" + _("{errors} errors, {warnings} warnings", errors=fails, warnings=warns))
    return 1 if fails else 0

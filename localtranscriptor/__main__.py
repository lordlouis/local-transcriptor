"""Entry point.

  local-transcriptor [--hidden|--show]       open the app (tray + window)
  local-transcriptor doctor                  dependency check
  local-transcriptor setup [options]         download models, extras, shortcuts, autostart, LLM
  local-transcriptor llm                     detected LLM backends, providers and models
  local-transcriptor models                  Whisper model catalog
  local-transcriptor mic-watch               test microphone-off detection
  local-transcriptor hw                      detected accelerators
  local-transcriptor unintegrate             remove the user's shortcuts and autostart
  local-transcriptor ctl <command>           same as local-transcriptor-ctl
  local-transcriptor selftest [--wav F]      check this build end to end (CI)
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

from .i18n import set_language, tr as _
from .platforms import FROZEN, default_shortcut

TORCH_CPU_INDEX = "https://download.pytorch.org/whl/cpu"


def main() -> int:
    argv = sys.argv[1:]
    legacy = {"--hw": "hw", "--mic-watch": "mic-watch"}  # older flags
    if argv and argv[0] in legacy:
        argv[0] = legacy[argv[0]]
    if argv and argv[0] == "ctl":
        from .ctl import main as ctl_main

        sys.argv = [sys.argv[0], *argv[1:]]
        return ctl_main()
    if not argv or argv[0].startswith("-") and argv[0] not in ("-h", "--help"):
        from .app import run

        return run([sys.argv[0], *argv])

    from .config import AppConfig

    set_language(AppConfig.load().ui_language)
    p = argparse.ArgumentParser(prog="local-transcriptor", description=__doc__,
                                formatter_class=argparse.RawTextHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("doctor", help=_("dependency check"))
    sub.add_parser("models", help=_("model catalog"))
    sub.add_parser("llm", help=_("detected LLM backends and models"))
    sub.add_parser("hw", help=_("accelerators"))
    sub.add_parser("mic-watch", help=_("microphone test"))
    sub.add_parser("unintegrate", help=_("remove shortcuts and autostart"))
    s = sub.add_parser("setup", help=_("prepare this machine"))
    s.add_argument("--model", help=_("catalog id (local-transcriptor models)"))
    s.add_argument("--model-path", help=_("use an existing OpenVINO model at this path"))
    s.add_argument("--diarization", action="store_true", help=_("install CPU torch + speechbrain and fetch ECAPA"))
    s.add_argument("--ecapa-path", help=_("use an existing ECAPA model folder (with --diarization)"))
    s.add_argument("--shortcuts", action="store_true", help=_("create GNOME global shortcuts"))
    s.add_argument("--dictate-key", default=default_shortcut("dictate"))
    s.add_argument("--meeting-key", default=default_shortcut("meeting"))
    s.add_argument("--replace-legacy", action="store_true", help=_("repoint the dictar_global.sh shortcut"))
    s.add_argument("--autostart", action="store_true", help=_("start with the session"))
    s.add_argument("--download", action="store_true",
                   help=_("download the Whisper model if it is missing, even when other options are given"))
    s.add_argument("--no-download", action="store_true", help=_("do not download the Whisper model"))
    s.add_argument("--llm", choices=["auto", "goose", "ollama", "openai", "command"],
                   help=_("LLM backend for summaries (default: detect)"))
    s.add_argument("--llm-provider", help=_("provider within the backend"))
    s.add_argument("--llm-model", help=_("model name"))
    s.add_argument("--language", choices=["auto", "en", "es"], help=_("interface language"))
    from .selftest import add_parser as add_selftest

    add_selftest(sub)
    a = p.parse_args(argv)
    if a.cmd == "selftest":
        from .selftest import run as run_selftest

        return run_selftest(a)

    if a.cmd == "doctor":
        from .doctor import print_report, run_checks

        return print_report(run_checks())
    if a.cmd == "models":
        from .models import WHISPER_MODELS

        for m in WHISPER_MODELS:
            print(f"  {m.id:34} {m.size_mb:5d} MB  {m.description}")
        return 0
    if a.cmd == "llm":
        return llm_report(AppConfig.load())
    if a.cmd == "hw":
        from .hardware import detect

        print(detect().summary())
        return 0
    if a.cmd == "mic-watch":
        return mic_watch()
    if a.cmd == "unintegrate":
        from . import desktop

        desktop.remove_all()
        print(_("Shortcuts and autostart removed."))
        return 0
    return setup(a)


def llm_report(cfg, show_models: bool = True) -> int:
    from .llm.backends import backend_label, detect, get_backend, resolve_backend

    statuses = detect(cfg.llm)
    chosen = resolve_backend(cfg.llm, statuses)
    for bid, st in statuses.items():
        mark = "\033[32m✔\033[0m" if st.available else "\033[2m·\033[0m"
        star = "  ← " + _("in use") if bid == chosen else ""
        print(f"{mark} \033[1m{backend_label(bid)}\033[0m  \033[2m{st.detail}\033[0m{star}")
        if not (st.available and show_models):
            continue
        b = get_backend(bid, cfg.llm)
        for prov in b.providers()[:8]:
            models = b.models(prov.name)
            shown = ", ".join(models[:6]) + (" …" if len(models) > 6 else "")
            print(f"    {prov.display_name:32} {shown}")
    return 0 if chosen else 1


def _pip_install(pkgs: list[str], extra: list[str] | None = None) -> int:
    cmd = [sys.executable, "-m", "pip", "install", *(extra or []), *pkgs]
    if not os.access(sys.prefix, os.W_OK):  # system install (.deb in /opt)
        cmd = ["pkexec", *cmd]
    print("→", " ".join(cmd))
    return subprocess.call(cmd)


def _progress():
    last = [-1]

    def prog(done, total, name):
        pct = int(done * 100 / total) if total else 0
        if pct != last[0]:
            last[0] = pct
            print(f"\r  {pct:3d}%  {done / 1e6:7.1f}/{total / 1e6:.1f} MB  {name[:40]:40}", end="", flush=True)

    return prog


def setup(a) -> int:
    from . import desktop, models
    from .config import AppConfig

    cfg = AppConfig.load()
    if a.language:
        cfg.ui_language = a.language
        set_language(a.language)
    if a.model:
        if not models.catalog_entry(a.model):
            print(_("Unknown model: {model}. See: local-transcriptor models", model=a.model))
            return 2
        cfg.stt.model_id, cfg.stt.model_path = a.model, ""
    if a.model_path:
        path = Path(a.model_path).expanduser()
        if not models.is_valid_model_dir(path):
            print(_("No valid OpenVINO Whisper model in {path}", path=path))
            return 2
        cfg.stt.model_path = str(path)

    # --- LLM: explicit choice, or report what was detected
    if a.llm:
        cfg.llm.backend = a.llm
    if a.llm_provider is not None:
        cfg.llm.provider = a.llm_provider
    if a.llm_model is not None:
        cfg.llm.model = a.llm_model
    cfg.save()
    print("\033[1m" + _("LLM for summaries") + "\033[0m")
    llm_report(cfg, show_models=False)

    # A bare "setup" (or --model / --download) prepares everything, Whisper included.
    # "setup --diarization", "--llm ollama"… only do that task: never a surprise 830 MB download.
    partial = any([a.diarization, a.ecapa_path, a.shortcuts, a.autostart, a.replace_legacy,
                   a.llm, a.llm_provider is not None, a.llm_model is not None, a.language])
    want_download = not a.no_download and (a.model or a.download or not partial)
    if not models.whisper_ready(cfg) and not a.model_path:
        # Reuse a copy that is already on disk under the same name
        for found in models.find_existing_models([str(cfg.models_path)]):
            if cfg.stt.model_id in (found.name, found.parent.parent.name.split("--")[-1]):
                cfg.stt.model_path = str(found)
                cfg.save()
                break
    if want_download and not models.whisper_ready(cfg):
        info = models.catalog_entry(cfg.stt.model_id)
        print(_("Downloading {repo} (~{size} MB) to {path}", repo=info.repo, size=info.size_mb,
                path=models.whisper_path(cfg)))
        models.download_whisper(cfg, _progress())
        print("\n  " + _("done"))
    else:
        ok = "✔" if models.whisper_ready(cfg) else _("(not downloaded)")
        print(_("Whisper model: {path} {state}", path=models.whisper_path(cfg), state=ok))
        if not models.whisper_ready(cfg):
            print("  " + _("→ local-transcriptor setup --download, or --model-path FOLDER to use a copy you have"))

    if a.diarization and FROZEN:
        print(_("Speaker identification needs torch, which this packaged build does not include. "
                "Install from source (pip) to use it."))
        a.diarization = False
    if a.diarization:
        import importlib.util

        # torch and torchaudio come together from the CPU index; otherwise speechbrain
        # pulls torchaudio from PyPI, which can drag in a CUDA build of torch (~2 GB).
        if a.ecapa_path:
            cfg.diarization.model_dir = str(Path(a.ecapa_path).expanduser())
        missing = [m for m in ("torch", "torchaudio") if importlib.util.find_spec(m) is None]
        if missing:
            if _pip_install(["torch", "torchaudio"], ["--index-url", TORCH_CPU_INDEX]) != 0:
                return 1
        if _pip_install(["speechbrain>=1.0", "scipy"]) != 0:
            return 1
        if (cfg.ecapa_path / "embedding_model.ckpt").exists():
            print(_("ECAPA model: {path} ✔", path=cfg.ecapa_path))
        else:
            print(_("Downloading the ECAPA speaker identification model…"))
            subprocess.check_call([sys.executable, "-c",
                                   "import sys; from speechbrain.inference.speaker import EncoderClassifier as E;"
                                   "E.from_hparams(source='speechbrain/spkrec-ecapa-voxceleb', savedir=sys.argv[1])",
                                   str(cfg.ecapa_path)])
        cfg.diarization.enabled = True
        cfg.save()

    if a.shortcuts or a.replace_legacy:
        if not desktop.shortcuts_available():
            print(_("GNOME not available: bind «local-transcriptor-ctl dictate|meeting» by hand"))
        else:
            if a.replace_legacy:
                print(_("Old shortcuts repointed: {n}", n=desktop.replace_legacy()))
            if a.shortcuts:
                desktop.set_shortcut("dictate", a.dictate_key)
                desktop.set_shortcut("meeting", a.meeting_key)
                print(_("Shortcuts: dictation {dictate} · meeting {meeting}", dictate=a.dictate_key,
                        meeting=a.meeting_key))
    if a.autostart:
        desktop.set_autostart(True)
        print(_("Autostart: {path}", path=desktop.AUTOSTART))
    return 0


def mic_watch() -> int:
    """Diagnostic: print every microphone state change (Ctrl+C to quit)."""
    import time

    from .audio import devices
    from .audio.capture import AudioCapture, SignalWatchdog

    def show(st):
        print(time.strftime("%H:%M:%S"), _("OFF") if st.is_off else _("ON"), "-", st.describe(), flush=True)

    mon = devices.MicMonitor(show)
    mon.start()
    wd = SignalWatchdog(1.5, mon.set_no_signal)
    cap = AudioCapture(devices.resolve_mic(), wd.feed, "diag")
    cap.start()
    print(_("Press the microphone key/switch to test. Ctrl+C to quit."), flush=True)
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        cap.stop()
        mon.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())

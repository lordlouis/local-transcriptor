# PyInstaller spec for the Windows and macOS builds (run through packaging/pyinstaller/build.py).
#
# Windows: dist/LocalTranscriptor/ with LocalTranscriptor.exe (no console) and
#          local-transcriptor.exe (console: doctor, setup, selftest…).
# macOS:   dist/Local Transcriptor.app (the executable inside also accepts the CLI commands).
import os
import sys

from PyInstaller.utils.hooks import collect_all, collect_data_files, collect_dynamic_libs, collect_submodules

ROOT = os.path.abspath(os.path.join(SPECPATH, "..", ".."))  # noqa: F821 - SPECPATH is set by PyInstaller
VERSION = os.environ.get("LT_VERSION", "0.0.0")
ICON_DIR = os.path.join(ROOT, "build", "icons")
IS_MAC = sys.platform == "darwin"

datas, binaries, hiddenimports = [], [], []
for pkg in ("openvino", "openvino_genai", "openvino_tokenizers", "soundcard", "pynput"):
    try:
        d, b, h = collect_all(pkg)
    except Exception:  # noqa: BLE001 - optional package missing on this platform
        continue
    datas += d
    binaries += b
    hiddenimports += h
# onnxruntime: only the inference runtime. collect_all() would also import its
# quantization/transformers tooling and drag in half of the build environment.
binaries += collect_dynamic_libs("onnxruntime")
datas += collect_data_files("onnxruntime", includes=["capi/*"])
hiddenimports += ["onnxruntime", "onnxruntime.capi._pybind_state"]
hiddenimports += collect_submodules("localtranscriptor")
datas += [(os.path.join(ROOT, "localtranscriptor", "data"), os.path.join("localtranscriptor", "data"))]

a = Analysis(  # noqa: F821
    [os.path.join(SPECPATH, "entry.py")],  # noqa: F821
    pathex=[ROOT],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    # Diarization (torch, ~1 GB) is only offered in source installs.
    excludes=["torch", "torchaudio", "torchvision", "speechbrain", "scipy", "tkinter", "matplotlib", "IPython",
              "pytest", "triton", "transformers", "tensorflow", "jax", "numba", "llvmlite", "pandas", "polars",
              "pyarrow", "cv2", "sklearn", "bitsandbytes", "av", "nvidia", "onnxruntime.quantization",
              "onnxruntime.transformers", "onnxruntime.tools", "onnx", "sympy", "librosa"],
    noarchive=False,
)
pyz = PYZ(a.pure)  # noqa: F821

icon = os.path.join(ICON_DIR, "app.icns" if IS_MAC else "app.ico")
icon = icon if os.path.exists(icon) else None

gui = EXE(  # noqa: F821
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="LocalTranscriptor",
    console=False,
    icon=icon,
    upx=False,
)
targets = [gui]
if not IS_MAC:
    cli = EXE(  # noqa: F821
        pyz, a.scripts, [],
        exclude_binaries=True,
        name="local-transcriptor",
        console=True,
        icon=icon,
        upx=False,
    )
    targets.append(cli)

coll = COLLECT(*targets, a.binaries, a.datas, name="LocalTranscriptor", upx=False)  # noqa: F821

if IS_MAC:
    app = BUNDLE(  # noqa: F821
        coll,
        name="Local Transcriptor.app",
        icon=icon,
        bundle_identifier="io.github.lordlouis.local-transcriptor",
        version=VERSION,
        info_plist={
            "CFBundleShortVersionString": VERSION,
            "CFBundleVersion": VERSION,
            "NSMicrophoneUsageDescription": "Local Transcriptor records your microphone to transcribe it on this Mac.",
            "NSHighResolutionCapable": True,
            "LSMinimumSystemVersion": "12.0",
        },
    )

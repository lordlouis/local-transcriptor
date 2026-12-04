"""Every string passed to tr()/_() must have a Spanish translation with the same placeholders."""
import ast
import re
import string
from pathlib import Path

from localtranscriptor import i18n
from localtranscriptor.locale.es import ES

PKG = Path(__file__).resolve().parents[1] / "localtranscriptor"
# Strings translated indirectly (stored in a constant and passed to _() later).
INDIRECT = {"ready", "dictating…", "transcribing meeting", "processing…",
            "Large v3 Turbo INT8 · best accuracy/speed (recommended with NPU)", "Medium INT8 · machines without NPU",
            "Small INT8 · light, modest CPU", "Base INT8 · smallest, lower accuracy",
            "Local Transcriptor: dictate", "Local Transcriptor: meeting"}


def _calls():
    for path in PKG.rglob("*.py"):
        if "locale" in path.parts:
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in ("_", "tr")
                    and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)):
                yield path.name, node.args[0].value


def _fields(s):
    return {f for _, f, _, _ in string.Formatter().parse(s) if f}


def test_all_strings_translated():
    used = {s for _, s in _calls()} | INDIRECT
    missing = sorted(used - ES.keys())
    assert not missing, f"missing Spanish translations: {missing}"


def test_placeholders_match():
    bad = [k for k, v in ES.items() if _fields(k) != _fields(v)]
    assert not bad, bad


def test_no_unused_translations():
    used = {s for _, s in _calls()} | INDIRECT
    assert not sorted(ES.keys() - used)


def test_language_switch():
    try:
        assert i18n.set_language("es") == "es"
        assert i18n.tr("Microphone on ({volume} %)", volume=50) == "Micrófono activo (50 %)"
        assert i18n.set_language("en") == "en"
        assert i18n.tr("Microphone on ({volume} %)", volume=50) == "Microphone on (50 %)"
    finally:
        i18n.set_language("en")


def test_system_language(monkeypatch):
    for var in ("LANGUAGE", "LC_ALL", "LC_MESSAGES"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("LANG", "es_MX.UTF-8")
    assert i18n.system_language() == "es"
    monkeypatch.setenv("LANG", "de_DE.UTF-8")
    assert i18n.system_language() == "en"


def test_translation_function_not_shadowed():
    """Naming a parameter or variable "_" hides tr() in that scope: _("...") then fails at runtime."""
    bad = []
    for f in sorted(PKG.rglob("*.py")):
        tree = ast.parse(f.read_text(encoding="utf-8"))
        if not any(isinstance(n, ast.ImportFrom) and any((a.asname or a.name) == "_" for a in n.names)
                   for n in ast.walk(tree)):
            continue
        for n in ast.walk(tree):
            args = []
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                a = n.args
                args = [*a.posonlyargs, *a.args, *a.kwonlyargs, *(x for x in (a.vararg, a.kwarg) if x)]
            if (any(x.arg == "_" for x in args)
                    or isinstance(n, ast.Name) and n.id == "_" and isinstance(n.ctx, ast.Store)
                    or isinstance(n, ast.ExceptHandler) and n.name == "_"):
                bad.append(f"{f}:{n.lineno}")
    assert not bad, "rename these, they shadow _(): " + ", ".join(bad)

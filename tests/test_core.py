from pathlib import Path

import numpy as np

from localtranscriptor.audio.capture import BLOCK_SAMPLES, SignalWatchdog
from localtranscriptor.audio.devices import MicState
from localtranscriptor.audio.segmenter import VADSegmenter
from localtranscriptor.config import AppConfig, _merge
from localtranscriptor.llm.prompts import parse_summary
from localtranscriptor.stt.engines import clean_text
from localtranscriptor.transcript import Transcript


class FakeVAD:
    def __init__(self, probs):
        self.probs = iter(probs)

    def __call__(self, block):
        return next(self.probs)


def _blk(v=1000):
    return np.full(BLOCK_SAMPLES, v, dtype=np.int16)


def test_segmenter_emits_after_silence():
    out = []
    # 20 speech blocks + 30 silence blocks (0.8 s = 25 blocks)
    seg = VADSegmenter(FakeVAD([0.9] * 20 + [0.1] * 30), out.append, silence_sec=0.8, pre_roll_sec=0.1)
    for _ in range(50):
        seg.feed(_blk())
    assert len(out) == 1
    assert len(out[0]) >= 20 * BLOCK_SAMPLES * 2


def test_segmenter_ignores_short_noise():
    out = []
    seg = VADSegmenter(FakeVAD([0.9] * 3 + [0.1] * 40), out.append, silence_sec=0.8)
    for _ in range(43):
        seg.feed(_blk())
    assert out == []


def test_segmenter_max_length_and_flush():
    out = []
    seg = VADSegmenter(FakeVAD([0.9] * 200), out.append, max_sec=5)
    for _ in range(200):
        seg.feed(_blk())
    seg.flush()
    assert len(out) == 2


def test_watchdog_detects_dead_signal_and_recovery():
    events = []
    wd = SignalWatchdog(0.5, events.append)
    for _ in range(20):
        wd.feed(np.zeros(BLOCK_SAMPLES, dtype=np.int16))
    wd.feed(_blk(5))
    assert events == [True, False]


def test_mic_state_is_off():
    assert MicState(source="x", muted=True).is_off
    assert MicState(source="x", volume_pct=0).is_off
    assert MicState(source="x", no_signal=True).is_off
    assert not MicState(source="x", volume_pct=80).is_off
    assert "muted" in MicState(source="x", muted=True).describe()


def test_parse_summary():
    out = "thinking...\n===RENAMES===\nParticipant 1 = Ana\n[Participant 2] = Luis\nFoo = Bar\n===END_RENAMES===\n## Summary\nok"
    repl, minutes = parse_summary(out)
    assert repl == {"Participant 1": "Ana", "Participant 2": "Luis"}
    assert minutes.startswith("## Summary")


def test_parse_summary_legacy_markers():
    out = "===REEMPLAZOS===\nParticipante 1 = Ana\n===FIN_REEMPLAZOS===\n## Resumen\nok"
    repl, minutes = parse_summary(out)
    assert repl == {"Participante 1": "Ana"} and minutes.startswith("## Resumen")


def test_clean_text_filters_hallucinations():
    assert clean_text("Subtítulos realizados por la comunidad de Amara.org") == ""
    assert clean_text("Gracias a todos por venir") == "Gracias a todos por venir"


def test_config_merge_keeps_defaults():
    cfg = AppConfig()
    _merge(cfg, {"llm": {"model": "x"}, "output_dir": "/tmp/a"})
    assert cfg.llm.model == "x" and cfg.llm.backend == "auto" and cfg.output_dir == "/tmp/a"


def test_transcript_roundtrip(tmp_path):
    from localtranscriptor.transcript import Segment

    for lang, you, part in (("en", "You", "Participant"), ("es", "Tú", "Participante")):
        tr = Transcript(tmp_path, "meeting", lang)
        tr.add(Segment("10:00:00", "mic", you, "hello"))
        tr.add(Segment("10:00:05", "system", f"{part} 1", "good morning"))
        tr.rename_speakers({f"{part} 1": "Ana"})
        tr.summary = "## Overview\nok"
        tr.rewrite()
        tr2 = Transcript.from_file(tr.path)
        assert [s.speaker for s in tr2.segments] == [you, "Ana"]
        assert [s.channel for s in tr2.segments] == ["mic", "system"]
        assert tr2.summary.startswith("## Overview") and tr2.lang == lang


def test_legacy_file_format(tmp_path):
    p = tmp_path / "call.txt"
    p.write_text("[10:00:00] [Tú] hola\n[10:00:03] [Participante 2] qué tal\n\n" + "=" * 60
                 + "\n## Minuta generada por Goose\n\nResumen\n", encoding="utf-8")
    tr = Transcript.from_file(p)
    assert len(tr.segments) == 2 and tr.summary == "Resumen"


def test_model_paths(tmp_path):
    from localtranscriptor import models

    cfg = AppConfig()
    cfg.models_dir = str(tmp_path)
    assert models.whisper_path(cfg) == tmp_path / "whisper-large-v3-turbo-int8-ov"
    assert not models.whisper_ready(cfg)
    d = tmp_path / "whisper-large-v3-turbo-int8-ov"
    d.mkdir()
    for f in models.REQUIRED_FILES:
        (d / f).write_text("x")
    assert models.whisper_ready(cfg)
    cfg.stt.model_path = str(tmp_path / "otro")
    assert not models.whisper_ready(cfg)


def test_prompt_braces_are_escaped(tmp_path, monkeypatch):
    from localtranscriptor.llm import prompts

    monkeypatch.setattr(prompts, "PROMPTS_DIR", tmp_path)
    prompts.save_prompt("summary", "en", "Use JSON {\"a\": 1}\n{transcript}")
    out = prompts.load_prompt("summary", "en").format(transcript="hi")
    assert out.endswith("Use JSON {\"a\": 1}\n<transcript>\nhi\n</transcript>")
    assert "TRANSCRIPCIÓN" in prompts.load_prompt("summary", "es")  # other language untouched
    prompts.save_prompt("summary", "en", prompts.DEFAULTS["summary"]["en"])  # restoring = deleting the file
    assert not (tmp_path / "summary.en.md").exists()


def test_default_config_has_no_user_paths():
    import json
    from dataclasses import asdict

    dump = json.dumps(asdict(AppConfig()))
    assert "entorno-ia" not in dump and "dahl" not in dump and str(Path.home()) not in dump


def test_localized_defaults():
    cfg = AppConfig()
    cfg.stt.language = "en"
    assert cfg.mic_label == "You" and cfg.system_label == "System"
    cfg.stt.language = "es"
    assert cfg.mic_label == "Tú" and cfg.system_label == "Sistema"
    cfg.audio.mic_label = "Luis"
    assert cfg.mic_label == "Luis"


def test_command_backend_argv():
    from localtranscriptor.config import LLMConfig
    from localtranscriptor.llm.backends import CommandBackend

    llm = LLMConfig(command="my-llm --fast -m {model}")
    b = CommandBackend(llm)
    assert b.client("custom", "x1").argv == ["my-llm", "--fast", "-m", "x1"]
    assert b.client("custom", "").argv == ["my-llm", "--fast"]


def test_auto_backend_order(monkeypatch):
    from localtranscriptor.config import LLMConfig
    from localtranscriptor.llm.backends import Status, resolve_backend

    st = {"goose": Status(False, ""), "ollama": Status(True, ""), "openai": Status(True, ""), "command": Status(True, "")}
    assert resolve_backend(LLMConfig(), st) == "ollama"
    assert resolve_backend(LLMConfig(backend="command"), st) == "command"
    assert resolve_backend(LLMConfig(), {k: Status(False, "") for k in st}) == ""


def test_custom_prompts(tmp_path, monkeypatch):
    from localtranscriptor.llm import prompts

    monkeypatch.setattr(prompts, "PROMPTS_DIR", tmp_path)
    assert [p.id for p in prompts.list_prompts()] == ["summary"]
    pid = prompts.new_prompt_id()
    prompts.save_custom([{"id": pid, "name": "Action items", "text": "List the tasks."}])
    assert [p.name for p in prompts.list_prompts()][1:] == ["Action items"]
    out = prompts.load_prompt(pid, "es").format(transcript="hola")
    assert out.startswith("List the tasks.") and "hola" in out
    assert "RENAMES" in prompts.load_prompt("p-deleted", "en")  # deleted prompt -> minutes
    repl, text = prompts.parse_summary("- task one\n- task two")
    assert repl == {} and text.startswith("- task one")


def test_speaker_id_turned_off_by_old_versions_is_back_on(tmp_path, monkeypatch):
    import json

    from localtranscriptor import config

    f = tmp_path / "config.json"
    monkeypatch.setattr(config, "CONFIG_FILE", f)
    f.write_text(json.dumps({"diarization": {"enabled": False}}))  # 0.2.x, extras were missing
    assert config.AppConfig.load().diarization.enabled
    f.write_text(json.dumps({"diarization": {"enabled": False, "user_set": True}}))  # the user's choice
    assert not config.AppConfig.load().diarization.enabled


def test_old_cluster_distance_is_migrated(tmp_path, monkeypatch):
    import json

    from localtranscriptor import config

    f = tmp_path / "config.json"
    monkeypatch.setattr(config, "CONFIG_FILE", f)
    f.write_text(json.dumps({"diarization": {"cluster_distance": 0.58}}))
    assert config.AppConfig.load().diarization.cluster_distance == config.DiarizationConfig.cluster_distance
    f.write_text(json.dumps({"diarization": {"cluster_distance": 0.5}}))  # set by hand: kept
    assert config.AppConfig.load().diarization.cluster_distance == 0.5


def test_short_phrases_do_not_split_a_speaker():
    import numpy as np

    from localtranscriptor.stt.diarization import consolidate

    rng = np.random.default_rng(0)
    base = {p: rng.normal(size=192) for p in "AB"}

    class Rec:
        def __init__(self, who, dur, noise):
            e = base[who] + rng.normal(size=192) * noise
            self.emb, self.dur, self.channel, self.speaker, self.who = e / np.linalg.norm(e), dur, "system", "", who

    # Long phrases are clean; short ones ("ok", "thanks") are noisy voice prints.
    recs = [Rec(w, 6.0, 0.3) for w in "AB" * 6] + [Rec("A", 2.0, 2.0) for _ in range(6)]
    assert consolidate(recs, 0.58, "P", min_sec=1.8) > 2  # the old setting split A
    assert consolidate(recs, prefix="P") == 2
    for who in "AB":
        assert len({r.speaker for r in recs if r.who == who}) == 1

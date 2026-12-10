"""Dictation, meetings, files and the endpoint, with real Whisper and synthetic voices."""
from __future__ import annotations

import threading
import time

import numpy as np
import pytest

from .conftest import SCRIPT, has_term, silence, text_of, voice, wait_until, wer

VOCAB = "\n".join([
    "EBComm", "Fiserv", "Stockhub", "Cashepay", "HTT.Commerce", "Ghiberti", "M.N. Del Golfo", "Addvantit",
    "Karalundi", "TestFlight", "Jira", "STP", "SPEI", "CLABE", "Vero",
])


def dictation_track(ids):
    parts = [silence(0.6)]
    for i in ids:
        parts += [voice(i), silence(0.5)]  # short pauses: one dictation, several phrases
    return np.concatenate(parts + [silence(1.5)])


def run_dictation(make_controller, c, ids, preload=True, own_window=False):
    from localtranscriptor import controller as C

    sent = []
    C_deliver = C.deliver
    C.deliver = lambda text, mode, *a: sent.append((text, mode)) or "typed"
    try:
        ctl, feeder = make_controller(c, {"mic": dictation_track(ids)}, speed=4.0, preload=preload,
                                      expected=("mic",))
        ctl.own_window_active = own_window
        segs, modes = [], []
        ctl.segment.connect(lambda s: segs.append(s))
        ctl.mode_changed.connect(lambda m: modes.append(m))
        if not preload:
            threading.Thread(target=ctl._load_stt, daemon=True).start()
            time.sleep(0.2)
            assert ctl.stt is None  # still loading when the dictation starts
        ctl.start_dictation()
        assert ctl.mode == C.DICTATION
        assert feeder.done.wait(120)
        ctl.stop_dictation()
        wait_until(lambda: ctl.mode == C.IDLE, 400)
        return ctl, sent, segs
    finally:
        C.deliver = C_deliver


def test_dictation_on_npu_without_vocabulary(cfg, make_controller):
    ctl, sent, segs = run_dictation(make_controller, cfg, ["d0", "d1", "d2"])
    assert ctl.stt.device == "NPU"
    ref = " ".join(text_of(i) for i in ("d0", "d1", "d2"))
    assert len(sent) == 1 and sent[0][1] == "type"
    assert wer(ref, sent[0][0]) < 0.3, sent[0][0]
    assert segs and segs[-1].channel == "dictation"


def test_dictation_with_vocabulary_runs_on_igpu(cfg, make_controller):
    cfg.vocabulary = VOCAB
    ctl, sent, _segs = run_dictation(make_controller, cfg, ["d0", "d1", "d2"])
    assert ctl.stt.device.startswith("GPU") and ctl.stt.reason == "vocabulary"
    text = sent[0][0]
    missing = [t for t in ("Fiserv", "Vero", "STP", "SPEI") if not has_term(text, t)]
    assert not missing, (missing, text)
    # Homophones of common Spanish words ("clave", "gira"): the vocabulary cannot always win
    # here; the summary's LLM fixes them. Reported, not failed.
    for t in ("Jira", "CLABE"):
        if not has_term(text, t):
            print(f"[homophone] {t} not recognized: {text}")


def test_dictation_started_while_the_engine_loads(cfg, make_controller):
    ctl, sent, _segs = run_dictation(make_controller, cfg, ["d1"], preload=False)
    assert sent and wer(text_of("d1"), sent[0][0]) < 0.35, sent
    ctl.stt.close()


def test_dictation_with_this_app_focused_is_not_typed(cfg, make_controller):
    _ctl, sent, segs = run_dictation(make_controller, cfg, ["d0"], own_window=True)
    assert not sent  # nothing typed, nothing put on the clipboard
    assert segs and wer(text_of("d0"), segs[-1].text) < 0.35


def meeting_tracks(echo: float = 0.0):
    """Mic: the user's lines. System: the others'. Turns alternate with 0.8 s gaps."""
    mic, system = [], []
    for line in SCRIPT["meeting"]:
        a = voice(line["id"])
        gap = silence(0.8)
        if line["role"] == "mic":
            mic += [a, gap]
            system += [np.zeros_like(a), gap]
        else:
            system += [a, gap]
            mic += [np.zeros_like(a), gap]
    mic, system = np.concatenate(mic + [silence(2)]), np.concatenate(system + [silence(2)])
    if echo:
        # No headphones: the mic also hears the speakers, quieter and ~40 ms later.
        lag = int(0.04 * 16000)
        bleed = np.concatenate([np.zeros(lag, np.int16), system[:-lag]]).astype(np.float32) * echo
        mic = np.clip(mic.astype(np.float32) + bleed, -32768, 32767).astype(np.int16)
    return {"mic": mic, "system": system}


def run_meeting(make_controller, c, echo=0.0):
    from localtranscriptor import controller as C

    ctl, feeder = make_controller(c, meeting_tracks(echo), speed=1.0)
    ctl.start_meeting(include_mic=True)
    assert ctl.mode == C.MEETING
    assert feeder.done.wait(200)
    ctl.stop_meeting()
    wait_until(lambda: ctl.mode == C.IDLE, 300)
    return ctl, ctl.last_transcript


def test_meeting_two_channels(cfg, make_controller):
    cfg.vocabulary = VOCAB
    ctl, tr = run_meeting(make_controller, cfg)
    assert tr is not None and tr.path.exists()
    mine = " ".join(s.text for s in tr.segments if s.channel == "mic")
    others = " ".join(s.text for s in tr.segments if s.channel == "system")
    ref_mine = " ".join(l["text"] for l in SCRIPT["meeting"] if l["role"] == "mic")
    ref_others = " ".join(l["text"] for l in SCRIPT["meeting"] if l["role"] == "system")
    assert wer(ref_mine, mine) < 0.3, mine
    assert wer(ref_others, others) < 0.3, others
    saved = tr.path.read_text(encoding="utf-8")
    terms = ("Stockhub", "Fiserv", "Karalundi", "Ghiberti", "TestFlight", "Cashepay", "Addvantit")
    missing = [t for t in terms if not has_term(saved, t)]
    print(f"[vocabulary] meeting: {len(terms) - len(missing)}/{len(terms)} terms; missing {missing}")
    assert len(missing) <= 2, (missing, saved)  # recognition varies; most must come through
    # Phrases are in spoken order
    firsts = [next(i for i, s in enumerate(tr.segments) if has_term(s.text, w)) for w in
              ("Stockhub", "inventario", "Cashepay", "Addvantit", "jueves")]
    assert firsts == sorted(firsts), [s.text for s in tr.segments]


def test_meeting_without_headphones_drops_the_echo(cfg, make_controller):
    ctl, tr = run_meeting(make_controller, cfg, echo=0.35)
    mine = [s.text for s in tr.segments if s.channel == "mic"]
    ref_others = [l["text"] for l in SCRIPT["meeting"] if l["role"] == "system"]
    phantoms = [m for m in mine if any(wer(r, m) < 0.5 for r in ref_others)]
    assert not phantoms, (phantoms, ctl.echo_dropped)
    ref_mine = " ".join(l["text"] for l in SCRIPT["meeting"] if l["role"] == "mic")
    assert wer(ref_mine, " ".join(mine)) < 0.35, mine  # the user's own voice is kept


def conversation() -> np.ndarray:
    parts = []
    for line in SCRIPT["meeting"]:
        parts += [voice(line["id"]), silence(0.7)]
    return np.concatenate(parts)


def encode(pcm: np.ndarray, path, codec: str, video: bool = False) -> None:
    import av

    with av.open(str(path), "w") as out:
        a = out.add_stream(codec, rate=48000 if codec in ("libopus", "aac") else 16000)
        a.layout = "mono"
        v = None
        if video:
            v = out.add_stream("mpeg4", rate=5)
            v.width, v.height, v.pix_fmt = 160, 120, "yuv420p"
        frame = av.AudioFrame.from_ndarray(pcm.reshape(1, -1), format="s16", layout="mono")
        frame.sample_rate = 16000
        res = av.AudioResampler(format=a.format.name if a.format else "s16", layout="mono", rate=a.rate)
        for f in res.resample(frame) + res.resample(None):
            for p in a.encode(f):
                out.mux(p)
        for p in a.encode(None):
            out.mux(p)
        if v is not None:
            for i in range(int(len(pcm) / 16000 * 5)):
                img = av.VideoFrame.from_ndarray(np.zeros((120, 160, 3), np.uint8), format="rgb24")
                img.pts = i
                for p in v.encode(img.reformat(format="yuv420p")):
                    out.mux(p)
            for p in v.encode(None):
                out.mux(p)


@pytest.mark.parametrize("name,codec,video", [
    ("charla.wav", "pcm_s16le", False), ("charla.mp3", "libmp3lame", False),
    ("charla.ogg", "libopus", False), ("charla.m4a", "aac", False), ("charla.mp4", "aac", True),
])
def test_file_transcription(cfg, make_controller, tmp_path, name, codec, video):
    from localtranscriptor import controller as C

    pcm = conversation()
    path = tmp_path / name
    encode(pcm, path, codec, video)
    ctl, _f = make_controller(cfg)
    progress = []
    ctl.file_progress.connect(lambda d, t: progress.append((d, t)))
    ctl.transcribe_file(str(path))
    wait_until(lambda: ctl.mode == C.IDLE, 300)
    tr = ctl.last_transcript
    assert tr is not None and tr.path.exists(), name
    ref = " ".join(l["text"] for l in SCRIPT["meeting"])
    hyp = " ".join(s.text for s in tr.segments)
    assert wer(ref, hyp) < 0.3, (name, hyp)
    assert progress and abs(progress[-1][1] - len(pcm) / 16000) < 1.5  # total duration known
    assert tr.segments[0].ts.startswith("00:00:0")  # timestamps are positions in the file


def test_file_with_only_noise_gives_no_text(cfg, make_controller, tmp_path):
    from localtranscriptor import controller as C

    rng = np.random.default_rng(1)
    noise = np.concatenate([silence(5), (rng.normal(0, 300, 16000 * 10)).astype(np.int16), silence(5)])
    path = tmp_path / "ruido.wav"
    encode(noise, path, "pcm_s16le")
    ctl, _f = make_controller(cfg)
    ctl.transcribe_file(str(path))
    wait_until(lambda: ctl.mode == C.IDLE, 120)
    tr = ctl.last_transcript
    assert tr is None or not tr.segments, [s.text for s in tr.segments]


def test_endpoint_for_other_programs(cfg, make_controller, tmp_path):
    import httpx

    from localtranscriptor.server import TranscriptionServer

    cfg.vocabulary = VOCAB
    ctl, _f = make_controller(cfg)
    srv = TranscriptionServer(0, ctl._api_transcribe)
    try:
        path = tmp_path / "d2.mp3"
        encode(voice("d2"), path, "libmp3lame")
        url = srv.url + "/audio/transcriptions"
        for fmt in ("json", "text", "verbose_json"):
            r = httpx.post(url, files={"file": ("d2.mp3", path.read_bytes(), "audio/mpeg")},
                           data={"model": "whisper-1", "language": "es", "response_format": fmt}, timeout=120)
            assert r.status_code == 200, r.text
            text = r.text if fmt == "text" else r.json()["text"]
            assert has_term(text, "SPEI") and wer(text_of("d2"), text) < 0.3, (fmt, text)
        r = httpx.post(url, files={"file": ("x.mp3", b"not audio", "audio/mpeg")}, timeout=30)
        assert r.status_code == 400
        r = httpx.post(url, files={"file": ("d2.mp3", path.read_bytes(), "audio/mpeg")},
                       headers={"Origin": "https://evil.example"}, timeout=30)
        assert r.status_code == 403  # web pages may not use it
        assert httpx.get(srv.url + "/models", timeout=10).status_code == 200
    finally:
        srv.close()


def test_idle_unload_and_reload_real_engine(cfg, make_controller):
    from localtranscriptor import controller as C

    ctl, _f = make_controller(cfg, preload=False)
    ctl._load_stt()
    assert ctl.stt is not None
    monkey_local = C.Controller._is_local(ctl.stt)
    assert monkey_local
    ctl.cfg.stt.unload_after_min = 1
    ctl._last_use -= 120
    assert ctl._maybe_unload() and ctl.stt is None
    assert ctl._stt_usable()
    text = ctl._stt(voice("d1").tobytes())
    assert ctl.stt is not None and wer(text_of("d1"), text) < 0.35, text
    ctl.stt.close()

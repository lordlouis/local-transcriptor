import numpy as np

from localtranscriptor.audio.echo import BLOCK, BLOCK_SEC, SystemActivity, echo_score, is_echo, is_phantom

SR = 16000


def speechlike(seconds: float, seed: int) -> np.ndarray:
    """Noise shaped by a random syllable envelope (4-6 Hz bursts with pauses)."""
    rng = np.random.default_rng(seed)
    n = int(seconds * SR)
    env = np.zeros(n)
    t = 0
    while t < n:
        dur = int(rng.uniform(0.08, 0.3) * SR)
        env[t:t + dur] = rng.uniform(0.3, 1.0) * np.hanning(min(dur, n - t))
        t += dur + int(rng.uniform(0.02, 0.4) * SR)
    return env * rng.normal(0, 1, n)


def feed_system(sig: np.ndarray, t0: float) -> SystemActivity:
    act = SystemActivity()
    for i in range(len(sig) // BLOCK):
        act.feed(sig[i * BLOCK:(i + 1) * BLOCK] * 8000, prob=0.9, t=t0 + (i + 1) * BLOCK_SEC)
    return act


def pcm(x: np.ndarray) -> bytes:
    return np.clip(x, -32768, 32767).astype(np.int16).tobytes()


def test_echo_of_system_audio_is_detected():
    sys_sig = speechlike(6, 1)
    act = feed_system(sys_sig, 100.0)
    delay = int(0.12 * SR)  # speakers -> room -> mic
    rng = np.random.default_rng(9)
    echo = np.concatenate([np.zeros(delay), sys_sig[:-delay]]) * 8000 * 0.05 + rng.normal(0, 40, len(sys_sig))
    t_end = 100.0 + len(sys_sig) // BLOCK * BLOCK_SEC
    corr, active = echo_score(pcm(echo), t_end, act)
    assert active > 0.9 and corr > 0.8
    assert is_echo(pcm(echo), t_end, act)


def test_own_voice_over_the_meeting_is_kept():
    act = feed_system(speechlike(6, 1), 100.0)
    mine = speechlike(6, 2) * 8000 * 0.5
    t_end = 100.0 + len(mine) // BLOCK * BLOCK_SEC
    assert not is_echo(pcm(mine), t_end, act)


def test_no_system_speech_means_no_echo():
    act = SystemActivity()
    assert echo_score(pcm(speechlike(3, 3) * 4000), 50.0, act) == (0.0, 0.0)


def test_phantom_phrases():
    assert is_phantom("Gracias.") and is_phantom("¡Bienvenidos!") and is_phantom("Thank you.")
    assert not is_phantom("Ok.") and not is_phantom("Gracias, Neto, eso es todo")

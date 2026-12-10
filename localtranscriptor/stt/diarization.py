"""Speaker identification (system channel) with ECAPA embeddings on CPU.

Live, it assigns incremental labels; at the end it re-clusters every embedding with
hierarchical clustering to merge one person that was split into several labels.
"""
from __future__ import annotations

import threading

import numpy as np

from ..config import SAMPLE_RATE


class SpeakerIdentifier:
    def __init__(self, model_dir: str, threshold: float = 0.40, min_create_sec: float = 1.8, threads: int = 4,
                 prefix: str = "Participant"):
        import torch
        from speechbrain.inference.speaker import EncoderClassifier

        torch.set_num_threads(max(1, threads))
        self.torch = torch
        self.threshold = threshold
        self.min_create_sec = min_create_sec
        self.prefix = prefix
        self.encoder = EncoderClassifier.from_hparams(
            source="speechbrain/spkrec-ecapa-voxceleb", savedir=model_dir, run_opts={"device": "cpu"}
        )
        self.speakers: list[list] = []  # [centroid, n]
        self._lock = threading.Lock()

    def embedding(self, pcm: bytes) -> tuple[np.ndarray | None, float]:
        samples = np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0
        dur = len(samples) / SAMPLE_RATE
        if dur < 0.4:
            return None, dur
        with self._lock, self.torch.no_grad():
            emb = self.encoder.encode_batch(self.torch.from_numpy(samples).unsqueeze(0)).squeeze().numpy()
        n = np.linalg.norm(emb)
        return (emb / n if n else None), dur

    def identify(self, emb: np.ndarray | None, dur: float, fallback: str = "System") -> str:
        if emb is None:
            return fallback
        best_i, best = -1, -1.0
        for i, (c, _) in enumerate(self.speakers):
            s = float(np.dot(emb, c))
            if s > best:
                best_i, best = i, s
        if best >= self.threshold:
            c, k = self.speakers[best_i]
            nc = (c * k + emb) / (k + 1)
            self.speakers[best_i] = [nc / np.linalg.norm(nc), k + 1]
            return f"{self.prefix} {best_i + 1}"
        if dur < self.min_create_sec:
            return f"{self.prefix} {best_i + 1}" if best_i >= 0 and best >= 0.25 else fallback
        self.speakers.append([emb, 1])
        return f"{self.prefix} {len(self.speakers)}"


def consolidate(records: list, distance: float = 0.62, prefix: str = "Participant", min_sec: float = 3.0) -> int:
    """Relabel ``records`` (objects with .emb, .dur, .speaker, .channel). Returns the speaker count.

    Groups are formed from phrases of ``min_sec`` or more (short ones, "thanks", "ok", give noisy
    voice prints and split a person in two); then every phrase goes to the nearest group.
    """
    from scipy.cluster.hierarchy import fcluster, linkage

    voiced = [r for r in records if r.channel == "system" and r.emb is not None]
    reliable = [r for r in voiced if r.dur >= min_sec]
    if len(reliable) < 2:
        reliable = [r for r in voiced if r.dur >= 1.8]  # a short meeting: use what there is
    if len(reliable) < 2:
        return 0
    X = np.vstack([r.emb for r in reliable])
    labels = fcluster(linkage(X, method="average", metric="cosine"), t=distance, criterion="distance")
    order: dict[int, int] = {}
    groups: dict[int, list] = {}
    for idx, cid in enumerate(labels):
        order.setdefault(cid, len(order) + 1)
        groups.setdefault(cid, []).append(reliable[idx].emb)
    centroids = {}
    for cid, embs in groups.items():
        c = np.mean(embs, axis=0)
        centroids[order[cid]] = c / np.linalg.norm(c)
    for r in records:
        if r.channel == "system" and r.emb is not None:
            p = max(centroids, key=lambda k: float(np.dot(r.emb, centroids[k])))
            r.speaker = f"{prefix} {p}"
    return len(centroids)

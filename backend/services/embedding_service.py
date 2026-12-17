import time
from pathlib import Path

import numpy as np

from services.metrics import MemoryProbe, memory_block

EMBEDDINGS_FILE = Path(__file__).resolve().parents[1] / "data" / "embeddings.npy"


class EmbeddingsNotAvailable(Exception):
    pass


class EmbeddingRecommender:
    def __init__(self, repo):
        self.repo = repo
        self._emb = None

    def _load(self):
        if self._emb is None:
            if not EMBEDDINGS_FILE.exists():
                raise EmbeddingsNotAvailable(
                    "Embeddings non générés : lancez 'python scripts/generate_embeddings.py' depuis le dossier backend."
                )
            try:
                emb = np.load(EMBEDDINGS_FILE)
            except Exception as e:  # fichier tronqué ou corrompu
                raise EmbeddingsNotAvailable(
                    f"Fichier d'embeddings illisible ({e}) : relancez scripts/generate_embeddings.py."
                )
            if emb.ndim != 2 or emb.shape[0] != self.repo.count():
                raise EmbeddingsNotAvailable(
                    "Le fichier d'embeddings ne correspond pas au CSV : relancez scripts/generate_embeddings.py."
                )
            # normalisation (au cas où le fichier ne l'est pas) : produit scalaire = similarité cosinus
            norms = np.linalg.norm(emb, axis=1, keepdims=True)
            self._emb = (emb / np.maximum(norms, 1e-12)).astype("float32")
        return self._emb

    def status(self) -> dict:
        """Dit si les embeddings sont utilisables, sans lever d'exception."""
        try:
            emb = self._load()
            return {"available": True, "games": int(emb.shape[0]), "dimensions": int(emb.shape[1]), "message": ""}
        except EmbeddingsNotAvailable as e:
            return {"available": False, "games": 0, "dimensions": 0, "message": str(e)}

    def recommend(self, game_id: int, k: int = 10, memory: bool = False) -> dict:
        emb = self._load()
        with MemoryProbe(memory) as probe:
            res = self._recommend(emb, game_id, k)
        res["metrics"]["memory"] = memory_block(probe, round(emb.nbytes / 1024 / 1024, 2))
        res["metrics"]["complexity"] = {
            "time": "O(n·d + k log k)",
            "index_memory": "O(n·d)",
            "offline_cost": "O(n·encodage) (une fois)",
        }
        return res

    def _recommend(self, emb, game_id: int, k: int) -> dict:
        start = time.perf_counter()
        scores = emb @ emb[game_id]
        scores[game_id] = -np.inf
        k = min(k, len(scores) - 1)
        top = np.argpartition(-scores, k - 1)[:k]
        top = top[np.argsort(-scores[top])]
        elapsed = (time.perf_counter() - start) * 1000
        return {
            "method": "embeddings",
            "source": self.repo.get(game_id)["title"],
            "results": [{**self.repo.get(int(i)), "score": round(float(scores[i]), 3)} for i in top],
            "metrics": {"time_ms": round(elapsed, 2), "compared": len(scores) - 1},
        }

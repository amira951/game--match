import time

import numpy as np

from services.metrics import MemoryProbe, memory_block

# REMARQUE 1 : approche plate volontaire (pas de hiérarchie dans dataset SteamSpy)
def jaccard(a: set, b: set) -> float:
    if not a and not b: return 0.0
    return len(a & b) / len(a | b)

class JaccardRecommender:
    def __init__(self, repo):
        self.repo = repo
        self._index_mb = None
        self._build_index()

    def _build_index(self):
        """Index inversé : pour chaque tag, la liste des jeux qui possèdent ce tag.
        Calculé une seule fois au démarrage."""
        games_by_tag = {}
        for game_id, tags in enumerate(self.repo.tag_sets):
            for tag in tags:
                games_by_tag.setdefault(tag, []).append(game_id)
        self.games_by_tag = {tag: np.array(ids) for tag, ids in games_by_tag.items()}
        # nombre de tags de chaque jeu (sert à calculer l'union)
        self.nb_tags = np.array([len(tags) for tags in self.repo.tag_sets])

    def index_mb(self):
        if self._index_mb is None:
            size = self.nb_tags.nbytes + sum(a.nbytes for a in self.games_by_tag.values())
            self._index_mb = round(size / 1024 / 1024, 2)
        return self._index_mb

    def recommend(self, game_id: int, k: int = 10, memory: bool = False) -> dict:
        with MemoryProbe(memory) as probe:
            res = self._recommend(game_id, k)
        res["metrics"]["memory"] = memory_block(probe, self.index_mb())
        res["metrics"]["complexity"] = {
            "time": "O(P + n log n)",
            "index_memory": "O(n·t)",
            "offline_cost": "O(n·t) (index inversé, au démarrage)",
        }
        return res

    def _recommend(self, game_id: int, k: int) -> dict:
        start = time.perf_counter()
        n = len(self.nb_tags)
        target = self.repo.tag_sets[game_id]

        # intersection : pour chaque tag du jeu cible, on ajoute 1 aux jeux qui l'ont
        common = np.zeros(n)
        for tag in target:
            common[self.games_by_tag[tag]] += 1

        # |A ∪ B| = |A| + |B| - |A ∩ B|
        union = self.nb_tags + len(target) - common
        scores = common / np.maximum(union, 1)

        scores[game_id] = -1  # le jeu lui-même ne doit pas être recommandé
        # tri partiel : on ne trie que les jeux dont le score atteint celui du k-ième
        # (à score égal on garde l'ordre du CSV, comme la version naïve)
        k = min(k, n - 1)  # jamais le jeu lui-même
        seuil = np.partition(scores, -k)[-k]
        candidats = np.flatnonzero(scores >= seuil)
        top = candidats[np.argsort(-scores[candidats], kind="stable")[:k]]
        elapsed = (time.perf_counter() - start) * 1000
        return {
            "method": "jaccard",
            "source": self.repo.get(game_id)["title"],
            "results": [{**self.repo.get(int(i)), "score": round(float(scores[i]), 3)} for i in top],
            "metrics": {"time_ms": round(elapsed, 2), "compared": n - 1}
        }

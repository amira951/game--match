"""Compare Jaccard naïf (version initiale) et Jaccard optimisé (index inversé).

Les deux versions sont testées sur exactement les mêmes jeux.
On mesure : temps (min, max, moyenne, P95), pic mémoire, coût de construction
de l'index, accélération, et on vérifie que les résultats sont identiques.

Utilisation (depuis le dossier backend) :
    python scripts/benchmark_jaccard.py
    python scripts/benchmark_jaccard.py --runs 500
    python scripts/benchmark_jaccard.py --sizes 20000 50000
"""
import argparse
import random
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from models.repository import GameRepository
from services.jaccard_service import JaccardRecommender, jaccard
from services.metrics import MemoryProbe


def recommend_naive(repo, game_id, k):
    """Version initiale : on compare le jeu choisi à tous les autres, un par un."""
    cible = repo.tag_sets[game_id]
    scores = []
    for i, tags in enumerate(repo.tag_sets):
        if i == game_id:
            continue
        scores.append((i, jaccard(cible, tags)))
    scores.sort(key=lambda x: x[1], reverse=True)
    return {"results": [{**repo.get(i), "score": round(s, 3)} for i, s in scores[:k]]}


class RepoAgrandi:
    """Simule plus de jeux en répétant les jeux existants (pour l'étude de la taille)."""

    def __init__(self, repo, n):
        self.repo = repo
        self.n = n
        self.tag_sets = [repo.tag_sets[i % repo.count()] for i in range(n)]

    def count(self):
        return self.n

    def get(self, i):
        return self.repo.get(i % self.repo.count())


def mesurer_temps(fonction, jeux):
    """Temps de réponse de chaque appel, en millisecondes."""
    temps = []
    for g in jeux:
        debut = time.perf_counter()
        fonction(g)
        temps.append((time.perf_counter() - debut) * 1000)
    return temps


def pic_memoire_ko(fonction, jeux):
    """Plus grand pic de mémoire (en ko) observé pendant un appel."""
    pics = []
    for g in jeux:
        with MemoryProbe(True) as probe:
            fonction(g)
        pics.append(probe.peak_kb)
    return max(pics)


def comparer(repo, jeux, k):
    """Compare les deux versions sur un dépôt donné. Retourne un dictionnaire de résultats."""
    # coût de construction de l'index (une seule fois au démarrage)
    debut = time.perf_counter()
    jaccard_opt = JaccardRecommender(repo)
    construction_ms = (time.perf_counter() - debut) * 1000

    versions = {
        "naif": lambda g: recommend_naive(repo, g, k),
        "optimise": lambda g: jaccard_opt._recommend(g, k),
    }

    res = {"construction_index_ms": construction_ms, "index_mo": jaccard_opt.index_mb()}
    for fonction in versions.values():
        for g in jeux[:10]:  # échauffement, non compté
            fonction(g)

    # pour chaque jeu on mesure les deux versions, en alternant celle qui passe en premier :
    # l'ordre d'exécution ne favorise ainsi aucune des deux
    temps = {"naif": [], "optimise": []}
    for numero, g in enumerate(jeux):
        ordre = ["naif", "optimise"] if numero % 2 == 0 else ["optimise", "naif"]
        for nom in ordre:
            debut = time.perf_counter()
            versions[nom](g)
            temps[nom].append((time.perf_counter() - debut) * 1000)

    for nom, t in temps.items():
        res[nom] = {
            "min": min(t),
            "max": max(t),
            "moyenne": float(np.mean(t)),
            "p95": float(np.percentile(t, 95)),
            "memoire_ko": pic_memoire_ko(versions[nom], jeux[:20]),
        }

    # précision : les deux versions donnent-elles les mêmes résultats ?
    differences = 0
    for g in jeux:
        a = [(r["id"], r["score"]) for r in versions["naif"](g)["results"]]
        b = [(r["id"], r["score"]) for r in versions["optimise"](g)["results"]]
        if a != b:
            differences += 1
    res["differences"] = differences
    res["acceleration"] = res["naif"]["moyenne"] / res["optimise"]["moyenne"]
    return res


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=200, help="nombre de recommandations mesurées")
    parser.add_argument("--k", type=int, default=10, help="nombre de recommandations demandées")
    parser.add_argument("--sizes", type=int, nargs="*", default=[],
                        help="tailles de données supplémentaires (ex : 20000 50000), simulées par répétition des jeux réels")
    args = parser.parse_args()

    repo = GameRepository()

    # mêmes jeux tirés au hasard pour les deux versions (graine fixe : mesure reproductible)
    random.seed(42)
    jeux = random.sample(range(repo.count()), min(args.runs, repo.count()))

    r = comparer(repo, jeux, args.k)

    print(f"{len(jeux)} recommandations testées sur {repo.count()} jeux (k={args.k})\n")
    print(f"{'':<10}{'min (ms)':>10}{'max (ms)':>10}{'moy (ms)':>10}{'P95 (ms)':>10}{'mémoire (ko)':>14}")
    for nom in ["naif", "optimise"]:
        m = r[nom]
        print(f"{nom:<10}{m['min']:>10.3f}{m['max']:>10.3f}{m['moyenne']:>10.3f}"
              f"{m['p95']:>10.3f}{m['memoire_ko']:>14.1f}")
    print(f"\nAccélération (moyenne naïf / moyenne optimisé) : x{r['acceleration']:.1f}")
    print(f"Construction de l'index (une fois au démarrage) : {r['construction_index_ms']:.1f} ms")
    print(f"Taille de l'index : {r['index_mo']} Mo")
    print(f"Résultats différents entre les deux versions : {r['differences']} sur {len(jeux)}")

    # évolution du temps moyen quand le nombre de jeux augmente
    if args.sizes:
        print("\nTemps moyen (ms) selon le nombre de jeux")
        print("(tailles supérieures à", repo.count(), ": simulées en répétant les jeux réels)")
        print(f"{'jeux':<10}{'naif':>10}{'optimise':>10}{'accélération':>14}")
        for n in [repo.count()] + args.sizes:
            grand = RepoAgrandi(repo, n)
            petit = jeux[:30]
            rn = comparer(grand, petit, args.k)
            print(f"{n:<10}{rn['naif']['moyenne']:>10.2f}{rn['optimise']['moyenne']:>10.2f}"
                  f"{'x' + format(rn['acceleration'], '.1f'):>14}")


if __name__ == "__main__":
    main()

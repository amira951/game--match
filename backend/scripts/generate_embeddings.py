"""Calcule les embeddings des descriptions et les écrit dans backend/data/embeddings.npy.

À lancer UNE FOIS, depuis le dossier backend :
    pip install -r requirements-embeddings.txt
    python scripts/generate_embeddings.py

Le premier lancement télécharge le modèle all-MiniLM-L6-v2 (environ 90 Mo), il faut donc
une connexion Internet. Compter quelques minutes pour 5000 jeux sur un processeur.
"""
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

DATA = Path(__file__).resolve().parents[1] / "data"
CSV = DATA / "games_clean.csv"
OUT = DATA / "embeddings.npy"
MODEL = "all-MiniLM-L6-v2"

try:
    from sentence_transformers import SentenceTransformer
except ImportError:
    sys.exit(
        "Le paquet 'sentence-transformers' n'est pas installé dans ce Python.\n"
        "Lance : pip install -r requirements-embeddings.txt\n"
        f"(Python utilisé : {sys.executable})"
    )

df = pd.read_csv(CSV).fillna("")
if not (df["id"].to_numpy() == np.arange(len(df))).all():
    sys.exit("Les id du CSV doivent valoir 0, 1, 2, ... dans l'ordre des lignes.")

t0 = time.perf_counter()
try:
    model = SentenceTransformer(MODEL)
except Exception as e:
    sys.exit(f"Impossible de charger le modèle {MODEL} : {e}\nVérifie ta connexion Internet puis relance.")
print(f"Modèle chargé en {time.perf_counter() - t0:.1f} s")

t0 = time.perf_counter()
emb = model.encode(
    df["description"].astype(str).tolist(),
    batch_size=64,
    show_progress_bar=True,
    normalize_embeddings=True,   # vecteurs de norme 1 : produit scalaire = similarité cosinus
    convert_to_numpy=True,
).astype("float32")
print(f"{len(df)} descriptions encodées en {time.perf_counter() - t0:.1f} s")

if emb.shape != (len(df), 384) or not np.isfinite(emb).all():
    sys.exit(f"Résultat inattendu (forme {emb.shape}) : fichier non écrit.")

np.save(OUT, emb)
print(f"Fichier écrit : {OUT} (forme {emb.shape}, {OUT.stat().st_size / 1024 / 1024:.1f} Mo)")
print("Redémarre l'API (uvicorn) si elle tournait déjà.")

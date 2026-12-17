# Game Match
Lien du dépôt Git : [https://github.com/amira951/game--match](https://github.com/amira951/game--match)

Application web découplée de recommandation comparée de jeux vidéo.

Projet réalisé dans le cadre de la SAÉ 5.Real.01 du BUT 3 Informatique, IUT de Villetaneuse (Université Sorbonne Paris Nord).

## Présentation

L'utilisateur choisit un jeu vidéo et l'application lui propose des jeux proches, calculés par deux méthodes de recommandation différentes. Les deux listes sont affichées côte à côte avec leurs performances (temps, mémoire, énergie estimée) afin de pouvoir les comparer.

L'application est découplée : le backend (API REST) et le frontend (interface) sont deux projets séparés qui communiquent par HTTP.

## Fonctionnalités prévues

- Recherche et sélection d'un jeu
- Recommandation par similarité de Jaccard (sur les tags)
- Recommandation par embeddings sémantiques (sur les descriptions)
- Affichage des scores de similarité
- Dashboard de comparaison des deux méthodes
- Mesures de performance : temps min / max / moyen / P95, mémoire, impact énergétique estimé, complexité algorithmique

## Méthodes de recommandation

**Jaccard** : on compare les ensembles de tags de deux jeux.
`J(A,B) = |A ∩ B| / |A ∪ B|`
Exemple : {action, combat, hackandslash} et {action, mondeouvert, rpg} ont 1 tag en commun sur 5 distincts, donc J = 0,2.

**Embeddings** : chaque description est transformée en vecteur de 384 dimensions avec le modèle `all-MiniLM-L6-v2` (Sentence Transformers), puis les vecteurs sont comparés par similarité cosinus.

## Dataset

- Steam Games Dataset, Martin Bustos (Fronkon Games), Kaggle
- Licence MIT, 125 855 jeux dont environ 83 000 avec tags et description, données issues de l'API Steam et de SteamSpy
- Choisi parce qu'il contient à la fois une colonne de tags (nécessaire pour Jaccard) et une colonne de description (nécessaire pour les embeddings), avec une licence claire et une mise à jour hebdomadaire
- Le fichier `games.csv` (401 Mo) n'est pas versionné : il faut le télécharger sur Kaggle et le placer dans `backend/data/raw/`
- L'échantillon nettoyé `backend/data/games_clean.csv` (5000 jeux) est versionné : l'application fonctionne sans télécharger le fichier brut
- Cet échantillon est généré par le script `backend/scripts/prepare_data.py`, qui répare l'en-tête décalé du CSV, retire les jeux sans tags ou sans description, nettoie les tags et les descriptions, puis garde les 5000 jeux ayant le plus d'avis positifs

## Stack technique

| Composant | Technologies |
|---|---|
| Frontend | Vue.js 3, Vite |
| Backend | Python, FastAPI |
| Persistance | CSV nettoyé (`games_clean.csv`) lu par Pandas |
| Données | Pandas, NumPy |
| Embeddings | Sentence Transformers |
| Visualisation | Chart.js |
| Tests | Pytest, Vitest |
| Déploiement | Docker (optionnel) |

## Structure du projet

```
game-match/
├── backend/
│   ├── main.py        point d'entrée de l'API
│   ├── controllers/   routes de l'API
│   ├── services/      algorithmes de recommandation
│   ├── models/        accès aux données
│   ├── scripts/       préparation des données
│   ├── tests/         tests pytest (à venir)
│   └── data/          games_clean.csv (échantillon), raw/ (non versionné)
├── frontend/
├── docs/
├── README.md
├── LICENSE
└── .gitignore
```

## Installation

### Backend

```powershell
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
.venv\Scripts\python.exe -m uvicorn main:app --reload
```

L'API est disponible sur `http://127.0.0.1:8000` et sa documentation interactive sur `http://127.0.0.1:8000/docs`.

Routes disponibles :

| Route | Rôle |
|---|---|
| `GET /api/games?search=&limit=20&offset=0` | recherche de jeux par titre, avec pagination |
| `GET /api/recommend/jaccard/{game_id}?k=10` | recommandations par similarité de Jaccard |
| `GET /api/recommend/embeddings/{game_id}?k=10` | recommandations par embeddings (similarité cosinus) |
| `GET /api/status` | indique si les deux méthodes sont utilisables |

Ajouter `&memory=true` aux deux routes de recommandation renvoie aussi les mesures de mémoire (pic `tracemalloc`, taille de l'index, RSS du processus) et la complexité.

**Embeddings : à générer une fois.** La route embeddings a besoin du fichier `backend/data/embeddings.npy` (5000 vecteurs de 384 dimensions, environ 7,5 Mo). Tant qu'il n'existe pas, la route répond `503` et l'interface affiche « non disponible » dans la colonne Embeddings. Pour le créer (connexion Internet nécessaire la première fois, le modèle fait environ 90 Mo) :

```powershell
pip install -r requirements-embeddings.txt
.venv\Scripts\python.exe scripts\generate_embeddings.py
```

Puis redémarrer l'API. Le fichier est versionné dans Git (voir `.gitignore`) : une fois généré et commité, les autres membres de l'équipe n'ont rien à régénérer.

Régénérer l'échantillon (facultatif, nécessite `games.csv` dans `backend/data/raw/`) :

```powershell
.venv\Scripts\python.exe scripts\prepare_data.py
```

### Frontend

Interface Vue 3 + Vite, connectée à l'API du backend. Le backend doit être lancé en premier (voir ci-dessus).
 
Prérequis : Node.js 18 ou plus récent.
 
```powershell
cd frontend
npm install
npm run dev
```
 
L'interface est disponible sur `http://localhost:5173`.
 
Par défaut, le frontend appelle l'API sur `http://127.0.0.1:8000`. Pour changer cette adresse, copier `.env.example` en `.env` et modifier `VITE_API_URL`.
 
Autres commandes :
 
| Commande | Rôle |
|---|---|
| `npm run build` | génère la version de production dans `dist/` |
| `npm run preview` | prévisualise la version de production |
 
Déroulement : l'utilisateur recherche un jeu par titre, le sélectionne, puis obtient deux listes de recommandations côte à côte, une par méthode (Jaccard et embeddings), avec le score de similarité de chaque jeu. Les jeux proposés par les deux méthodes sont repérés par l'étiquette « En commun ». Un tableau « Performances et complexité » compare ensuite le temps de la requête, le nombre de jeux comparés, le pic mémoire, la mémoire de l'index, la mémoire du processus et la complexité. Le bouton « Choisir un autre jeu » permet de relancer une comparaison.

## Tests

Les tests pytest sont en cours d'intégration (branche à fusionner dans main).


## Organisation Git

- Une branche par fonctionnalité, nommée `prenom/nom-de-la-fonctionnalite` (exemple : `amira/tests-jaccard`)
- Intégration dans `main` par Pull Request après relecture
- Numérotation des versions en semantic versioning (`v0.1.0`, `v0.2.0`, ..., `v1.0.0`)

## Équipe : Les Castors bâtisseurs

- Amira Ben Chaabane
- Kenzo Fillonneau
- Tristan Collen
- Mohamed Flifel
- Elaa Maiz

## Licence

Le code source est sous licence MIT (voir le fichier `LICENSE`). Le dataset est distribué sous sa propre licence MIT par son auteur sur Kaggle.

## Réponses aux remarques du jury

1. Jaccard : approche plate volontaire (tags SteamSpy sans hiérarchie). Amélioration future possible avec taxonomie externe.
2. Granularité : tags nettoyés (minuscule, suppression des très rares, moins de 3 occurrences dans le dataset filtré, avant la sélection de l'échantillon de 5000 jeux). Pas d'enrichissement ChatGPT.
3. Embeddings : description complète utilisée. Isoler gameplay/graphismes possible en pré-traitement, non prioritaire.
4. Dataset : Steam Games Dataset (Martin Bustos, Kaggle, MIT). Un seul dataset pour éviter doublons et risques de format.
5. Volume : échantillon 5000 jeux (triés par avis positifs). Dataset complet disponible.
6. Stack : FastAPI (pas Flask) + Vue.js 3 + Vite. Confirmé.
7. SQLite : remplacé par lecture directe du CSV nettoyé (données statiques Steam). SQLite prévu ultérieurement pour préférences utilisateur (v0.2). 
8. Tests : pytest conservés, tests de validation de Jaccard en cours d'intégration. Docker non prioritaire.
9. Stratégie : v0.1 = API REST complète (recommandation Jaccard) et interface Vue de base. Dashboard de comparaison complet (Jaccard et embeddings) en v0.2.
 
## État du projet

14/11 :dataset nettoyé (games_clean.csv, 5000 jeux), API Jaccard et recherche de jeux fonctionnelles, interface Vue (équipe frontend) ,embeddings.

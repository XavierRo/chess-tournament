# ♟ CIRAD Chess Open 2026

Application web pour le 2ème tournoi d'échecs open du Cirad.
Système suisse avec authentification Lichess.

## Fonctionnalités

- **Authentification Lichess** : les joueurs se connectent via OAuth2
- **Appariement automatique** : système suisse (algorithme Dutch FIDE simplifié)
- **Saisie des résultats** : par les joueurs (avec validation admin) ou par l'admin
- **Import Lichess** : détection automatique des parties jouées en ligne
- **Import CSV** : ajout de joueurs en masse
- **Bilingue** : français / anglais
- **Mode clair / sombre**
- **Calendrier iCal** : fichiers FR et EN disponibles

## Prérequis

- Docker et Docker Compose
- Un compte Lichess pour créer une app OAuth2

## Installation rapide

### 1. Cloner et configurer

```bash
cp .env.example .env
nano .env
```

Modifier les valeurs dans `.env` :

- `ADMIN_TOKEN` : votre token admin secret
- `SECRET_KEY` : une clé aléatoire pour signer les JWT
- `LICHESS_CLIENT_ID` / `LICHESS_CLIENT_SECRET` : voir étape 2

### 2. Créer l'app Lichess OAuth2

1. Aller sur https://lichess.org/account/oauth/app
2. Créer une nouvelle application :
   - **App name** : CIRAD Chess Open
   - **Homepage URL** : `http://votre-serveur:3000`
   - **Callback URL** : `http://votre-serveur:3000/auth/callback`
3. Copier le Client ID et le Client Secret dans `.env`

### 3. Lancer

```bash
docker-compose up -d
```

L'application sera accessible sur :
- **Frontend** : http://votre-serveur:3000
- **API** : http://votre-serveur:8000
- **Swagger** : http://votre-serveur:8000/docs

### 4. Initialisation du tournoi

Avec curl (remplacer le token) :

```bash
# Initialiser les 7 rondes du calendrier
curl -X POST http://localhost:8000/api/admin/rounds/init-all \
  -H "Authorization: Bearer changeme-super-secret-token"

# Importer les joueurs via CSV
curl -X POST http://localhost:8000/api/admin/players/import-csv \
  -H "Authorization: Bearer changeme-super-secret-token" \
  -H "Content-Type: application/json" \
  -d '"name,lichess_username,email\nJean Dupont,JeanD34,jean@cirad.fr"'
```

Ou directement via l'interface admin dans l'onglet Admin de la webapp.

## Architecture

```
cirad-chess/
├── docker-compose.yml          # Orchestration
├── .env                        # Configuration (secrets)
├── backend/
│   ├── Dockerfile
│   ├── requirements.txt
│   └── app/
│       ├── main.py             # FastAPI app
│       ├── config.py           # Settings
│       ├── database.py         # SQLite + SQLAlchemy
│       ├── models.py           # Player, Round, Pairing
│       ├── schemas.py          # Pydantic schemas
│       ├── auth.py             # JWT + admin token
│       ├── swiss.py            # Algorithme d'appariement
│       ├── lichess.py          # Client API Lichess
│       └── routers/
│           ├── auth.py         # OAuth Lichess
│           ├── players.py      # CRUD joueurs
│           ├── rounds.py       # Rondes + résultats
│           └── admin.py        # Administration
├── frontend/
│   ├── Dockerfile
│   ├── package.json
│   └── src/
│       ├── App.js              # Application React
│       ├── api.js              # Client API
│       ├── i18n.js             # Traductions FR/EN
│       └── themes.js           # Thèmes clair/sombre
└── data/                       # Volume SQLite (persistant)
```

## API Endpoints

### Public
- `GET /api/health` — Health check
- `GET /api/players` — Liste des joueurs
- `GET /api/rounds` — Liste des rondes + appariements
- `GET /api/rounds/stats/tournament` — Statistiques

### Authentifié (JWT)
- `GET /api/auth/me` — Profil joueur
- `GET /api/rounds/my/tournament` — Mon tournoi
- `POST /api/rounds/{n}/pairings/{id}/result` — Soumettre résultat

### Admin (Bearer token)
- `POST /api/admin/players` — Ajouter joueur
- `POST /api/admin/players/import-csv` — Import CSV
- `PATCH /api/admin/players/{id}/toggle-active` — Actif/absent
- `POST /api/admin/rounds/init-all` — Initialiser les rondes
- `POST /api/admin/rounds/{n}/generate-pairings` — Générer appariements
- `POST /api/admin/rounds/{n}/close` — Clôturer ronde
- `GET /api/admin/pending-results` — Résultats en attente
- `POST /api/admin/pairings/{id}/validate` — Valider résultat
- `POST /api/admin/pairings/{id}/reject` — Rejeter résultat
- `POST /api/admin/pairings/admin-result` — Saisie admin
- `POST /api/admin/rounds/{n}/import-lichess` — Import Lichess

## Stack technique

- **Backend** : Python 3.12, FastAPI, SQLAlchemy, SQLite
- **Frontend** : React 18
- **Auth** : Lichess OAuth2 + JWT
- **Déploiement** : Docker Compose

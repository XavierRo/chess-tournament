# ♟ CIRAD Chess Open 2026 — Journal de bord du projet

> Guide retraçant la conception et le développement collaboratif de l'application web pour le 2ème tournoi d'échecs open du Cirad — réalisé en binôme humain + Claude (Anthropic).

---

## Contexte

Un passionné d'échecs au Cirad organise le 2ème tournoi interne de l'entreprise. L'année précédente, le tournoi était géré avec **PAPI**, un logiciel historique de la FIDE tournant sous DOS/Windows avec une vieille version de .NET Framework. Changement de poste oblige, relancer ce logiciel devient compliqué. L'idée germe alors : pourquoi ne pas créer une webapp moderne, connectée à Lichess, pour gérer le tournoi de A à Z ?

Ce document retrace les étapes de cette aventure, du premier fichier Word au déploiement Kubernetes.

---

## Étape 1 — Le calendrier des rondes

**Besoin** : transformer un document Word contenant le calendrier des 7 rondes en fichier iCal importable dans n'importe quel agenda.

**Ce qui a été fait** :
- Extraction du contenu du fichier `.docx` (via pandoc)
- Détection d'une erreur de dates dans le document original (Ronde 4 : "6 avril" au lieu de "6 mai")
- Génération d'un fichier `.ics` avec 21 événements (3 par ronde : appariements, deadline résultats, publication)

**Itérations** :
- Correction des dates des rondes 4, 6 et 7 d'après les informations corrigées par l'organisateur
- Ajustement des créneaux horaires : vendredis 9h-10h, mercredis journée entière avec warning ⚠️, jeudis 12h-14h
- Ajout de "Début" et "Fin" dans les titres des événements
- Création d'une **version anglaise** séparée (le format iCal ne supporte pas le multilingue nativement)

**Livrables** : `tournoi_echecs_cirad_FR.ics` et `tournoi_echecs_cirad_EN.ics`

---

## Étape 2 — Réflexion sur l'architecture

**Le dilemme** : faire tourner PAPI dans un Docker (conteneur Windows + vieux .NET) ou créer une webapp from scratch ?

**Analyse collaborative** :
- PAPI dans Docker = maintenir en vie un logiciel en fin de vie, interface non partageable
- Webapp = plus de travail initial mais gains sur tous les fronts

**Décisions prises via questionnaire interactif** :
- Fonctionnalités principales : appariement système suisse, saisie des résultats, classement
- Niveau d'ambition : complet (profils, stats, validation admin) mais sans notifications
- Hébergement : VM d'entreprise, puis évolution vers Kubernetes
- Authentification : **Lichess OAuth2** — tous les participants ont un compte
- Parties jouées en mix présentiel / Lichess en ligne
- Environ 20 à 40 joueurs
- Admin via token secret dans les variables d'environnement

---

## Étape 3 — Maquettage interactif (3 versions)

Avant d'écrire une ligne de code backend, trois versions successives d'un **mockup React interactif** ont été créées pour valider le design et les fonctionnalités.

### Mockup v1
- 5 onglets : Tableau de bord, Appariements, Classement, Grille américaine, Admin
- Design dark theme avec typographie monospace
- Données fictives pour se projeter

### Mockup v2
- Suppression du Classement et de la Grille américaine (reportés)
- Ajout de l'onglet **Mon tournoi** (vue personnelle du joueur connecté)
- Ajout de l'onglet **Joueurs** (liste complète avec recherche)
- Boutons de soumission de résultat (gagné / nulle / perdu)
- Historique des parties avec équilibre des couleurs

### Mockup v3 (version finale)
- **Tableau de bord** : ajout du calendrier des rondes avec liens iCal FR/EN
- **Mon tournoi** : case à cocher OTB (présentiel) + champ URL Lichess
- **Joueurs** : ajout de la colonne email
- **Admin** : import CSV avec sélection de fichier, saisie admin des résultats, zone de validation enrichie
- **Général** : bilingue FR/EN complet, mode sombre/clair

---

## Étape 4 — Développement

### Stack technique choisie
- **Backend** : Python 3.12 + FastAPI + SQLAlchemy + SQLite
- **Frontend** : React 18 (single-page app)
- **Auth** : Lichess OAuth2 → JWT signé
- **Déploiement** : Docker Compose (puis Kubernetes)

### Structure du projet
```
cirad-chess/
├── docker-compose.yml
├── .env.example
├── config.js                  ← Config runtime frontend (URL API)
├── build-push.sh              ← Script build + push images
├── deploy.sh                  ← Script déploiement K8s
├── backend/
│   ├── Dockerfile
│   ├── requirements.txt
│   └── app/
│       ├── main.py            ← FastAPI app + CORS
│       ├── config.py          ← Settings (env vars)
│       ├── database.py        ← SQLite + SQLAlchemy
│       ├── models.py          ← Player, Round, Pairing, TournamentSettings
│       ├── schemas.py         ← Pydantic (validation/sérialisation)
│       ├── auth.py            ← JWT + admin token middleware
│       ├── swiss.py           ← Algorithme d'appariement Dutch FIDE
│       ├── lichess.py         ← Client API Lichess (OAuth, profils, parties)
│       └── routers/
│           ├── auth.py        ← OAuth2 Lichess callback
│           ├── players.py     ← CRUD joueurs
│           ├── rounds.py      ← Rondes, résultats, standings, mon tournoi
│           └── admin.py       ← Gestion joueurs/rondes, validation, import
├── frontend/
│   ├── Dockerfile
│   ├── package.json
│   └── src/
│       ├── App.js             ← Application React complète
│       ├── api.js             ← Client API
│       ├── i18n.js            ← Traductions FR/EN
│       └── themes.js          ← Thèmes sombre/clair
├── k8s/                       ← Manifests Kubernetes
│   ├── 00-namespace.yaml
│   ├── 01-secret.yaml
│   ├── 02-configmap.yaml
│   ├── 03-pvc.yaml
│   ├── 04-backend.yaml
│   ├── 05-frontend.yaml
│   └── 06-ingress.yaml
└── data/                      ← Volume SQLite persistant
```

### Modules développés

**Algorithme d'appariement système suisse** (`swiss.py`) :
- Appariement par groupes de score (les joueurs avec le même nombre de points s'affrontent)
- Pas de revanche (deux joueurs ne se rencontrent qu'une fois)
- Alternance des couleurs (max 2 fois la même couleur de suite)
- Gestion du bye si nombre impair de joueurs

**Client Lichess** (`lichess.py`) :
- OAuth2 : échange du code → token → profil
- Récupération des ratings (Rapid, Classical, Blitz...)
- Import automatique des parties entre deux joueurs
- Détection du résultat à partir des données de la partie

**Système de classement** (`rounds.py`) :
- Score, victoires, nulles, défaites
- Buchholz (somme des scores des adversaires rencontrés)
- Performance tournoi (rating moyen des adversaires ± bonus victoires/défaites)
- Visibilité contrôlée par l'admin (toggle on/off)

---

## Étape 5 — Corrections et itérations en production

### Problème : API_URL en localhost
Le frontend React injectait `localhost:8000` car les variables `REACT_APP_*` sont résolues au build, pas au runtime.

**Solution** : création d'un système de **config runtime** — un fichier `config.js` chargé par le navigateur via `<script src="/config.js">`, monté en volume Docker. Modifier l'URL = éditer un fichier et rafraîchir, sans rebuild.

### Problème : import CSV impossible
Le bouton "Charger fichier" existait dans le mockup mais pas dans le code. L'envoi du CSV en JSON brut causait aussi des erreurs de sérialisation.

**Solution** : ajout d'un vrai `<input type="file" accept=".csv">` avec FileReader, conservation du textarea en alternative (copier/coller), envoi en `multipart/form-data`.

### Problème : token admin non vérifié
N'importe quel texte activait l'onglet Admin côté frontend. La vérification ne se faisait qu'au moment des appels API.

**Solution** : le frontend fait un appel test (`GET /api/admin/pending-results`) avec le token saisi. Si l'API répond 403, le mode admin ne s'active pas et un message d'erreur s'affiche.

---

## Étape 6 — Déploiement Kubernetes

Le serveur local (`calcite.cirad.fr`) a servi de premier environnement de test via Docker Compose. Le déploiement final se fait sur le cluster Kubernetes du prestataire (Scaleway).

### Architecture K8s
```
Internet → Ingress (chess-tournament.cirad.fr)
              ├── /api/*  → Service chess-backend (port 8000)
              └── /*      → Service chess-frontend (port 3000)
                               └── config.js monté depuis ConfigMap
           Backend → PVC (SQLite 1Gi)
```

### Manifests créés
- **Namespace** dédié `chess-tournament`
- **Secret** : tokens admin, clé JWT, credentials Lichess OAuth
- **ConfigMap** : URLs (frontend, Lichess redirect) + `config.js` runtime
- **PVC** : stockage persistant 1Gi pour SQLite
- **Deployments** : backend et frontend avec probes de santé et limites de ressources
- **Ingress** : routage par path (`/api` → backend, `/` → frontend)

### Registry
Images poussées sur : `rg.fr-par.scw.cloud/chess-tournament/`

---

## Étape 7 — Gestion des forfaits

Ajout de trois nouveaux types de résultats pour gérer les matchs non joués :

| Résultat | Signification | Points Blancs | Points Noirs |
|----------|---------------|:---:|:---:|
| 1-0 F | Forfait des Noirs | 1 | 0 |
| 0-1 F | Forfait des Blancs | 0 | 1 |
| 0-0 F | Double forfait | 0 | 0 |

Les forfaits sont réservés à l'admin (les joueurs ne peuvent déclarer que des résultats normaux). Ils apparaissent en rouge dans l'interface pour être bien identifiables. Tous les calculs (score, Buchholz, performance, mon tournoi) ont été mis à jour.

---

## Récapitulatif des fonctionnalités

| Fonctionnalité | Statut |
|---|---|
| Calendrier iCal FR/EN | ✅ |
| Authentification Lichess OAuth2 | ✅ |
| Appariement automatique système suisse | ✅ |
| Saisie des résultats par les joueurs | ✅ |
| Validation des résultats par l'admin | ✅ |
| Saisie directe admin (override) | ✅ |
| Import joueurs CSV | ✅ |
| Import résultats depuis Lichess | ✅ |
| Classement avec Buchholz + performance | ✅ |
| Visibilité classement contrôlée par admin | ✅ |
| Gestion des forfaits (1-0 F, 0-1 F, 0-0 F) | ✅ |
| Bilingue FR/EN | ✅ |
| Mode sombre / clair | ✅ |
| OTB (présentiel) + URL partie Lichess | ✅ |
| Déploiement Docker Compose | ✅ |
| Déploiement Kubernetes | ✅ |
| Config runtime (pas de rebuild) | ✅ |
| Grille américaine (crosstable) | 📋 À venir |
| Notifications | ❌ Non prévu |

---

## Méthode de travail

Ce projet illustre une approche de **développement collaboratif humain-IA** :

1. **L'humain apporte** : le besoin métier, les contraintes d'infrastructure, les retours utilisateur, les décisions fonctionnelles, les tests en conditions réelles
2. **Claude apporte** : la structuration du projet, le code, les bonnes pratiques (algorithmes, sécurité, architecture), la détection d'erreurs (dates du calendrier), et l'adaptation rapide aux changements

Le processus a suivi un cycle itératif :
- **Cadrage** → questionnaires interactifs pour préciser les besoins
- **Maquettage** → 3 versions de mockup React avant d'écrire le backend
- **Développement** → livraison d'un projet complet prêt à déployer
- **Test & correction** → bugs remontés en production, corrigés dans la foulée
- **Évolution** → nouvelles fonctionnalités ajoutées incrémentalement (classement, forfaits, K8s)

Chaque livraison est une archive `.tar.gz` contenant le projet complet, directement déployable.

---

*Projet démarré en mars 2026 — En cours de déploiement sur chess-tournament.cirad.fr*

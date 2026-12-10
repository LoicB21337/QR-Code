# Lecteur QR / EAN13 conteneurisé

Application de lecture de QR codes et de codes-barres EAN13 fondée sur Docker
Compose. Le seul port publié sur l’hôte est `8080`.

## Prérequis

- Docker Engine ou Docker Desktop avec Docker Compose v2
- Linux recommandé pour la transmission `/dev/video*`
- Navigateur récent avec webcam ou fichier photo
- Port `8080` disponible

Sur Docker Desktop, la caméra hôte n’est pas lue directement depuis le conteneur.
La webcam est demandée au navigateur via `getUserMedia()`. L’application utilise
`http://localhost:8080`, compatible avec la caméra sur les navigateurs locaux.
Si l’autorisation est refusée ou si aucun périphérique n’est disponible, l’IHM
permet de charger une photo depuis le disque ou l’appareil.

## Configuration

```sh
cp .env.example .env
```

Remplacez au minimum les mots de passe du fichier `.env`. Ne commitez jamais le
fichier `.env`.

## Démarrage

Depuis la racine :

```sh
docker compose up --build -d
```

IHM : <http://localhost:8080>

Swagger Data Access : accessible uniquement sur le réseau Docker à
`http://data-access:8083/swagger`.

Pour arrêter :

```sh
docker compose down
```

Pour conserver les données PostgreSQL :

```sh
docker compose stop
```

Pour supprimer aussi le volume persistant :

```sh
docker compose down -v
```

## Services

| Service | Technologie | Rôle | Réseau |
|---|---|---|---|
| `proxy` | nginx | Unique point d’entrée HTTP | `front` |
| `ambassadeur` | Python | Validation publique, orchestration | `front`, `back` |
| `data-process` | Python/OpenCV/pyzbar | Caméra, décodage, MJPEG | `front` |
| `data-access` | C# .NET 8 | CRUD, recherche, Swagger | `back`, `base` |
| `cache` | Redis 7 | TTL 5 min et éviction LRU | `back` |
| `postgres` | PostgreSQL 16 | Persistance | `base` interne |

Seul Data Access parle à PostgreSQL. L’IHM ne communique qu’avec nginx.

## API publique

| Méthode | Chemin | Paramètres | Réponse |
|---|---|---|---|
| `GET` | `/api/state` | — | État de la caméra et du scan |
| `POST` | `/api/start` | — | `200`, `409`, `503` |
| `POST` | `/api/stop` | — | `200` |
| `GET` | `/video.mjpg` | — | Flux MJPEG |
| `POST` | `/api/codes` | JSON `{type,value}` | `201` ou `200` |
| `POST` | `/api/decode` | JSON `{image: "data:image/jpeg;base64,..."} ` | Code détecté |
| `GET` | `/api/codes` | `valeur`, `type`, `du`, `au`, `page`, `taillePage` | Liste paginée |
| `GET` | `/api/codes/{id}` | UUID | Code unique |

Les données sont triées du plus récent au plus ancien. Les pages contiennent 20
éléments par défaut. La taille maximale est 100.

## Erreurs principales

| Code | HTTP | Message |
|---|---:|---|
| `CAMERA_UNAVAILABLE` | 503 | Caméra indisponible |
| `SCAN_ALREADY_RUNNING` | 409 | Un scan est déjà en cours |
| `INVALID_EAN13` | 400 | Le code-barres EAN13 est invalide |
| `INVALID_REQUEST` | 400 | Requête invalide |
| `SEARCH_VALUE_TOO_LONG` | 400 | Le critère dépasse 2000 caractères |
| `SERVER_UNAVAILABLE` | 503 | Le serveur est injoignable |
| `UNKNOWN_COMMAND` | 404 | Commande inconnue |

## Caméra

La caméra est capturée par le navigateur et ses images sont envoyées à
`data-process`. Docker Desktop n’a donc pas besoin d’accéder à `/dev/video*`.

Le décodage applique l’ordre QR puis code-barres, sans prétraitement. Pour une
photo ou une frame navigateur, CLAHE puis seuillage d’Otsu sont appliqués en
repli. Seuls les EAN13 valides sont acceptés.

## Tests

Script complet :

```sh
./run-tests.sh
```

Tests API seuls, avec l’application démarrée :

```sh
./test-api.sh
```

Le projet comprend des tests Python pytest pour la validation des QR/EAN13 et
des tests C# xUnit pour la clé EAN13.

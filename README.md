# Lecteur de codes

L'interface web, l'API et les lecteurs QR/code-barres sont exécutés dans le
même conteneur. Sous Linux, Compose transmet directement la caméra du système
au conteneur.

## Démarrer

Depuis la racine du projet :

```bash
docker compose up --build -d
```

Ouvrez <http://localhost:8080>. Pour consulter les journaux :

```bash
docker compose logs -f
```

Pour arrêter :

```bash
docker compose down
```

Par défaut, Compose transmet `/dev/video0` et le serveur utilise l'index caméra
`0`. Pour sélectionner une autre caméra :

```bash
CAMERA_DEVICE=/dev/video1 CAMERA_INDEX=1 docker compose up --build -d
```

L'accès direct au périphérique dépend du moteur Docker. Un moteur Docker natif
sous Linux peut accéder au périphérique hôte. Docker Desktop exécute son moteur
dans une VM et ne transmet pas automatiquement les webcams de l'hôte aux
conteneurs.

# Installation et déploiement

Procédure d'installation d'Ancrage : serveur de production Debian 13 (Trixie) et
poste de développement. Pour une présentation de l'application, voir le
[README](README.md).

- [Prérequis](#prérequis)
- [Backend](#backend)
- [Base de données](#base-de-données)
- [Frontend](#frontend)
- [Services externes](#services-externes) — Keycloak, Zammad
- [Mettre à jour une installation](#mettre-à-jour-une-installation)
- [Passage à la version 1.0](#passage-à-la-version-10) — opération unique
- [SBOM et Dependency-Track](#sbom-et-dependency-track)

## Prérequis

| Composant | Version |
|---|---|
| Python | 3.13 |
| PostgreSQL | avec l'extension PostGIS |
| Node.js | 22.22 minimum (Angular 22 refuse de compiler en deçà) — uniquement pour construire le frontend |

### Serveur Debian 13

```bash
sudo apt update
sudo apt install -y \
  python3.13 python3.13-venv python3.13-dev \
  build-essential libpq-dev \
  postgresql postgresql-contrib postgis \
  libgeos-dev libproj-dev gdal-bin \
  git
```

### Poste de développement Ubuntu 24.04 ou Debian 12

Ces distributions ne fournissent pas `python3.13` dans leurs dépôts officiels.
L'installer depuis le PPA [deadsnakes](https://launchpad.net/~deadsnakes/+archive/ubuntu/ppa) :

```bash
sudo apt install -y software-properties-common
sudo add-apt-repository ppa:deadsnakes/ppa
sudo apt update
sudo apt install -y python3.13 python3.13-venv python3.13-dev \
  build-essential libpq-dev libgeos-dev libproj-dev
```

Un venv créé pour une version de Python qui a disparu du système (mise à jour de
la distribution) est cassé sans le dire : il faut le recréer.

### Node.js 22

Le fichier `frontend/.nvmrc` fixe la version. Avec [nvm](https://github.com/nvm-sh/nvm),
depuis `frontend/` :

```bash
nvm install && nvm use
```

Sans nvm, sur un serveur, le paquet NodeSource convient aussi :

```bash
curl -fsSL https://deb.nodesource.com/setup_22.x | sudo -E bash - && sudo apt-get install -y nodejs
```

Vérifier ensuite que `node -v` affiche `v22.22` ou plus.

## Backend

### Code et dépendances

```bash
git clone https://github.com/RNF-SI/ancrage.git
cd ancrage/backend
python3.13 -m venv venv
source venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

Toutes les versions de `requirements.txt` sont épinglées : c'est aussi à partir de
ce fichier qu'est construit le SBOM du backend.

### Configuration : `backend/config.py`

Ce fichier n'est pas versionné. Il définit une classe `Config` lue par Flask :

| Clé | Rôle |
|---|---|
| `SQLALCHEMY_DATABASE_URI` | connexion PostgreSQL |
| `SECRET_KEY` | clé secrète Flask |
| `DOMAIN_FRONT` | URL publique du frontend — seule origine autorisée en CORS |
| `MAIL_*` | serveur de courriel (Flask-Mail) |
| `RECAPTCHA_SECRET_KEY` | clé secrète reCAPTCHA v3 du formulaire de contact |
| `KEYCLOAK_BASE_URL` | `https://keycloak.reserves-naturelles.org`, sans slash final |
| `KEYCLOAK_REALM` | `si-rnf` |
| `KEYCLOAK_APP_CLIENT_ID` | `ancrage-spa`, client public du frontend |
| `KEYCLOAK_ADMIN_CLIENT_ID` / `KEYCLOAK_ADMIN_CLIENT_SECRET` | compte de service `ancrage-admin`, en lecture seule |
| `ZAMMAD_URL` | `https://zammad.reserves-naturelles.org`, sans slash final |
| `ZAMMAD_TOKEN` | jeton d'un agent Zammad ayant le droit de créer des tickets dans le groupe |
| `ZAMMAD_GROUP` | `Support SI RNF::Support Ancrage` — chemin complet du groupe |

Sans les trois premières clés `KEYCLOAK_*`, toutes les routes protégées répondent
503 ; sans les clés `ZAMMAD_*`, le formulaire de contact répond 500. C'est
volontaire : une configuration incomplète ferme l'application, elle ne l'ouvre pas.

### Répertoire des logs

```bash
sudo mkdir -p /var/log/ancrage
sudo chown "$USER":"$USER" /var/log/ancrage
sudo chmod 755 /var/log/ancrage
```

### Lancement

En développement, depuis `backend/` :

```bash
python run.py
```

En production, gunicorn derrière un reverse proxy (Apache ou nginx). `gunicorn`
fait partie de `requirements.txt`.

## Base de données

Le schéma est géré **uniquement** par les migrations Flask-Migrate versionnées dans
`backend/migrations/versions/`. Aucun script SQL ni Python ne modifie le schéma à la
main.

### Première installation

Créer une base vide appartenant à l'utilisateur de `SQLALCHEMY_DATABASE_URI`, puis
depuis `backend/` :

```bash
flask db upgrade
```

Cette commande construit tout le schéma, extension PostGIS comprise.

### Données de référence

Communes, départements et régions s'importent depuis les scripts SQL fournis à
part. Si les communes n'ont pas de latitude et de longitude :

```sql
UPDATE t_communes SET
  latitude = ST_Y(ST_Centroid(geom)),
  longitude = ST_X(ST_Centroid(geom));
```

Puis les nomenclatures et le questionnaire, depuis `backend/` :

```bash
python feed_database.py
python questions.py
```

`feed_data.py` charge les mêmes nomenclatures, plus des sites, diagnostics et
acteurs aléatoires : il ne sert qu'à peupler une base de test.

### Modifier le schéma

1. Modifier `backend/models/models.py`.
2. Générer la migration : `flask db migrate -m "description"`.
3. **Relire** le fichier produit dans `migrations/versions/` : l'autogénération
   manque ou déforme certains cas.
4. L'appliquer : `flask db upgrade`. `flask db check` ne doit plus rien signaler.
5. Versionner la migration avec la modification du modèle.

Une modification de données qui accompagne un changement de schéma va dans la même
migration (`op.execute`).

## Frontend

### Configuration

`frontend/src/environments/environment.ts` et `environment.prod.ts` ne sont pas
versionnés. `angular.json` utilise le second pour le build de production. Clés
utilisées :

```ts
export const environment = {
  production: true,
  flask_server: 'https://<api>/',   // URL de l'API Flask, avec le slash final
  apiUrl: 'https://<api>/',         // utilisée par la recherche de la barre de navigation
};
```

L'URL, le realm et le client Keycloak sont versionnés dans
`frontend/src/conf/app.config.ts`, avec les titres, le menu et les options de la
coquille.

### Build

Depuis `frontend/` :

```bash
npm ci
npm run build
```

Le résultat est dans `dist/auth-ancrage/browser/`, à déposer là où le serveur web
sert le frontend.

Le serveur web doit renvoyer vers `index.html` toute route qui ne correspond pas à
un fichier : c'est une application monopage. C'est en particulier indispensable
pour `/auth/callback`, la page de retour de Keycloak.

### Développement

```bash
npm start
```

Le serveur de développement écoute sur `http://localhost:4200`, URL déclarée dans
le client Keycloak `ancrage-spa`.

## Services externes

### Keycloak (realm `si-rnf`)

- **Client `ancrage-spa`** — public, Standard flow, PKCE S256.
  - URI de retour : `https://<domaine>/auth/callback` et
    `http://localhost:4200/auth/callback` ;
  - URI de déconnexion : `https://<domaine>/*` ;
  - origine web : `https://<domaine>`.
- **Rôle client `access`** sur `ancrage-spa`, attribué par role mapping au groupe
  `/applications/ancrage`. Le Client Access Guard du browser flow refuse la
  connexion à qui ne l'a pas. Ancrage ne refait pas ce contrôle.
- **Client `ancrage-admin`** — confidentiel, avec compte de service seulement, et
  le rôle `view-users` de `realm-management`. Le backend s'en sert pour lire, à la
  première connexion d'un utilisateur, son organisme et son identifiant UsersHub
  hérité.

Aucun mapper n'est nécessaire sur `ancrage-spa`.

### Zammad

Le jeton de `ZAMMAD_TOKEN` doit appartenir à un agent ayant le droit « create »
sur le groupe `Support SI RNF::Support Ancrage` ; à défaut, Zammad répond 403 à la
création du ticket, et le backend renvoie un 502 générique dont le détail est dans
ses logs.

Sur l'infrastructure RNF, Zammad n'est pas toujours joignable depuis les autres
serveurs par son nom public (conteneurs derrière pfSense, sans réflexion NAT). Pour
SOCLE, il a fallu un *Host Override* sur le résolveur DNS de pfSense.

## Mettre à jour une installation

```bash
cd ancrage && git pull
```

Puis, depuis `backend/` avec le venv actif :

```bash
pip install -r requirements.txt
flask db upgrade
```

Reconstruire et redéployer le frontend (section [Build](#build)), puis redémarrer
le service du backend. Le [CHANGELOG](CHANGELOG.md) signale ce qu'une version
demande en plus.

## Passage à la version 1.0

**À faire une seule fois**, sur une base installée avant la 1.0 : celle-ci remplace
UsersHub par Keycloak, et les tables étrangères du schéma `utilisateurs` (vers
geonature_global) par des tables locales.

1. **Préparer Keycloak** et compléter `config.py` (sections
   [Keycloak](#keycloak-realm-si-rnf) et [Configuration](#configuration--backendconfigpy)).
2. **Sauvegarder la base.** La migration supprime les tables étrangères, et un
   retour arrière ne les recrée pas.

   ```bash
   pg_dump -Fc -d ancrage -f ancrage_avant_1.0.dump
   ```

3. **Mettre à jour le code et les dépendances** (`git pull`,
   `pip install -r requirements.txt`).
4. **Positionner puis migrer la base**, depuis `backend/` :

   ```bash
   flask db stamp --purge 0001
   flask db upgrade
   ```

   `stamp` déclare la base à l'état initial sans rien exécuter, et `--purge` efface
   une ancienne révision locale orpheline. `upgrade` applique alors la révision
   `0002`. Celle-ci recopie les utilisateurs cités par les données, et leurs
   organismes, puis supprime les tables étrangères et pose les clés étrangères. Si
   un identifiant cité est introuvable dans UsersHub, elle s'arrête sans rien
   modifier.

5. **Reconstruire le frontend** avec Node 22, puis **redémarrer** le backend.
6. **Vérifier** : connexion par Keycloak, « Mes diagnostics » qui retrouve les
   diagnostics existants, envoi d'un message de contact.
7. **Nettoyer**, une fois tout vérifié : le serveur étranger ne sert plus, et son
   user mapping contient des identifiants.

   ```bash
   psql -d ancrage -c "DROP SERVER usershub_server CASCADE"
   ```

Les sessions ouvertes avant la mise à jour ne sont plus valides : chacun se
reconnecte.

En cas de problème, revenir au code précédent et restaurer la sauvegarde :

```bash
pg_restore --clean --if-exists -d ancrage ancrage_avant_1.0.dump
```

## SBOM et Dependency-Track

Le projet a deux chaînes de dépendances distinctes (Python et npm) : on génère donc
deux SBOM CycloneDX, rattachés dans Dependency-Track à un projet parent `ancrage`.

`scripts/generate-sbom.sh` est la version commune à tous les dépôts RNF, maintenue
dans le skill `sbom-dependency-track`. Le corriger ici seulement ferait diverger les
copies : reporter toute modification dans le skill.

```bash
./scripts/generate-sbom.sh
```

Les fichiers sont écrits dans `sbom/` (non versionné) :

- `ancrage-backend.cdx.json` — construit à partir de `backend/requirements.txt`, dont toutes
  les versions sont épinglées ;
- `ancrage-frontend.cdx.json` — construit à partir de `frontend/package-lock.json`,
  dépendances de production uniquement (`--avec-dev` pour inclure la chaîne de build).

Envoi vers l'instance Dependency-Track :

```bash
./scripts/generate-sbom.sh --envoi
```

Les identifiants sont partagés par tous les dépôts RNF et vivent hors du projet :

```
~/.config/dependency-track/
├── api.key   clé d'API, mode 600
└── url       URL de l'API server — facultatif, le serveur RNF est la valeur par défaut
```

Les variables d'environnement `DT_API_KEY` et `DT_URL` restent prioritaires : c'est
par elles que la CI fournit ses secrets.

`DT_URL` doit pointer vers l'**API server**, jamais vers l'interface web : ce sont
deux services distincts, et le frontend répond HTTP 405 à tout envoi. Le script le
vérifie avant d'envoyer quoi que ce soit.

La clé d'API doit porter les permissions `BOM_UPLOAD`, `PROJECT_CREATION_UPLOAD`
et `VIEW_PORTFOLIO`.

Deux notions de version cohabitent, volontairement :

| Variable | Défaut | Rôle |
|---|---|---|
| `DT_VERSION` | `prod` | version des projets Dependency-Track — **fixe**, c'est l'environnement |
| `APP_VERSION` | dernier tag Git | version applicative inscrite dans les SBOM |

Garder `DT_VERSION` fixe évite de créer deux projets Dependency-Track à chaque
release, qu'il faudrait re-tagger et re-rattacher à la main. Le numéro de release
reste tracé par le composant racine des SBOM.

`DT_PROJET` (défaut `ancrage`) préfixe les noms des projets, pour réutiliser le
script sur un autre dépôt.

### Automatisation

[`.github/workflows/sbom.yml`](.github/workflows/sbom.yml) régénère et envoie les SBOM
à chaque publication de release GitHub, et peut être déclenché à la main. Il utilise
les secrets `DT_URL` et `DT_API_KEY` de l'organisation RNF-SI.

Les projets `ancrage-backend` et `ancrage-frontend` sont à créer **une fois** dans
Dependency-Track, avec leurs tags et leur rattachement au projet parent. Le workflow
ne fait que déposer des BOM.

Publier une version : mettre à jour `frontend/package.json` et le
[CHANGELOG](CHANGELOG.md), fusionner dans `main`, poser un tag annoté `vX.Y.Z`, puis
publier la release GitHub correspondante.

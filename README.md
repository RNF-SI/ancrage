# Ancrage — Boîte à outils du Diagnostic d'Ancrage Territorial

Ancrage est l'application de [Réserves Naturelles de France](https://www.reserves-naturelles.org)
qui accompagne la réalisation d'un **Diagnostic d'Ancrage Territorial (DAT)** dans
un espace naturel protégé : de la préparation de l'enquête jusqu'à l'analyse des
résultats.

> Installation et déploiement : voir [INSTALLATION.md](INSTALLATION.md).

## Le Diagnostic d'Ancrage Territorial

Une réserve naturelle ne se gère pas hors-sol : élus, riverains, usagers,
acteurs économiques et partenaires la connaissent plus ou moins bien, s'y
intéressent plus ou moins, s'y impliquent plus ou moins. Le DAT mesure cet
**ancrage territorial**. Il donne aux gestionnaires un **état de référence**, puis
des **recommandations** pour mieux intégrer le site dans son territoire.

C'est une enquête d'environ six mois, menée par une personne extérieure à l'équipe
de gestion, l'**enquêteur** :

1. **Se documenter** sur le site et sur la méthode.
2. **Identifier les acteurs** à interroger — une trentaine, répartis entre les
   groupes socio-professionnels du territoire.
3. **Mener les entretiens**, semi-directifs, à partir d'une trame commune.
4. **Saisir les réponses**, transposées en scores.
5. **Analyser** : AFOM (atouts, faiblesses, opportunités, menaces), graphiques par
   indicateur, facteurs d'influence.
6. **Rédiger le rapport** : état d'ancrage et plan d'action à intégrer au plan de
   gestion.

L'ancrage est suivi dans la durée : un nouveau DAT est attendu une dizaine d'années
plus tard. Les résultats de chaque site alimentent aussi un suivi national.

## Ce que fait l'application

Ancrage a deux volets.

### Le site public : la méthode et ses ressources

Accessible sans compte :

- **Méthodologie pas à pas** : les six étapes, avec pour chacune ses conseils, ses
  fiches et ses documents à télécharger (trame d'entretien, notice de
  consentement, journal des contacts, modèles de rapport, guide méthodologique…).
- **Vidéos** de présentation de l'ancrage territorial et « mot de l'expert » pour
  chaque étape.
- **Formation** annuelle au DAT, au siège de RNF à Dijon.
- **Formulaire de contact** — chaque message ouvre un ticket au support d'Ancrage.

### L'espace de travail : conduire un diagnostic

Réservé aux utilisateurs connectés, il remplace le tableau de saisie Excel par un
outil partagé. On y retrouve tous les diagnostics du réseau, et chacun travaille
sur les siens.

**Sites et diagnostics**

- **Carte et liste** de tous les sites étudiés et de leurs diagnostics, filtrables
  par région, département, statut du site, année et nom. Le filtre « Mes
  diagnostics » ne garde que les siens.
- **Sites** : un site se dessine sur la carte, par un point ou un polygone importé
  en GeoJSON. Ses départements se déduisent de sa géométrie, et il porte son
  statut (réserve naturelle nationale ou régionale, parc naturel, espace naturel
  sensible, site Natura 2000…) et ses habitats.
- **Diagnostics** : un diagnostic porte sur un ou plusieurs sites, pour une année
  donnée. On peut y joindre des documents.

**Acteurs et entretiens**

- **Fiche acteur** : fonction, structure, commune, groupe(s)
  socio-professionnel(s) et profil cognitif.
- **Constitution du panel** : les acteurs se créent un à un, se reprennent d'un
  diagnostic précédent (pour refaire un DAT des années après), ou s'importent
  depuis un fichier Excel.
- **Saisie des entretiens** : questionnaire organisé par thèmes, avec pour chaque
  question l'échelle de réponses attendue et un commentaire libre.
- **Statut de l'entretien**, calculé à partir des réponses obligatoires. Celles-ci
  dépendent du groupe de l'acteur (les membres du comité consultatif ont des
  questions en plus), et le thème « Changement climatique et biodiversité » reste
  facultatif.

**Analyse**

- **AFOM** : les mots-clés relevés dans les entretiens sont classés en atouts,
  faiblesses, opportunités et menaces. Les mots-clés proches se regroupent, et
  leurs occurrences sont comptées sur l'ensemble du diagnostic.
- **Graphiques** :
  - radars des trois indicateurs d'ancrage (connaissance, intérêt, implication) ;
  - scores médians par question et par groupe d'acteurs ;
  - répartition des réponses.

  Chaque graphique s'exporte en PNG, prêt à coller dans le rapport.
- **Graphiques personnalisés** : les mêmes graphiques, restreints aux questions,
  aux groupes d'acteurs ou aux acteurs choisis, avec ou sans la réponse « N'a pas
  exprimé de réponse claire ».
- **Structures** : liste des structures interrogées.

**Exports**

- **Matrice anonymisée** des réponses (Excel), disponible pour tout diagnostic.
- **Export complet** des réponses avec les coordonnées des acteurs (Excel), et
  liste des acteurs (CSV). Ces deux exports sont réservés au rédacteur du
  diagnostic.

**Droits**

- Un diagnostic ne se modifie que par **la personne qui l'a créé**. Les autres
  utilisateurs le consultent en lecture seule.
- La **date de publication du rapport** fige le diagnostic en lecture seule, y
  compris pour son rédacteur.
- Un diagnostic peut être **désactivé** : il disparaît des listes sans être
  supprimé.

## Accès

On se connecte avec son **compte du SI de RNF**. L'accès à Ancrage s'obtient sur la
[plateforme d'inscription](https://plateformes.reserves-naturelles.org) ; c'est
aussi là qu'on récupère un mot de passe oublié.

## Architecture

| | |
|---|---|
| Frontend | Angular 22, Angular Material, Leaflet (cartes), Chart.js (graphiques) |
| Backend | API REST Flask 3 (Python 3.13), SQLAlchemy, Marshmallow, Flask-Migrate |
| Base de données | PostgreSQL + PostGIS |
| Authentification | Keycloak du SI de RNF (OIDC, Authorization Code + PKCE) |
| Support | formulaire de contact → tickets Zammad |
| Mesure d'audience | Matomo de RNF |
| Sécurité des dépendances | SBOM CycloneDX envoyés à Dependency-Track à chaque release |

```
backend/     API Flask — modèles, routes, schémas, migrations, tests
frontend/    application Angular — src/app/core : coquille, authentification
scripts/     génération des SBOM
```

## Documentation

- [INSTALLATION.md](INSTALLATION.md) — installation, configuration, déploiement et
  mises à jour.
- [CHANGELOG.md](CHANGELOG.md) — journal des versions.
- [TESTS.md](TESTS.md) — points de contrôle des recettes.
- [backend/docs/documentation_technique.md](backend/docs/documentation_technique.md)
  — conventions de développement, notamment le modèle des classes du frontend.
- [CLAUDE.md](CLAUDE.md) — architecture détaillée et pièges connus.

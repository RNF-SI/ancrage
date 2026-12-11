# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Ancrage is a territorial diagnostic ("ancrage territorial") application: a Flask/Python REST API backend (`/backend`) and an Angular 22 SPA frontend (`/frontend`). It analyzes territorial anchoring through diagnostics, interviews (entretiens), site visits, actors (acteurs), questionnaires, and data visualization (maps + charts). It is part of the RNF (Réserves Naturelles de France) ecosystem and authenticates against RNF's Keycloak realm `si-rnf`. **UI, code identifiers, comments and DB labels are in French** — keep new code in French to match.

`backend/docs/documentation_technique.md` is the authoritative in-repo technical doc (in French), with worked code examples for the frontend model contract. Read it before large frontend refactors.

## Technology Stack

- **Backend**: Flask 3.1.1, SQLAlchemy 1.4 + Flask-SQLAlchemy, PostgreSQL/PostGIS via GeoAlchemy2 + Shapely, Marshmallow schemas, Flask-Migrate/Alembic, Flask-Mail, pandas/openpyxl (Excel I/O). Python 3.13.
- **Auth**: Keycloak (realm `si-rnf`), adapted from tourbières. Public client `ancrage-spa` in Authorization Code + PKCE, so the code exchange happens in the browser and the API has no login route. The API validates tokens locally with PyJWT + JWKS (`backend/auth.py`). pypnusershub / UsersHub are gone. See "Authentication — Keycloak" below.
- **Frontend**: Angular 22 (standalone components, signals), Angular Material + Bootstrap 5.3, Leaflet (+ markercluster/supercluster) for maps, Chart.js 3 + ng2-charts 11 for charts, xlsx + file-saver + html2canvas (exports), ngx-matomo, ng-recaptcha-2, Moment.js (`fr-FR` locale). Node 22.22 minimum (`frontend/.nvmrc`, run `nvm use` — nvm's default here is Node 20, which Angular 22 refuses).

## Required Local Setup (files not in the repo)

These are gitignored/untracked and the app will not build or start without them:

- **`backend/config.py`** — defines the `Config` object (`SQLALCHEMY_DATABASE_URI`, `DOMAIN_FRONT`, secrets, mail, the `KEYCLOAK_*` keys and the Zammad keys).
- **`frontend/src/environments/environment.ts`** — holds `flask_server` (API base URL), imported by every service. `angular.json` swaps in `environment.prod.ts` for the production build.
- **Log directory**: `sudo mkdir -p /var/log/ancrage && sudo chown $USER:$USER /var/log/ancrage`
- **First DB setup**: import the SQL for communes/départements/régions, then if latitude/longitude are empty:
  `UPDATE t_communes SET latitude=ST_Y(ST_Centroid(geom)), longitude=ST_X(ST_Centroid(geom));`

See `INSTALLATION.md` for full Debian 13 / Python 3.13 deployment, configuration keys, Keycloak and Zammad setup, and the one-time 1.0 upgrade (deadsnakes PPA on Ubuntu, system libs `libpq-dev libgeos-dev libproj-dev gdal-bin`).

## Development Commands

### Frontend (`cd frontend`)
```bash
npm install
npm start          # ng serve (dev server)
npm run build      # production build — NODE_OPTIONS max-old-space-size=4096 is required, the build is memory-heavy
npm run watch      # dev build with --watch
npm test           # Karma + Jasmine
ng test --include='**/foo.spec.ts'   # single spec
```
Only a handful of `.spec.ts` files exist; most components are untested.

### Backend (`cd backend`, venv with Python 3.13 active)
```bash
pip install -r requirements.txt
flask db upgrade                # apply versioned migrations (every deploy)
flask db migrate -m "message"   # after a model change: generate, REVIEW, commit the file
python feed_database.py         # load initial business data (feed_data.py also exists)
python questions.py             # (re)load questionnaire definitions
python run.py                   # dev server (debug=True). Production: gunicorn behind nginx/apache
```

### Backend Tests (pytest)
```bash
python tests/run_tests.py                          # full suite + coverage (models/routes/schemas)
python -m pytest tests/test_routes_complete.py -v   # one file
python -m pytest tests/test_routes_complete.py::test_name -v   # one test
```
`tests/conftest.py` builds the app via `create_app()` with the real `SQLALCHEMY_DATABASE_URI` from `config.py`, so a reachable database is still required. Fixtures: `app`, `client`, `runner`. Nothing neutralizes `@auth_requise`, so the route tests in `test_routes_complete.py` / `test_utilities.py` get 401. Tests that need a route either call `view.__wrapped__` (`test_contact_zammad.py`) or sign tokens with a throwaway RSA key and replace the JWKS client (`test_auth_keycloak.py`).

## Backend Architecture

- **App factory** (`app/__init__.py` `create_app()`): config → mail → Migrate → `db.init_app` → CORS (restricted to `DOMAIN_FRONT`, with the `Authorization` header allowed) → the app blueprint.
- **Single blueprint**: `routes/__init__.py` defines `bp = Blueprint('main', __name__)` and imports every route module at the bottom. **Adding a route file means adding it to that import list**, or the routes are silently never registered.
- **Route auth**: routes are protected with `@auth_requise` from `auth.py`, placed under `@bp.route(...)`. Follow this on new endpoints; note that a few existing read routes lack it. The authenticated user is `g.utilisateur` (a `Role`). **`created_by` / `modified_by` are always set server-side from `g.utilisateur.id_role`, never from the request body.**
- **Shared query helpers** live in `routes/functions.py` (e.g. `checkCCG`, `required_questions_query`), not in the route modules. Put cross-route business logic there.
- **Models**: all SQLAlchemy models in the single file `models/models.py` (~250 lines). Business tables are prefixed `t_`, association tables `cor_*`. Geographic models use GeoAlchemy2 geometry columns (`Site.geom` MULTIPOLYGON, `Site.geom_pt` POINT, SRID 4326).
- **Schemas**: Marshmallow (de)serialization in `schemas/metier.py`. **`SQLAlchemyAutoSchema` silently drops foreign-key columns** (`include_fk=False`). `created_by` / `modified_by` / `id_organisme` reference `utilisateurs` tables, so they are declared explicitly through `AuteurFieldsMixin` / `DiagnosticAuteurFieldsMixin`. A new schema for `Site`, `Acteur` or `Diagnostic` must use the mixin: `tests/test_schemas_auteurs.py` checks this. Without it, the frontend's edit rights and the "Mes diagnostics" filter compare against `undefined`.
- **Config modules**: `configs/logger_config.py`, `configs/mail_config.py` — distinct from the root `config.py`.
- Root-level scripts (`cleanup_ghost_data.py`, `feed_*.py`, `questions.py`) and `scripts/` are **data** seed or maintenance utilities, run manually. Schema changes never go there: they go in a migration.

### Domain model (the part that spans many files)

`Nomenclature` (`t_nomenclatures`) is the **universal lookup table**: themes, question sub-themes, actor categories, cognitive profiles, interview statuses, site types, habitats, and the allowed answer values (`choix_reponses`). Almost every FK named `*_id` on other models points at it. When adding a typed field, add a nomenclature entry rather than an enum column.

Main chain: `Diagnostic` → `Acteur` (interviewees) → `Reponse` (one per acteur×question, enforced by `uq_acteur_question`) → `MotCle` (keywords, self-referencing via `mots_cles_groupe`) → `Afom` (AFOM/SWOT scoring). `Diagnostic` links to `Site` many-to-many via `cor_sites_diagnostics`; `Site` links to `Departement` and habitats.

Two business rules that are easy to miss:
- **Read-only diagnostics**: a diagnostic is editable only when `created_by == current user id_role` and `is_read_only` is false; `is_disabled` soft-deletes. The frontend recomputes this per component, using the `id_role` returned by `/me`.
- **CCG questionnaire branching**: whether an actor belongs to the "Membres ou participants au CCG" category changes which questions are required for interview-status computation, and the "Changement climatique et biodiversité" sub-theme is always optional — see `routes/functions.py`.

`routes/diagnostics.py` is the largest module (~1000 lines) and holds the chart aggregation endpoints (`/diagnostics/charts/average|repartition|radars`) plus their per-diagnostic parameter updates and the Excel import.

### Contact form → Zammad ticket

`POST /mail/send` (`routes/mail.py`, behind `@auth_requise`) verifies the reCAPTCHA v3 token, then opens a ticket in Zammad — same approach as socle-v2. No e-mail is sent any more. The Zammad token and reCAPTCHA secret never leave the server. Config keys in `config.py`: `ZAMMAD_URL`, `ZAMMAD_TOKEN`, `ZAMMAD_GROUP` (`Support Ancrage`), `RECAPTCHA_SECRET_KEY`; if one is missing the route answers 500 — it **fails closed** on purpose. Lessons from socle-v2:
- **Rights are per group**: the token must belong to an agent with `create` on that group, or Zammad answers 403 at creation (a token can list groups without being allowed to create in them). Zammad also answers 403 to a call with no token at all.
- **The group name is the full path**: nested groups are written `Parent::Child`, and a partial name is rejected.
- The article is `type: web`, `sender: Customer`, `customer_id: guess:<email>`. Don't switch it to `type: email`: Zammad then requires a recipient and refuses with 422.
- Zammad's error details are logged server-side only; the client gets a generic 502. On a 502, read the backend logs.
- On RNF's infrastructure, Zammad was not reachable from SOCLE's server by its public name (containers behind pfSense, no NAT reflection; fixed with a DNS Host Override). Expect the same on Ancrage's server.

`routes/contact_home_rnf.py` (the old home-rnf form, e-mail based) is no longer called by the frontend.

## Frontend Architecture

- **Routing** (`app.routes.ts`): every route is a child of `NavHomeComponent` (`core/components/nav-home`), and protected pages use `authGuard` (`core/auth`). `/login` (`loginRedirect`) and `/logout` (`logoutLink`) never activate: they only redirect to Keycloak. `/auth/callback` is the OIDC return page.
- **`src/app/core`** — the former `RNF-SI/home-rnf` submodule, internalized (as in socle-v2). **The submodule was removed on purpose, don't bring it back**: its branches had diverged (`angular-19` vs `keycloak`, no common commit) and it no longer served as a shared base. Only what Ancrage uses was kept: app shell (`nav-home`, `search-bar-dialog`), `login`, `loading-spinner`, `SearchService`, `JsonService`. The socle's contact form, forgot-password, 404/access-denied pages, logout component, `excel`/`redirect`/`mail` services and its `input-error` pipe were dropped — Ancrage has its own `/contact` page (the footer's "Besoin d'aide ?" points to it), logout component and pipe. Auth lives in `core/auth/` and is now Keycloak (see below). `src/conf/app.config.ts` holds the Keycloak URL, realm and client id, and configures the shell (titles, menu, search, `displayFooter`, `displayPartners`).
- **Models** (`models/`): each model implements `copy()`, static `fromJson(data: Interface)`, and `toJson()`, with a matching interface in `interfaces/`. Models have **no constructor** so instances can be created with default field values. Creating or changing a model means updating all three methods and the interface — `documentation_technique.md` documents the exact per-field-type patterns (scalar / object / array). `graph-*.model.ts` are chart view models.
- **Services** (`services/`): one per model, returning `Observable<Model>` mapped through `fromJson`. Geographic services (region/departement/commune) extend **`BaseEntityService<TModel, TInterface>`** (`base-entity.service.ts`), which centralizes `getAll`, the Bearer-token header, `shareReplay`, and `fromJson` mapping.
- **`StateService`** holds cross-component reactive state (current diagnostic, current acteur, navigation breadcrumbs) as `BehaviorSubject`s with localStorage backup and validation. Prefer it over reading `localStorage` directly in components.
- **Components** (`components/`): feature areas (diagnostic, entretien, site, acteur, ancrage, diagnostic-visualisation, mes-diagnostics…). `components/parts/` = reusable children (map, graphiques, listes, imports); `components/alertes/` = modal dialogs. The stated philosophy is maximum reuse of variables, methods and components.
- **Labels**: all user-facing strings live in the `Labels` class in `utils/labels.ts` — instantiate it and use it from the template. Beware: Angular exports a homonymous `Labels`; import the project one.
- **Styling**: Angular Material with a custom theme in `src/styles/`, plus Bootstrap and the legacy `assets/css/*.css` (webflow/RNF site). `postcss.config.js` references a `tailwindcss` plugin that is not installed — Tailwind is effectively inert; don't write Tailwind classes.
- `dexie` is declared in `package.json` but is not imported anywhere in the source; there is no working offline/IndexedDB cache today.

## Authentication — Keycloak

Adapted from tourbières, with one difference that drives the whole design: Ancrage attaches its data to a local integer `id_role` (`created_by`, `modified_by`, edit rights), and its users live in local tables. **A user's stable identity is their `uuid_role`, the Keycloak `sub`, which is the same in every RNF application.** The `id_role` is only a local key.

**Frontend** (`core/auth/`):
1. A guard calls `beginKeycloakLogin()`, which stores a PKCE `code_verifier` and a `state` in `sessionStorage`, then redirects to the realm.
2. `AuthCallbackComponent` checks the `state`, then exchanges the code for tokens (stored in `localStorage`).
3. It then calls **`GET /me`**, whose answer (`id_role`, names, organisme) is what `getCurrentUser()` returns. A 403 means the account could not be recorded: the page asks the user to contact support and offers to log in with another account.
4. `apiTokenInterceptor` adds the access token **only to requests to `environment.flask_server`** and refreshes it when needed. Services must not set `Authorization` themselves. Don't send it to Keycloak either: on the token endpoint, the header breaks the code exchange.

**Backend** (`auth.py`), `@auth_requise` on every protected route:
- **Local validation**: JWKS, cached by `PyJWKClient`. The audience check is done by hand, on `aud` or else `azp` = `KEYCLOAK_APP_CLIENT_ID`, because Keycloak often puts `account` in `aud`.
- **Access is checked by Keycloak, not by the app**, as in GeoNature. The "Client Access Guard" script in the realm's browser flow requires the `access` client role of `ancrage-spa`, granted through a role mapping on the group `/applications/ancrage`. It refuses the login before any code is issued, with the generic message "invalid user or password, or access not authorized", which doesn't confirm that the credentials were right. A valid token for `ancrage-spa` therefore counts as authorization. **Don't add a group check in the app**: it duplicates Keycloak and leaks which accounts exist.
- **Identity**: the user is looked up by `uuid_role` = `sub`. When the `sub` is unknown (first login):
  - **Look for UsersHub inheritance.** The inscription platform puts the attributes `legacy_id_role` and `uuid_role` (the UsersHub uuid) on inherited accounts. **The `sub` is not always the UsersHub uuid**: an account recreated in Keycloak keeps its old uuid only in that attribute. Both are read from the token if a mapper puts them there, otherwise from the account through the Admin API, so no mapper is required.
  - **Inherited account**: if a local row matches the `legacy_id_role` or the old `uuid_role` (typically a row reloaded by the switch script), it is **re-bound to the `sub`**, which is logged. No new row is created.
  - **Account created directly in Keycloak** (no such attribute): the id is taken from `utilisateurs.t_roles_id_role_seq`, which starts at 1 000 000 so it never collides with a UsersHub id. That id will differ from the one other applications use; this is intended, since only the uuid links the applications.
  - **Admin API unreachable during a first login**: 503. This is deliberate. Creating a second identity for an inherited user would split their data, and it can't be merged automatically afterwards.
- **Provisioning**: the user is copied into `utilisateurs.t_roles` on their first request. `/me` refreshes names, e-mail and organisme. The frontend calls it at login **and once per application load** (`restoreSession()`, also triggered by `nav-home`), because the user cached in `localStorage` can be stale: names, organisme, or even `id_role` after an account has been re-bound to its UsersHub row. If `/me` fails for a transient reason, the cached user is kept; on a 401/403, the session is cleared.
- **Organisme**: it is a group `/organismes/<slug>` whose attributes (`id_organisme`, `nom_organisme`, `uuid_organisme`) are not in the token. They are read through the Admin API with the service account `KEYCLOAK_ADMIN_CLIENT_ID` / `_SECRET`, whose token is cached. If that call fails, login still succeeds and the known organisme is kept.
- **Fails closed**: missing config gives 503, never an open route. Failure causes are logged, not returned to the client.

**Keycloak setup this relies on** (realm `si-rnf`):
- **`ancrage-spa` client**: public, standard flow, PKCE S256. Redirect URIs `<origin>/auth/callback`, post-logout `<origin>/`, web origins `<origin>`, for both the production domain and `http://localhost:4200`.
- **No mapper is required.** Inheritance is read through the Admin API. Mappers for `legacy_id_role` / `uuid_role` in the access token only save one API call on first login.
- **`access` client role** on `ancrage-spa`, granted by role mapping to the group `/applications/ancrage`, which contains the users. The realm's browser flow must include the Client Access Guard (GeoNature's "Présentation Keycloak et GeoNature" deck, `GeoNature/tmp/deck-keycloak`).
- **`ancrage-admin` client**: confidential, service account only, with the `realm-management` roles `view-users` and `query-groups`.

### Local user tables (`utilisateurs` schema)

`utilisateurs.t_roles` and `utilisateurs.bib_organismes` are **ordinary local tables** (models `Role`, `Organisme`). `uuid_role` is `NOT NULL UNIQUE` and is the lookup key. `id_role` is either the UsersHub id or a value from `t_roles_id_role_seq` (≥ 1 000 000); `id_organisme` keeps the Keycloak group attribute. No passwords are stored. They used to be postgres_fdw foreign tables pointing at geonature_global. Migration `0002_utilisateurs_locaux` does the switch, in one transaction, and also works on a database that is already switched:
1. copies the users cited in `t_diagnostics` / `t_sites` / `t_acteurs`, plus their organismes;
2. drops the foreign tables;
3. sets the `0` ("unknown author") values to NULL;
4. adds FKs from `created_by`, `modified_by` and `t_diagnostics.id_organisme`;
5. creates the `id_role` sequence and the missing spatial indexes on `t_sites`.

If a cited id can't be found, it stops with nothing modified.

So the tables only contain Ancrage users: the ones cited by existing data plus whoever has logged in since.

## Angular 22 Conventions (follow these)

- **Standalone components** with explicit `imports: [...]` — no NgModules, no `standalone: true` (it's the default). Providers are configured in `main.ts` via `bootstrapApplication`.
- **`inject()`** over constructor injection: `private siteService = inject(SiteService);`
- **Signals** for state: `diagnostic = signal<Diagnostic>(new Diagnostic());` — read with `this.diagnostic()`.
- **`effect()`** in the constructor instead of `ngOnInit`/`ngAfterViewInit`.
- **Input signals**: `data = input<any>();` instead of `@Input()`. They are read-only — copy into a local variable if the component mutates the value.
- **`@if` / `@for`** control flow instead of `*ngIf` / `*ngFor`.
- Use `forkJoin` for parallel API calls; anything still using `Subscription` must unsubscribe in `ngOnDestroy`.
- Path aliases: `@app/*`, `@services/*`, `@assets/*`, plus `src/*` (e.g. `src/conf/app.config`). TypeScript 6 refuses `baseUrl`, so they are all declared in `paths`; `moduleResolution` is `bundler` (Angular 22 packages don't resolve under `node10`).
- **Change detection**: Angular 22 is zoneless by default, but the app still relies on zone.js — `main.ts` provides `provideZoneChangeDetection()`. Remove it and HTTP responses stop triggering rendering: views stay empty **with no error**. The official migration also put `ChangeDetectionStrategy.Eager` on every component to keep the old behaviour.
- **Route guards** must be functions (`CanActivateFn`): Angular 22 calls class guards as functions and fails with "guard is not a function". Wrap a remaining class with `mapToCanActivate([...])`, as done for `LogoutLinkService`.
- **Notifications**: use `NotificationService` (`core/services`, MatSnackBar) — `success/info/warning/error(message, titre?)`. It replaced ngx-toastr, which has no Angular 22 release; colours and position (below the navbar) are in `styles.scss`.
- **Charts**: ng2-charts 11 — import `BaseChartDirective` (no more `NgChartsModule`); `provideCharts(withDefaultRegisterables())` is in `main.ts`.
- Leaflet.markercluster's types are loaded through `"types"` in `tsconfig.app.json` / `tsconfig.spec.json` (the side-effect import of `leaflet.markercluster/dist/...` does not pull them in).

## Database & Migrations

PostgreSQL with PostGIS. **The schema is managed only through Alembic migrations, versioned in `backend/migrations/versions/`.** No manual SQL or Python script for schema changes.
- **Changing the schema**: edit `models/models.py`, run `flask db migrate -m "..."`, **review** the generated file (autogenerate misses or mangles some things), run `flask db upgrade`, and commit the file together with the model change. `flask db check` must then report nothing.
- **`migrations/env.py`** manages two schemas, `public` and `utilisateurs`, and ignores everything else. It uses GeoAlchemy2's `alembic_helpers`: Geometry columns and their GiST indexes are rendered as `create_geospatial_*`, and PostGIS tables (`spatial_ref_sys`…) are ignored.
- **`0001_etat_initial`**: the business schema before Keycloak, including `CREATE EXTENSION postgis`. A blank database is fully built by `flask db upgrade`.
- **`0002_utilisateurs_locaux`**: the local user tables (see above).
- **A database created before the migrations were versioned** (production, an old local copy): run once `flask db stamp --purge 0001 && flask db upgrade`. `--purge` drops the orphan local revision, e.g. `081ef75dc604`.
- A data change that goes with a schema change (backfill, cleanup of the `0` authors…) belongs in the same migration, with `op.execute`.
## Notes

- Linux-targeted (use WSL on Windows).
- Numerous console errors from JS files at app startup are known-benign.

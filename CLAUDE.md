# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Ancrage is a territorial diagnostic ("ancrage territorial") application: a Flask/Python REST API backend (`/backend`) and an Angular 22 SPA frontend (`/frontend`). It analyzes territorial anchoring through diagnostics, interviews (entretiens), site visits, actors (acteurs), questionnaires, and data visualization (maps + charts). It is part of the RNF (Réserves Naturelles de France) ecosystem and reuses GeoNature's `pypnusershub` for authentication. **UI, code identifiers, comments and DB labels are in French** — keep new code in French to match.

`backend/docs/documentation_technique.md` is the authoritative in-repo technical doc (in French), with worked code examples for the frontend model contract. Read it before large frontend refactors.

## Technology Stack

- **Backend**: Flask 3.1.1, SQLAlchemy 1.4 + Flask-SQLAlchemy, PostgreSQL/PostGIS via GeoAlchemy2 + Shapely, Marshmallow schemas, Flask-Migrate/Alembic, Flask-Mail, pandas/openpyxl (Excel I/O). Python 3.13.
- **Auth**: `pypnusershub` (GeoNature usershub) with the `LocalProvider`. This is NOT plain Flask-Login/Authlib — auth and register routes come from `pypnusershub`. The frontend sends `Authorization: Bearer <token>`; the token lives in `localStorage` under `tk_id_token`.
- **Frontend**: Angular 22 (standalone components, signals), Angular Material + Bootstrap 5.3, Leaflet (+ markercluster/supercluster) for maps, Chart.js 3 + ng2-charts 11 for charts, xlsx + file-saver + html2canvas (exports), ngx-matomo, ng-recaptcha-2, Moment.js (`fr-FR` locale). Node 22.22 minimum (`frontend/.nvmrc`, run `nvm use` — nvm's default here is Node 20, which Angular 22 refuses).

## Required Local Setup (files not in the repo)

These are gitignored/untracked and the app will not build or start without them:

- **`backend/config.py`** — defines the `Config` object (`SQLALCHEMY_DATABASE_URI`, `DOMAIN_FRONT`, secrets, mail).
- **`frontend/src/environments/environment.ts`** — holds `flask_server` (API base URL), imported by every service. `angular.json` swaps in `environment.prod.ts` for the production build.
- **Log directory**: `sudo mkdir -p /var/log/ancrage && sudo chown $USER:$USER /var/log/ancrage`
- **First DB setup**: import the SQL for communes/départements/régions, then if latitude/longitude are empty:
  `UPDATE t_communes SET latitude=ST_Y(ST_Centroid(geom)), longitude=ST_X(ST_Centroid(geom));`

See `README.md` for full Debian 13 / Python 3.13 deployment (deadsnakes PPA on Ubuntu, system libs `libpq-dev libgeos-dev libproj-dev gdal-bin`).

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
flask db migrate -m "message"   # only after model changes
flask db upgrade                # apply migrations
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
`tests/conftest.py` builds the app via `create_app()` and **mocks `pypnusershub`'s `AuthManager.init_app`** so tests run without the auth backend. It keeps the real `SQLALCHEMY_DATABASE_URI` from `config.py` (despite the "base en mémoire" comment), so a reachable database is still required. Fixtures: `app`, `client`, `runner`.

## Backend Architecture

- **App factory** (`app/__init__.py` `create_app()`): the ordering matters and is fragile. It wires config → mail → Migrate → CORS → `db.init_app`, then **injects `db` into `pypnusershub.db`, `pypnusershub.db.models`, `pypnusershub.auth` and `pypnusershub.login_manager` before** initializing `login_manager` / `auth_manager` with the `LocalProvider`, then registers the pypnusershub auth + register blueprints, then the app blueprint. Reordering these steps breaks auth.
- **Single blueprint**: `routes/__init__.py` defines `bp = Blueprint('main', __name__)` and imports every route module at the bottom. **Adding a route file means adding it to that import list**, or the routes are silently never registered.
- **Route auth**: routes are protected with `@check_auth(1)` from `pypnusershub.decorators`, placed under `@bp.route(...)`. Follow this on new endpoints — note a few existing routes lack it.
- **Shared query helpers** live in `routes/functions.py` (e.g. `checkCCG`, `required_questions_query`), not in the route modules. Put cross-route business logic there.
- **Models**: all SQLAlchemy models in the single file `models/models.py` (~250 lines). Business tables are prefixed `t_`, association tables `cor_*`. Geographic models use GeoAlchemy2 geometry columns (`Site.geom` MULTIPOLYGON, `Site.geom_pt` POINT, SRID 4326).
- **Schemas**: Marshmallow (de)serialization in `schemas/metier.py`.
- **Config modules**: `configs/logger_config.py`, `configs/mail_config.py` — distinct from the root `config.py`.
- Root-level scripts (`add_*_column.py`, `cleanup_ghost_data.py`, `feed_*.py`, `questions.py`) are one-off maintenance/seed utilities run manually.

### Domain model (the part that spans many files)

`Nomenclature` (`t_nomenclatures`) is the **universal lookup table**: themes, question sub-themes, actor categories, cognitive profiles, interview statuses, site types, habitats, and the allowed answer values (`choix_reponses`). Almost every FK named `*_id` on other models points at it. When adding a typed field, add a nomenclature entry rather than an enum column.

Main chain: `Diagnostic` → `Acteur` (interviewees) → `Reponse` (one per acteur×question, enforced by `uq_acteur_question`) → `MotCle` (keywords, self-referencing via `mots_cles_groupe`) → `Afom` (AFOM/SWOT scoring). `Diagnostic` links to `Site` many-to-many via `cor_sites_diagnostics`; `Site` links to `Departement` and habitats.

Two business rules that are easy to miss:
- **Read-only diagnostics**: a diagnostic is editable only when `created_by == current user id_role` and `is_read_only` is false; `is_disabled` soft-deletes. The frontend recomputes this per component.
- **CCG questionnaire branching**: whether an actor belongs to the "Membres ou participants au CCG" category changes which questions are required for interview-status computation, and the "Changement climatique et biodiversité" sub-theme is always optional — see `routes/functions.py`.

`routes/diagnostics.py` is the largest module (~1000 lines) and holds the chart aggregation endpoints (`/diagnostics/charts/average|repartition|radars`) plus their per-diagnostic parameter updates and the Excel import.

### Contact form → Zammad ticket

`POST /mail/send` (`routes/mail.py`, behind `@check_auth(1)`) verifies the reCAPTCHA v3 token, then opens a ticket in Zammad — same approach as socle-v2. No e-mail is sent any more. The Zammad token and reCAPTCHA secret never leave the server. Config keys in `config.py`: `ZAMMAD_URL`, `ZAMMAD_TOKEN`, `ZAMMAD_GROUP` (`Support Ancrage`), `RECAPTCHA_SECRET_KEY`; if one is missing the route answers 500 — it **fails closed** on purpose. Lessons from socle-v2:
- **Rights are per group**: the token must belong to an agent with `create` on that group, or Zammad answers 403 at creation (a token can list groups without being allowed to create in them). Zammad also answers 403 to a call with no token at all.
- **The group name is the full path**: nested groups are written `Parent::Child`, and a partial name is rejected.
- The article is `type: web`, `sender: Customer`, `customer_id: guess:<email>`. Don't switch it to `type: email`: Zammad then requires a recipient and refuses with 422.
- Zammad's error details are logged server-side only; the client gets a generic 502. On a 502, read the backend logs.
- On RNF's infrastructure, Zammad was not reachable from SOCLE's server by its public name (containers behind pfSense, no NAT reflection; fixed with a DNS Host Override). Expect the same on Ancrage's server.

`routes/contact_home_rnf.py` (the old home-rnf form, e-mail based) is no longer called by the frontend.

## Frontend Architecture

- **Routing** (`app.routes.ts`): every route is a child of `NavHomeComponent` (`core/components/nav-home`) and guarded by `authGuard` (`core/auth`). Login, `AuthService` (`getCurrentUser()`) and the logout guard live in `@app/core/...`. "Mot de passe oublié" is an external link to `plateformes.reserves-naturelles.org/mot-de-passe-oublie` — there is no in-app reset page.
- **`src/app/core`** — the former `RNF-SI/home-rnf` submodule, internalized (as in socle-v2). **The submodule was removed on purpose, don't bring it back**: its branches had diverged (`angular-19` vs `keycloak`, no common commit) and it no longer served as a shared base. Only what Ancrage uses was kept: app shell (`nav-home`, `search-bar-dialog`), `login`, `loading-spinner`, `SearchService`, `JsonService`. The socle's contact form, forgot-password, 404/access-denied pages, logout component, `excel`/`redirect`/`mail` services and its `input-error` pipe were dropped — Ancrage has its own `/contact` page (the footer's "Besoin d'aide ?" points to it), logout component and pipe. Auth is isolated in `core/auth/`: the only part to re-sync if RNF moves to Keycloak. `src/conf/app.config.ts` still configures the shell (titles, menu, search, `displayFooter`, `displayPartners`).
- **Models** (`models/`): each model implements `copy()`, static `fromJson(data: Interface)`, and `toJson()`, with a matching interface in `interfaces/`. Models have **no constructor** so instances can be created with default field values. Creating or changing a model means updating all three methods and the interface — `documentation_technique.md` documents the exact per-field-type patterns (scalar / object / array). `graph-*.model.ts` are chart view models.
- **Services** (`services/`): one per model, returning `Observable<Model>` mapped through `fromJson`. Geographic services (region/departement/commune) extend **`BaseEntityService<TModel, TInterface>`** (`base-entity.service.ts`), which centralizes `getAll`, the Bearer-token header, `shareReplay`, and `fromJson` mapping.
- **`StateService`** holds cross-component reactive state (current diagnostic, current acteur, navigation breadcrumbs) as `BehaviorSubject`s with localStorage backup and validation. Prefer it over reading `localStorage` directly in components.
- **Components** (`components/`): feature areas (diagnostic, entretien, site, acteur, ancrage, diagnostic-visualisation, mes-diagnostics…). `components/parts/` = reusable children (map, graphiques, listes, imports); `components/alertes/` = modal dialogs. The stated philosophy is maximum reuse of variables, methods and components.
- **Labels**: all user-facing strings live in the `Labels` class in `utils/labels.ts` — instantiate it and use it from the template. Beware: Angular exports a homonymous `Labels`; import the project one.
- **Styling**: Angular Material with a custom theme in `src/styles/`, plus Bootstrap and the legacy `assets/css/*.css` (webflow/RNF site). `postcss.config.js` references a `tailwindcss` plugin that is not installed — Tailwind is effectively inert; don't write Tailwind classes.
- `dexie` is declared in `package.json` but is not imported anywhere in the source; there is no working offline/IndexedDB cache today.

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

PostgreSQL with PostGIS. On model changes: `flask db migrate -m "..."` then `flask db upgrade`. **`backend/migrations/` is gitignored**, so migrations are environment-local — coordinate schema changes via model edits and regeneration, never by committing migration files.

## Notes

- Linux-targeted (use WSL on Windows).
- Numerous console errors from JS files at app startup are known-benign.

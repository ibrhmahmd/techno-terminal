# AGENTS.md — Techno Terminal

FastAPI + SQLModel + PostgreSQL backend for STEM education center management.
Supabase Auth, 12 business modules, plain-SQL migrations. Python `>=3.11,<3.13` (`.python-version` pins 3.11.9). The `audit` module (ADR-0011) carries a Streamlit demo UI (`audit_dashboard.py` launcher); it is never deployed. Its API (admin-only): `GET /api/v1/audit/scenarios` (checks A–G and I with counts; H was retired, #275) and `GET /api/v1/audit/scenarios/{code}` (typed, paginated anomaly rows).

## Entry Points

- **Dev**: `fastapi dev main.py` — hot reload (needs the package installed: `uv sync` or `pip install -e .`). `main.py` is the only entry point (#117).
- **Prod**: FastAPI Cloud. Root `main.py` re-exports `app.api.main:app` (built via `create_app()`) as the deploy entrypoint.
- **Audit demo UI**: `uv sync --extra dashboard`, then `streamlit run audit_dashboard.py` (launches `app/modules/audit/ui/app.py`; settings come from the app config, so `TESTING=true TEST_ENV_FILE=.env.test.local` points it at the local DB).

## Required Env

`DATABASE_URL`, `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`,
`GMAIL_SENDER_ADDRESS`, `GMAIL_APP_PASSWORD`.

Optional: `AUTH_VERIFY_MODE` (`local` default, or `remote`; see Auth Flow). Optional PDF/receipt settings in `app/core/config.py`. `FRONTEND_BASE_URL` (the UI origin, e.g. `https://app.example.com`) is needed for invite emails: without it, `POST /admin/users/invite` creates the invite but sends no link (#148). `NOTIFICATION_ALLOWLIST` (comma-separated emails): when set, email goes only to listed contacts and every other send is logged as suppressed (#290); set on staging to the owner's address, unset in production.

## Commands

| Task | Command |
|------|---------|
| Install deps | `pip install -e .` |
| Install (locked) | `uv sync` |
| Dev server | `fastapi dev main.py` |
| Prod server | `uvicorn app.api.main:app --host 0.0.0.0 --port 8000` |
| Single test | `pytest app/modules/crm/tests/test_crm.py::test_student_list -v` |
| Local test DB | `scripts/local_test_db.sh up` (also `reset`/`down`; writes `.env.test.local`) |
| Local gate | `pytest -m "not supabase" -v` |
| Supabase staging tests | `TEST_ENV_FILE=.env.staging pytest -m supabase -v` |
| All tests (local) | `pytest -v` (collects `app/` and `tests/`; env file chosen in `config.py`; `.env.test.local` wins under pytest) |
| Coverage | `pytest -v --cov=app --cov-report=term-missing` |
| DB init | `psql "$DATABASE_URL" -f db/schema.sql` |
| Schema verify | `python scripts/verify_test_db.py` |
| Get test JWT | `TESTING=true TEST_ENV_FILE=.env.staging python scripts/get_test_jwt.py` |
| Architecture contracts | `pytest tests/architecture -q` (snapshot regen: `UPDATE_OPENAPI_SNAPSHOT=1 pytest tests/architecture/test_openapi_snapshot.py`) |

### Architecture contracts

`pytest tests/architecture` runs four import-graph rules against `app/modules` (module order and facades per ADR-0003, in-module layers per ADR-0002, no `get_session()` per ADR-0001), a guard that every module imports standalone in a fresh interpreter (facades whose models are read from below load their services lazily), a guard that no `Model(...)` call passes a keyword its Pydantic model does not define (Pydantic would drop it silently, #151), plus an OpenAPI spec snapshot. Every rule fails on any violation in any module; a summary table with the per-module counts is printed at the end of the run. The snapshot compares `create_app().openapi()` against `tests/snapshots/openapi.json`; regenerate it with `UPDATE_OPENAPI_SNAPSHOT=1` only for a ticket that names an API change.

## Architecture

`app/` follows the target shape recorded in `docs/adr/`. Read the relevant ADR before writing, moving, or reviewing code under `app/modules` or `app/api`. All twelve modules are enforced by `pytest tests/architecture`.

Architecture: modular monolith per the `modular-architecture` skill ([ibrhmahmd/modular-architecture](https://github.com/ibrhmahmd/modular-architecture)), tier full; decisions in `docs/adr/` (they override the skill's defaults); module order as in ADR-0003. Load the skill for structural work: adding a module, moving code between modules or layers, migrating a module, cross-module workflows, reviewing such diffs.

### Target shape (ADRs)

| ADR | Rule |
|-----|------|
| [0001](docs/adr/0001-one-unit-of-work-per-use-case.md) | One injected `UnitOfWork` per use case; only the top-level use case commits, before external I/O. Services never call `get_session()`. |
| [0002](docs/adr/0002-horizontal-modules-own-their-api.md) | Each module: `api/ → services/ → repositories/ → schemas/, models/`; `__init__.py` is its facade. `app/api/` holds only shared HTTP code. |
| [0003](docs/adr/0003-module-dependency-order-and-facades.md) | Fixed module order, bottom→top: auth, hr, crm, academics, enrollments, attendance, competitions, finance, tasks, notifications, analytics, audit. Import only lower modules, only via their facade. Enforced by `pytest tests/architecture`. |
| [0004](docs/adr/0004-read-any-model-write-only-your-own.md) | Any repository may read any model; writes only to its own module's tables. Raw SQL only in repositories. |
| [0005](docs/adr/0005-auth-is-the-identity-layer-below-hr.md) | auth is the identity layer at the bottom; hr provisions logins through `auth.provision_login()`. |
| [0006](docs/adr/0006-cross-module-writes-live-in-the-highest-module.md) | A write workflow spanning modules lives in the highest module involved. |
| [0007](docs/adr/0007-per-module-notifier-ports.md) | Modules notify through their own Notifier port, called after commit; services take no `BackgroundTasks`. |
| [0008](docs/adr/0008-interfaces-only-where-two-adapters-exist.md) | A Protocol/ABC exists only where two adapters (a test fake counts) satisfy it. |
| [0009](docs/adr/0009-services-call-siblings-through-the-shared-unit-of-work.md) | A service may call a sibling service in its module only through the shared injected `UnitOfWork`; services never build their own dependencies or sessions. |
| [0010](docs/adr/0010-validation-splits-between-schemas-and-services.md) | Format checks are Pydantic validators on schemas; DB/business-state rules live in services; no `validators/` layer. |
| [0011](docs/adr/0011-audit-is-the-twelfth-module.md) | `audit` is the twelfth module, on top; its Streamlit pages are a `ui/` layer (demo only, never deployed, optional `dashboard` deps). |
| [0012](docs/adr/0012-operate-analyse-verify.md) | finance operates (money writes, day-to-day reads), analytics analyses (every aggregate), audit verifies (integrity checks). SQL views are the source of truth for aggregates. |

Rules that hold everywhere:
- **Repositories**: pure SQLModel queries, zero business rules. Services hold business logic.
- **DTO naming**: Input `{Operation}{Entity}Input`, Output `{Entity}{Operation}Result`, Read `{Entity}{Qualifier}DTO`.
- **Typed Contracts**: services and repositories return named Pydantic DTOs or ORM models (`model_config = ConfigDict(from_attributes=True)`), never `dict`, `list[dict]` or `tuple`.
- **HTTP schemas stay out of services**: services never import a router's request/response schemas.

## Auth Flow

1. `Authorization: Bearer <jwt>` → `get_current_user()` (a plain `def`, run in the threadpool) verifies the token locally against the Supabase JWKS (`app/core/jwt_verify.py`: ES256/RS256, `aud=authenticated`, `iss={SUPABASE_URL}/auth/v1`, signature, `exp`). Trade-off: a session ended only on the Supabase side stays valid until the token expires (~1 h). `AUTH_VERIFY_MODE=remote` restores the per-request `get_supabase_anon().auth.get_user()` call (default `local`).
2. Maps to local `User` via `lookup_user_by_supabase_uid()` (facade function that opens a short UoW).
3. Role comes from the **local `users.role` column** (JWT only proves identity). Role guards in `app/api/deps.py`: `require_admin` (`admin` + `system_admin`), `require_system_admin`, `require_any` (alias for `get_current_user`).

**Test tokens**:
- **Real Supabase JWT** — `admin_token` fixture in `app/conftest.py`, expires ~1h, regen via `python scripts/get_test_jwt.py`.
- **Mock tokens** — `system_admin_token`, `mock_admin_token` via `app/testing/jwt_mocks.py` (HS256, `TEST_SECRET`).
- **Auth bypass** — `override_auth` fixture replaces `get_current_user` entirely; pair with mock headers.

**Notifier wiring (ADR-0007)**: `auth` declares `AuthNotifier` port; `notifications.adapters` provides `NotificationServiceAuthNotifier` adapter; wired in `create_app()` via `app.dependency_overrides[auth_deps.get_auth_notifier] = notifications_adapters.get_auth_notifier`. Login route calls `notifier.admin_login(...)` **after** `uow.commit()`; notifier failures are logged and never fail the login.

## Response Envelope

```json
{"success": true,  "data": ..., "message": "..."}
{"success": false, "error": "NotFoundError", "message": "..."}
```

## Exception → HTTP Mapping

`NotFoundError`→404, `ValidationError`→422, `BusinessRuleError`→409, `ConflictError`→409, `AuthError`→401. Pydantic `RequestValidationError`→422.

## Gotchas

### Router Registration Order
`group_directory_router` MUST register before `groups_router` — `/{group_id}` shadows `/enriched`. The router lives in `app/modules/academics/api/` and `app/api/main.py` registers it first.

### Scheduled Jobs (pg_cron)
There is no in-process scheduler and `create_app()` has no lifespan. Supabase pg_cron + pg_net call `POST /api/v1/internal/tasks/spawn` (`app/modules/tasks/api/internal_router.py`, idempotent per Cairo day) and `/api/v1/notifications/internal/reports/*` (`app/modules/analytics/api/internal_reports_router.py`; analytics builds the reports, notifications' `ReportDeliveryService` sends them, #116). Both are guarded by the `X-Internal-Trigger-Secret` header ↔ `settings.internal_trigger_secret` (`verify_internal_trigger_secret` in `app/api/deps.py`; an empty secret is always rejected). Setup script and order: `db/cron/` (applied by hand per environment, not a migration).

### Staging-only E2E purge (#218)
`POST /api/v1/internal/e2e/purge?run_id=` (header `X-E2E-Purge-Secret`) hard-deletes the UI E2E suite's data: rows named `e2e-` (or `e2e-<run_id>-`) and everything linked to them, in one transaction, returning counts per table. The route is registered by `create_app()` only when `APP_ENVIRONMENT=staging` (404 elsewhere), and the handler refuses with 403 `ForbiddenError` unless that holds AND the project ref in `DATABASE_URL` equals `STAGING_PROJECT_REF`; a missing, wrong or unconfigured (empty) `E2E_PURGE_SECRET` gives 401. All three env vars default to empty and are set only on the staging deployment. The use case is `finance/services/e2e_purge_service.py` (ADR-0006); each module deletes its own tables through its `*E2EPurgeService` (ADR-0004).

### Migrations
Plain SQL files in `db/migrations/`. Duplicate prefix numbers exist (`008`, `020`, `021`, `022`, `026`, `030`, `036`, `051`, `057`) — apply in **chronological order**, not numeric. Cleanup migrations: `042`–`049`. Schema: 19 modular files in `db/schema/` applied via `db/schema.sql`. There is no Alembic: migrations are plain SQL files applied by hand.

### Database Pool (code truth in `app/db/connection.py`)
`pool_size=10, max_overflow=5 (15 total), pool_timeout=30, pool_pre_ping=True, pool_recycle=240s` (below Supabase's ~5 min idle cut-off), `pool_use_lifo=True` (keeps few connections warm, fewer pooler re-auths, #295), `sslmode=prefer`, `statement_timeout` 60 s (`STATEMENT_TIMEOUT_MS`): set per transaction with `SET LOCAL` by a `begin` listener, because the Supabase transaction pooler drops the libpq startup option (#191); the startup option stays as a fallback for direct connections, `expire_on_commit=False`.

### Test Layout
Tests live with the code they test (#109): `app/modules/<module>/tests/` (API pins in `characterization/`, notifier fakes in `fakes.py`), plus `app/db/tests`, `app/api/tests`, `app/core/tests`. Shared fixtures are in `app/conftest.py`, shared helpers in `app/testing/`. Cross-module tests go to the highest module involved. Only the repo-wide contracts stay in `tests/architecture/` (+ `tests/snapshots/`); `test_test_location.py` fails on a test file anywhere else. pytest runs with `--import-mode=importlib`; test code is excluded from the deploy and the built package.

### Test Isolation
`db_session` fixture uses `get_session()` context manager — rollback only happens if the test raises. Successful tests simply close without explicit rollback; uncommitted mutations are lost on session close. `seeded_session` fixture (module-scoped) explicitly rolls back on teardown for zero side effects between modules.

`uow` and `client_with_uow` (app/conftest.py) are the standard for new tests that write: the injected `UnitOfWork` commits against a SAVEPOINT inside an outer transaction that is rolled back at teardown, so even committed rows leave zero state (commit-safe, idempotent). `client_with_uow` overrides `get_uow` on the real app without starting lifespan schedulers. `db_session`/`seeded_session` remain for seeding committed rows that code opening its own session must see.

### Testing DB Policy (environment ladder)
| Tier | Target | Allowed |
|------|--------|---------|
| Dev/unit | Local `postgres:17` container (`techno-test-db`, `127.0.0.1:55432`) | Full fast gate, destructive resets (`scripts/local_test_db.sh reset`), migration dry-runs |
| Staging | Supabase **staging** project (`qugffjtucavdseczbata`, named `techno-terminal-testingdb` until 2026-11-20) | Forward-only migrations FIRST, full pytest gate, live smoke via `TESTING=true fastapi dev main.py` |
| Prod | production Supabase project (ID deliberately not recorded in this public repo) | Migrations only after the staging gate is green |

- `.env.staging` (the Supabase staging project; was `.env.test` until #230) serves BOTH pytest and the server (`select_env_file` in `app/core/config.py` selects it when running under pytest or `TESTING=true`). Its `DATABASE_URL`, `SUPABASE_URL`, and keys must all point at the SAME project — `get_engine()` logs a warning on mismatch (`app/db/connection.py:_warn_on_project_mismatch`).
- **Local gate (#28):** `scripts/local_test_db.sh up` spins up a throwaway `postgres:17` container (`techno-test-db`, `127.0.0.1:55432`), applies `db/schema.sql`, and writes `.env.test.local` (a copy of `.env.staging` with `DATABASE_URL` swapped, `LOGFIRE_TOKEN` and `APP_ENVIRONMENT` dropped, Gmail credentials replaced by dummies). Under pytest, `config.py:select_env_file` prefers an explicit `TEST_ENV_FILE`, then `.env.test.local` if present, else `.env.staging`. The gate is `pytest -m "not supabase"` — it never touches Supabase. Resets are localhost/container only.
- **`supabase` marker:** registered in `pyproject.toml`. Tests that need real Supabase auth/API are either auto-marked (any test requesting the `admin_token` fixture, via the `pytest_collection_modifyitems` hook in `app/conftest.py`) or explicitly decorated `@pytest.mark.supabase`. Run them once per sprint against the Supabase staging project with `TEST_ENV_FILE=.env.staging pytest -m supabase`. No current test uses the `admin_token` fixture; if one does, generate a token with `TESTING=true TEST_ENV_FILE=.env.staging python scripts/get_test_jwt.py` (export it as `TEST_ADMIN_JWT`); without it, `admin_token` tests skip.
- NEVER apply `db/schema.sql` or reset scripts to the Supabase staging DB (it holds restored data) — resets are localhost/CI-container only.
- Suite rows persist on the Supabase staging DB by design; everything is uuid-tagged debris.
- Migration ladder: write migration → apply to the staging project → green HR/CI gates there → then prod.

### CI
- `.github/workflows/tests.yml` runs on every PR into `staging`/`main` and every push to `staging`: a throwaway `postgres:17` service, `db/schema.sql`, `uv sync --locked`, then `pytest tests/architecture` and `pytest -m "not supabase"`. It needs no secrets: external services get dummy values from a generated `.env.ci`. The suite must stay at 0 failures on a fresh DB; a production bug a test exposes is a strict `xfail` naming its issue, never a loosened test.
- `.github/workflows/deploy-staging.yml` deploys the `staging` branch to the FastAPI Cloud staging app on every push.
- `supabase`-marked tests never run in CI; run them once per sprint against the staging project (see the environment ladder).

### Dead Code Discipline
Before any refactoring, grep for callers of every method. Delete dead code immediately — never migrate it into a new structure. Zero tolerance for commented-out code, deprecated shims, or superseded subset methods.

## Work Tracking

GitHub Issues. The prioritised roadmap is #111 (tiers by urgency, safety and size; labels `tier-*`, `size: *`, `needs-ui-check`, `parked`); each issue ends with a "Plan" section holding the decision taken. Cross-cutting API rules decided 2026-10-12: unknown ids return 404 `NotFoundError`; debt is a positive remaining amount; routers raise domain errors, never a bare `HTTPException`.

## Speckit Pipeline

`constitution → specify → clarify → plan → tasks → implement → analyze`. All feature work validates against `.specify/memory/constitution.md`. Active plans live in `specs/*/plan.md`.

## Deployment

- **Platform**: FastAPI Cloud. Entrypoint: root `main.py`. Dependencies come from `pyproject.toml` (`requirements.txt` is gone).
- **Health**: `/health`, `/kaithhealthcheck`.
- **Staging**: the `staging` branch auto-deploys via GitHub Actions to the staging app (token and app id are secrets of the GitHub `staging` environment). The local `.fastapicloud/cloud.json` links to production, so a manual staging deploy needs `fastapi deploy --app-id <staging-app-id>`.
- **Production**: deployed manually by the owner from `main`, only after the sprint is green on staging. Never wire `main` to a workflow.
- **Branch rules**: all work lands on `staging` through a PR; never push, merge or open a PR into `main` except the owner's release PR from `staging`. Enforcement is described in [docs/branch-protection.md](docs/branch-protection.md).

## Business Reports

Four finalized report queries (new customers, old customers, waiting students, round cost) live in `specs/archive/035-business-reports-feature/spec.md`. Key schema notes: `group_levels` table tracks rounds, `student_status` is an enum (`active`/`waiting`/`inactive`), soft delete via `deleted_at`/`deleted_by`. Always verify against the live schema; docs can lag behind.

**Open:** Existing waiting students have NULL `waiting_since` (the migration `068` trigger only covers new transitions; no backfill). Report 3 falls back to `COALESCE(waiting_since, created_at)`. Part-time instructor cost report not yet scoped.

<!-- SPECKIT START -->
No active spec. The last one, 041 (scheduled report date range), is in `specs/archive/`.
<!-- SPECKIT END -->

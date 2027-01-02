# D: login and HTML room catalogue

Owner: Herman. Task: [EIE-65](https://linear.app/eie60029-group-7/issue/EIE-65), planned in EIE-50. Work remains on `development` for review.

Implemented: synthetic login, current-user lookup, logout, configurable room-read permissions and active-room listing with plain HTML/CSS/JS. Seat lookup, booking availability, administration, password-reset UI, WeChat, notifications and cloud deployment are later increments.

## Quick start

Prerequisites: Docker Desktop is running with Linux containers enabled, and Docker Compose v2 is available. In PowerShell, start from the repository root:

```powershell
Set-Location .\Project
python .\d-shared\scripts\init_local.py
docker compose up --build -d
docker compose ps -a
```

Wait until PostgreSQL is healthy, the one-shot `migrate` service exits with code 0, and D is healthy. Open [the local app](http://127.0.0.1:8000). Log in with `DEMO-STUDENT-001` and the generated `D_SEED_PASSWORD` in `Project\.env`. Do not share or commit that file. The generator preserves an existing file; copying the blank `.env.example` alone is insufficient.

Startup waits for PostgreSQL, applies migrations, inserts missing synthetic fixtures and starts D. Existing account/password/permission/room changes survive seed reruns. Ports are loopback-only. Use the exact documented URL: browser writes must match `D_ORIGIN`.

| Login | Initial behavior |
| --- | --- |
| `DEMO-STUDENT-001` | Student, room read |
| `DEMO-TEACHER-001` | Teacher, room read, classroom application submit |
| `DEMO-ADMIN-001` | Administrator, room read; no admin UI yet |
| `DEMO-DISPATCHER-001` | Dispatcher, room read for reporting repair tickets |
| `DEMO-TECHNICIAN-001` | Technician, assigned-ticket access in M3 |
| `DEMO-TA-001` | Student and teacher, room read, classroom application submit |
| `DEMO-ROOM-APPROVER-001` | Stage 1 approver for rooms 101 and 201 in a fresh seed |
| `DEMO-CAMPUS-APPROVER-001` | Stage 2 approver for room 201's campus in a fresh seed |
| `DEMO-DENIED-001` | Login works; room listing returns 403 |
| `DEMO-DISABLED-001` | Generic invalid-login response |

All initial synthetic passwords use the generated seed password. Three active rooms span university-wide ownership and two departments; a fourth room is inactive. Rooms need one approval by default. Room 201 is the explicitly configured two-stage classroom on campus `campus-demo-west`. The seed never changes existing rooms, so after upgrading an older database every room stays at one stage with no campus. Run `docker compose down --volumes` (disposable data only) to get the two-stage fixture. Every permitted role sees active catalogue rooms, while M1 separately enforces booking eligibility.

```powershell
docker compose ps
docker compose logs --tail 30 d
docker compose down
```

`down` preserves the database volume. To deliberately reset **disposable local data**, run `docker compose down --volumes` and then start again. That deletes this Compose project's database data; never use it on data to preserve. Changing `.env` passwords does not update an existing PostgreSQL volume: rotate credentials deliberately or reset disposable data.

### Windows startup troubleshooting

- If Docker reports that `dockerDesktopLinuxEngine` cannot be found, start Docker Desktop, wait for the engine to finish starting, and make sure it is using Linux containers.
- If the migration fails with `password authentication failed for user "d_owner"`, the existing database volume was initialized with a different password than the current `.env`. If the local database contains only disposable demo data, run `docker compose down --volumes` from `Project/`, then repeat `docker compose up --build -d`. This deletes the local database; keep the volume if its data must be preserved.
- If PostgreSQL reports that `/docker-entrypoint-initdb.d/10-d.sh` cannot execute, update the checkout so `.gitattributes` is applied. Shell scripts must use LF line endings in Linux containers. If the checkout still has CRLF for `Project/d-shared/scripts/bootstrap.sh`, and you have no local edits to that file, run `git checkout -- Project/d-shared/scripts/bootstrap.sh` from the repository root to restore it from Git, then repeat the startup steps. If the failed first start partially initialized the database, reset only disposable local data as described above.

## Automated checks and native development

Verified: Python **3.13.18**, uv **0.13.7**, PostgreSQL **17.11**, and the committed lockfile. Your existing Python 3.12/Whisper/PyTorch environment can stay unchanged. The EIE-60 version list was a proposal; this interpreter and the container images are independently pinned.

After generating `Project/.env` and running `docker compose up -d db` from `Project/`, run from `Project/d-shared/`:

```powershell
uv sync --locked
uv run playwright install chromium
uv run ruff check .
uv run ruff format --check .
uv run pytest -q
uv run python -m scripts.export_contract --check
uv pip check
```

Set `PLAYWRIGHT_SKIP_BROWSER_GC=1` before installing browsers to retain other Playwright versions' caches. Linux browser setup additionally needs `uv run playwright install --with-deps chromium`.

Tests create a uniquely named disposable PostgreSQL database, migrate it and remove it afterwards. They do not truncate the normal campus database. They use restricted application credentials and fail rather than replacing PostgreSQL with SQLite or skipping database checks. Credentials come from `Project/.env` or matching environment variables. `TEST_DB_HOST`/`TEST_DB_PORT` override `127.0.0.1:55432`. Do not point tests at production infrastructure.

For native serving, stop the containerized D service to free port 8000, keep PostgreSQL running, and run from `Project/d-shared/`:

```powershell
uv run alembic upgrade head
uv run python -m seeds.demo
uv run uvicorn app.main:application --host 127.0.0.1 --port 8000 --no-proxy-headers
```

`D_DATABASE_URL` is the restricted application connection; `D_MIGRATION_DATABASE_URL` is the schema-owner connection. Native defaults derive them from `Project/.env`. Custom published database ports require `D_DB_PORT` for native serving and `TEST_DB_PORT` for tests. Executable commands above were verified locally; GitHub Actions is a separate run.

## Contracts and limits

The authenticated teacher page at `/classrooms` and approver page at
`/classrooms/approvals` use this relay. Compose builds D with the M2 browser assets
as the `classroom_assets` named build context. The page requires a running M2
service. For a direct D container build from `Project/`, use
`docker build --build-context classroom_assets=./m2-classrooms ./d-shared`.

The browser reaches M2 through D's same-origin relay at `/api/v1/classrooms/applications...`. Set `D_M2_BASE_URL` (default `http://127.0.0.1:8003`; Compose uses `http://m2:8003`). M2 calls the [room approval endpoints](../contracts/d-m2-approval-api.md) with `X-Service-Token`. D reads the secret from `D_M2_SERVICE_TOKEN`; Compose passes `M2_D_SERVICE_TOKEN` from `Project/.env`. Rerun `init_local.py` to add the key to an existing file. See [API contract](../contracts/d-api.md), [generated OpenAPI](../contracts/d-openapi.json), [requirements](../../Notes/requirements/d-login-room-listing.md) and [verification](../../Notes/evidence/eie-65-login-room-listing.md). After API changes run `uv run python -m scripts.export_contract`; its check detects stale exports. Consumers use HTTP and opaque IDs, not D implementation imports or database queries. Javid's consumer review and a teammate's independent setup trial remain human handoffs.

Sessions have seven-day absolute expiry (`D_SESSION_SECONDS`). Current permissions and account status are checked on protected requests. The login throttle defaults to five attempts per client-IP/identifier and 30 per IP in a fixed 60-second window (`D_LOGIN_LIMIT`, `D_IP_LOGIN_LIMIT`, `D_LOGIN_WINDOW_SECONDS`). All attempts count. Temporary-password accounts cannot list rooms; their recovery UI is deferred.

Secure-cookie enforcement is mandatory outside `D_ENVIRONMENT=local`. Configure the exact HTTPS `D_ORIGIN` and `D_SECURE_COOKIES=true` before non-local use. This Compose file is local development, not a production deployment. Trusted proxies/service authentication still need review.

Expired sessions, attempt buckets and audit rows currently remain stored; cleanup/retention and full administrative audit/revocation workflows are later work. CI is prepared in `.github/workflows/d-shared.yml`; no GitHub Actions pass is claimed. Publishing workflow files needs GitHub workflow permission.

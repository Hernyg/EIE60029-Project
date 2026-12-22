# M2 verification

From `Project/m2-classrooms` with Python 3.13 and uv:

```sh
uv sync --locked --python 3.13
uv run ruff check .
uv run ruff format --check .
uv run pytest -q
node --test tests/room-picker.test.mjs tests/classroom-applications.test.mjs tests/approver-dashboard.test.mjs
```

The synthetic browser regression uses the existing Playwright dependency from D's
locked development environment. It starts an ephemeral local preview server and
uses no campus credentials or live reservations. From `Project/d-shared`, run:

```sh
uv run --locked pytest -q ../m2-classrooms/tests/test_browser_validation.py
```

If Chrome is installed but Playwright's bundled Chromium is unavailable, set
`M2_PLAYWRIGHT_CHANNEL=chrome` for this command. The M2-only Python environment
skips this optional browser test when Playwright is not installed.

The default Python run includes the existing application-service tests. To include the
FastAPI and PostgreSQL workflow checks, use a disposable M2 database. Those tests truncate
the M2 tables during setup, so point them at a separate test database before running:

```sh
export M2_TEST_DATABASE_URL='postgresql+psycopg://m2:m2-local@127.0.0.1:55433/m2'
M2_DATABASE_URL="$M2_TEST_DATABASE_URL" uv run alembic upgrade head
M2_DATABASE_URL="$M2_TEST_DATABASE_URL" uv run alembic check
uv run pytest -q
```

The workflow tests use real PostgreSQL with HTTP test doubles for D and M1, including
lost responses and retries, expiry, rejection, two-stage approval and authorization failures.
The repair coordination checks also require revision 0003 and use an injected test-only
authorization verifier. They verify durable pending recovery and source-specific release;
they do not establish live M3-to-M2 acceptance or final owner approval of the
coordination contract.

The optional live contract check sends real HTTP requests to seeded D and M1 instances.
Use isolated instances containing only synthetic data. The test creates a real seat booking,
M2 application, and temporary repair restriction in those instances. Alongside
`M2_TEST_DATABASE_URL`, export:

- `M2_TEST_D_URL` and `M2_TEST_M1_URL` with the producer base URLs.
- `M2_TEST_D_SEED_PASSWORD` with the disposable D seed password.
- `M2_TEST_M1_TOKEN` with M1's M2 service token and `M2_TEST_M3_TOKEN` with M1's
  M3 service token. The latter simulates a repair restriction through M1's public API.

Then run `uv run pytest -q tests/test_live_services.py`. This verifies actual D session and
catalogue responses, M1 conflicts with an existing seat booking, final room restriction,
and release while M3 protection remains active. The test-only policy grants access to
specific synthetic D user and room IDs. The merged D approval-policy service and
M3 classroom cancellation workflow are covered by separate isolated checks below. See the
[project integration guide](../../tests/README.md) for the live M2-to-M1 write-back
and optional M2–M3 cancellation commands.

For evidence tied to the merged revision, [Campus delivery run 49789988946](https://github.com/Hernyg/EIE60029-Project/actions/runs/49789988946)
reported 95 M2 Python tests passing with 1 skipped, 22 M2 JavaScript tests passing,
18 cross-module tests passing with 1 skipped, and a separate live M2-to-M1
write-back test passing on `b4f8803`. These are CI results, not locally executed
checks or production acceptance.

On 16 December 2026, an isolated macOS verification of the same application-code
revision used Docker Desktop, Python 3.13.18, locked uv dependencies, a separate
Compose project and synthetic credentials. Ruff lint and format checks passed;
a fresh M2 PostgreSQL migration and `alembic check` passed; M2 Python reported
95 passed/1 skipped, and the optional live D/M1 test passed separately. The live
M2-to-M1 suite passed 2 tests, the authenticated D–M2 browser suite passed 2,
and the M3-to-M2 repair-start browser suite passed 1 with repair cancellation
enabled only in that disposable stack. This verifies a technical flow, not owner
approval of the final repair contract or the production calendar. No existing
database or `Project/.env` was used for these checks.

The EIE-71 edit-event audit change adds revision 0006. In a separate disposable
PostgreSQL environment, behavior-first edit-event regressions failed before the
change because `field_changes` was absent, then passed after the migration and
transactional write. A fresh upgrade and `alembic check`, Ruff lint and format,
and the full M2 Python suite passed (104 passed, 1 skipped). The existing M2
frontend suite passed 22 tests. Fresh isolated HTTP checks passed 2 M2-to-M1
tests, 2 authenticated D–M2 browser tests and 1 M3-to-M2 repair-start browser
test with the repair option enabled only in the disposable stack. Prior CI
counts above apply to `b4f8803`; these local results include the uncommitted
audit change and are not production acceptance.

A separate 0005-to-0006 upgrade check seeded 2 synthetic applications and 3
historical events at revision 0005. The upgrade preserved every original row,
application version and event value; historical `field_changes` were NULL. A
subsequent edit recorded the correct old/new purpose and version, and
`alembic check` found no drift. A focused regression also forced event INSERT
to fail after observing the updated application row inside the transaction;
the application value, version and event list all rolled back. These checks
used only disposable PostgreSQL databases. Retention and any wider visibility
of previous purpose text remain pending affected-owner approval.
As a fault-injection check, a disposable code copy deliberately committed the
application UPDATE before the event failure; the rollback regression failed on
the persisted purpose. The unchanged source passed again afterward.

macOS Compose reproduction: `git ls-tree HEAD Project/d-shared/scripts/bootstrap.sh`
reports mode `100644`. Compose bind-mounts that script at
`/docker-entrypoint-initdb.d/10-d.sh`; on a fresh PostgreSQL volume, startup
exited 126 with `/bin/sh: bad interpreter: Permission denied`. Setting mode
`100755` only in the disposable source copy allowed startup. Herman owns the
shared fix: review and commit the executable bit in Git, then verify fresh
Compose startup on macOS. Do not apply a user's existing stash for this check.

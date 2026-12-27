# EIE-87 — technician room labels

## Scope and behavior

D's browser repair bridge now adds only `room.name` and `room.building` to successful M3 ticket list and detail reads. It uses D's room records after M3 has returned the authorized tickets. The browser renders these labels for technicians and retains its existing catalogue labels for reporters. Technicians still have no `catalogue.room.read` permission. M3's API and storage are unchanged.

## Verification, 27 December 2026

- Red: Ran the new technician list/detail assertion against a temporary copy of the pre-fix D `app/main.py` from `HEAD`, with isolated PostgreSQL. It failed at `ticket["room"]` with `KeyError: 'room'` (1 failed, 6 deselected). The temporary baseline did not change the working tree.
- Green: Final `uv run --locked pytest -q --tb=short tests/test_repairs_room_labels.py` passed (8 tests), including a real Chromium list/detail check against D and a stand-in M3 over HTTP. The focused set covers unrelated-ticket and catalogue denial, confirms denied M3 responses trigger no room query, and checks inactive and missing rooms, database failure, and unchanged repair POST forwarding.
- Final `uv run --locked ruff check .` and `uv run --locked ruff format --check .` passed (43 files formatted).
- `repairs.js` parsed successfully with Chromium's `new Function(source)` syntax check.
- Initial full D suite: 129 passed, 4 failed because the Playwright browser executable was absent. After installing Chromium into temporary storage and adding the focused browser test, final `uv run --locked pytest -q --tb=short` passed (134 tests).
- `uv run --locked python -m scripts.export_contract --check` passed; the generated public D OpenAPI contract is unchanged.
- `git diff --check` passed after the final test change.
- Local Compose cross-module verification was attempted with `docker compose up --build -d --wait`. It stalled while fetching the pinned Python base image and was interrupted. No live D/M3 acceptance test was run and no deployed service was contacted.

## Human review follow-up

The EIE-87 follow-up added two negative assertions without changing production code. In Chromium, the technician repairs page now records network requests after login and asserts that list and detail loading make no `GET /api/v1/rooms` request. The repair POST test records the stand-in M3 call, verifies that its response passes through unchanged, and asserts that the new D room metadata query is not run.

Checks use the installed project `uv` at `/private/tmp/eie87-tools/bin/uv`, with `UV_CACHE_DIR=/private/tmp/eie87-uv-cache` and `UV_PYTHON_INSTALL_DIR=/private/tmp/eie87-uv-python`. Browser tests additionally set `PLAYWRIGHT_BROWSERS_PATH=/private/tmp/eie87-playwright`. All `uv` commands below run from `Project/d-shared/` against the isolated local PostgreSQL test database:

| Command | Result |
| --- | --- |
| `uv run --locked pytest -q --tb=short tests/test_repairs_room_labels.py` | 8 passed |
| `uv run --locked pytest -q --tb=short` | 134 passed |
| `uv run --locked ruff check .` | All checks passed |
| `uv run --locked ruff format --check .` | 43 files already formatted |
| `uv run --locked python -m scripts.export_contract --check` | Public contract matches the service |
| `git diff --check` | Passed |

## Remaining verification

The D/M3 real-service Compose acceptance test and deployed manual check remain open. Herman (D owner) and Ayman (M3 consumer) should review the bridge response addition and confirm the privacy boundary. Browser and bridge tests use isolated synthetic data; the fake M3 proves the HTTP bridge behavior but does not establish real-service M3 authorization.

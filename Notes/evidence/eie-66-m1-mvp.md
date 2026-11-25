# EIE-66 — M1 MVP verification

**Status:** 9 November 2026. Candidate implementation on `feature/EIE-66-m1-mvp` (from `development`); uncommitted, not yet accepted by Javid or reviewed.

## Environment

Docker could not run on the development machine (hardware virtualization disabled, so no WSL2). Checks ran against PostgreSQL **17.11** native Windows binaries on `127.0.0.1:55432`, provisioned with the same `provision.sql` files Compose mounts, and D/M1/M3 served natively with uvicorn on ports 8000/8001/8002. **Compose startup itself (`docker compose up`) has not been run**; only `docker compose config --quiet` was checked (9 services).

## Results

| Check | Result |
| --- | --- |
| M1 `ruff check`, `ruff format --check` | Passed |
| M1 `pytest` (rules, bookings, restrictions C1–C10/C12, concurrency A5/C11, database) | **69 passed** |
| Live `Project/tests/test_d_m3.py` + `test_m3_m1.py` against running D/M1/M3 | **6 passed** (includes the M3 → M1 network write-back and `m1_app` database isolation) |
| D `pytest` excluding Playwright browser tests | 40 passed (browser tests not run: Chromium not installed) |
| M3 `pytest` | 35 passed (unchanged code; regression check) |

First full run: 15 concurrency failures, all from a test-helper bug (sorting mixed `int`/`str` result codes). The service outcomes were already correct; the helper was fixed.

## Deliberate-defect checks

Each defect was injected temporarily, the targeted tests run, and the file restored; the full suite passed afterwards (69).

| Injected defect | Targeted tests |
| --- | --- |
| Release releases every restriction on the room, not one record | C8, C10 failed |
| Skip conflict-token recheck for `cancel` | C7 failed |
| Ignore tombstones on create | C5 failed |
| Remove the per-user advisory lock | A5 active-limit test failed (5/5 rounds) |
| Closed instead of half-open overlap | Back-to-back test failed |
| Skip department eligibility | Department test failed |

**Finding:** the first A5 active-limit test (two threads) still *passed* with the per-user lock removed: the race window was too narrow to expose it. A probe with a widened window showed 8 of 8 simultaneous requests succeeding without the lock (1 of 8 with it). The test now pauses 0.2 s after the real limit check and races 8 requests; it fails without the lock. Record for the AI-verification reflection: a plausible-looking concurrency test proved nothing until checked by mutation.

## Seat-booking page (16 November 2026)

Branch `feature/EIE-66-m1-frontend` from `main`. D serves `/bookings` and relays `/api/v1/reservations/...` to M1, like `/repairs` for M3. The Windows machine now blocks venv launchers and some compiled extensions (Application Control). Checks ran with the base Python 3.13 interpreter, pure-Python psycopg (PostgreSQL 17.11's libpq) and SQLAlchemy's pure-Python modules. Project code and lock files are unchanged.

| Check | Result |
| --- | --- |
| D `pytest` excluding Playwright (`test_bookings_page.py` added) | **48 passed** |
| M1 `pytest` | 69 passed |
| Live `test_d_m1.py`, `test_d_m3.py`, `test_m3_m1.py` | **7 passed** |
| `ruff check`, `ruff format --check` (D and `Project/tests`) | Passed |
| Scripted Edge run of the page (book, overlap error, other-department room, two-step cancel, dispatcher notice, 420 px width) | Behaved as intended; only expected 401/409 responses |
| Deliberate defect: remove `csrf_guard` from the relay | `test_relay_posts_need_csrf_and_same_origin` failed; restored, 48 passed |

D's Playwright tests (`test_browser.py`) were not run. `docker compose up` remains unrun.

## Process note

Tests were written alongside the implementation in one AI-assisted session, not strictly test-first; the red/green evidence above comes from the deliberate-defect checks.

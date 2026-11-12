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

## Process note

Tests were written alongside the implementation in one AI-assisted session, not strictly test-first; the red/green evidence above comes from the deliberate-defect checks.

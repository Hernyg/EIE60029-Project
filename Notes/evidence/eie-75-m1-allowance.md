# EIE-75 — M1 480-minute rolling allowance (M1-R12)

- **Status:** candidate, 16 December 2026. Not yet committed; Javid reviews it before committing.
- **Branch:** `feature/EIE-75-m1-allowance`, stacked on `feature/EIE-73-m1-bans` (which is stacked on EIE-72, PR 19).
- **Requirement:** `Notes/requirements/m1-seat-booking.md`, M1-R12 and examples A1–A6. The rule is Javid's proposal, pending team review.

## What changed

- `app/rules.py`: pure functions for the allowance.
  - `charged_interval` follows the M1-R12 charging table.
  - `busiest_window` finds the earliest 24-hour window with the most charged time. It checks only the windows where the total can change, as the requirement's implementation note says.
  - `round_up_to_minute` moved here from `attendance.py`, so checkout and the allowance round the same way.
- `app/bookings.py`: `check_allowance` runs after `ACTIVE_BOOKING_LIMIT` and before the seat checks, under the existing per-student lock. It refuses with `409 ALLOWANCE_EXCEEDED` (`window_starts_at`, `minutes_in_window`, `limit_minutes`).
- `app/settings.py`: `allowance_minutes` (480) and `allowance_window_hours` (24).
- D `bookings.js`: a message for `ALLOWANCE_EXCEEDED`.
- Contract (`Project/contracts/m1-api.md`), the M1 README and the requirement's verification notes are updated.
- No migration: the charge is computed from the stored booking fields (status, times, `ended_at`, `cancelled_at`, `cancel_reason`).

## Tests

`tests/test_allowance.py` has 24 tests, built only through M1's HTTP API with a controllable clock and real PostgreSQL. History is created the real way: book, check in with the room code, and let the sweep complete the booking.

| Example | Tests |
| --- | --- |
| A1 | Two 4-hour bookings, then the active-booking limit |
| A2 | The 540- and 495-minute refusals, with the window D 10:00 as stated; exactly 480 allowed; old hours ageing out on D+2 |
| A3 | Early checkout returns 120 minutes; a repeat checkout refunds nothing; the "instead" row (540); checkout at 10:07:20 charged to 10:08 (488) |
| A4 | No allowance returns at 16:00 (window D−1 17:00, 540); 07:45 refused (495); 08:00–09:00, 08:00–12:00 and 09:00–10:00 the next day allowed |
| A5 | Two simultaneous requests from one student: exactly one succeeds, 5 rounds. The other A5 rows (two students, one seat; idempotent retry) were already covered by the EIE-66 tests |
| A6 | Cancelling before the start is free; cancelling at 14:05 charges 5 minutes with no violation; a no-show charges 15 minutes even before the sweep records it; a repair cancellation is free |
| Beyond A1–A6 | A restriction ending a checked-in booking charges like a checkout (rounded up); other students are unaffected; the allowance is checked before the seat |

Before the code existed, the tests that expect a refusal failed, because M1 accepted those bookings. The tests that expect success passed then too; they guard against the rule being too strict.

## Deliberate-defect checks

`eie-dev-tools/mutate_allowance.py`: each defect injected alone, the allowance tests run, and the files restored and checksummed.

| Injected defect (from the requirement's verification plan) | Result |
| --- | --- |
| Closed instead of half-open windows | 5 failed, including the A4 08:00 rows and the A2 boundaries |
| Counting only the 24 hours before the request (the rejected alternative) | 16 failed, including the A2 rows |
| No per-student lock | A5 failed in 4 of 5 rounds |

A first attempt at the second defect, which looked only at windows touching the request time, was not caught. This is not a gap. A student holds at most 2 active bookings, so a window over 480 minutes must contain past (charged) time, and such a window always touches "now".

## Checks run

| Check | Result |
| --- | --- |
| M1 `pytest` | **124 passed** (24 new) |
| D `pytest`, including the browser tests in Edge | **104 passed** |
| `ruff check` / `ruff format --check` (M1, D, `Project/tests`) | Passed |
| Docker Compose rebuilt with this branch; all services healthy; no errors in the m1 logs | Passed |
| Live D/M1/M3 tests on Compose | **11 passed** |

## Limitations

- The live tests don't exercise the allowance; it is proven by the M1 tests against real PostgreSQL.
- Teacher exemptions (P-05) are undecided, so the allowance applies to everyone.
- Students can't yet see their remaining allowance. Adding it to `GET /me/standing` would be a natural next step (P-13).
- This work was done by an AI coding agent and checked as above.

## Update after merging main through EIE-73 (16 Dec, evening)

Main gained PR 19 (EIE-72) and PR 24 (M1 booking operations). Two documentation conflicts were resolved: the README keeps our M1-R06 row and Herman's M1-R07 row, and the contract drops the "Not yet" line, because reminders are now delivered. Herman's rebooking route calls `Bookings.create`, so bans and the allowance apply to rebookings too.

| Check | Result |
| --- | --- |
| M1 `pytest` | **136 passed**, 1 skipped (Herman's live notification test needs a D capture environment) |
| D `pytest`, including browser tests in Edge | **116 passed** |
| `ruff check` / `ruff format --check` | Passed |
| Docker Compose rebuilt (`init_local.py` added `M1_D_SERVICE_TOKEN` and `M3_D_SERVICE_TOKEN`); M1 database at `m1_0004`; all services healthy; no errors in the m1 logs | Passed |
| Live tests on Compose (`Project/tests`, now 14) | **14 passed**. One first failed with `429` from D's login rate limit and passed when rerun a minute later |

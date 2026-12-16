# EIE-72 — M1 check-in, checkout and no-shows: verification

**Status:** 7 December 2026. Candidate on `feature/EIE-72-m1-attendance` (from `main` at `2677034`). Not yet reviewed. Requirements: M1-R05, M1-R06, M1-R07, with timings from proposals P-06 and P-08. The room-code design (P-07) is a proposal pending Herman.

## What was built

- `POST /bookings/{id}/check-in` with the room's code of the day. Check-in is open from T−10 until T+15 (exclusive), and repeating it is safe.
- `POST /bookings/{id}/checkout`. It rounds up to the minute, never goes past the booking's end, frees the seat and is safe to repeat.
- A sweep that runs every `M1_SWEEP_SECONDS`, plus `POST /maintenance/sweep` for administrators.
  - It marks no-shows at T+15: status `no_show`, one `m1.violations` row and a `booking_no_show` outbox entry.
  - It completes checked-in bookings at their end.
- Room codes derived with an HMAC from `M1_CHECK_IN_SECRET`, per room per Shanghai day. Administrators can read them, and an empty secret fails closed.
- Migration `m1_0002` adds the `no_show` status, `checked_in_at` and the violations table.
- D's relay forwards check-in, checkout and the room-code view.
- On the `/bookings` page, students get a check-in field and a checkout button; administrators get a panel with today's codes.
- Compose and `init_local.py` provide the secret and a 60-second sweep.

## Test-first evidence

The 12 new tests in `tests/test_attendance.py` were written before the implementation, and all 12 failed. After the implementation, 4 still failed, and the cause was in the tests: they compared timestamps as strings, and PostgreSQL answered in `+08:00`. This is the same mistake found in an M3 test on 30 November. The tests now compare parsed instants.

## Results

| Check | Result |
| --- | --- |
| M1 `pytest` (real PostgreSQL, controllable clock) | **81 passed**; also 81 with `PGTZ=UTC` |
| D `pytest`, including the browser tests in Edge and the new relay test | **56 passed** |
| `ruff check` / `ruff format --check` (M1, D, `Project/tests`) | Passed |
| Docker Compose: `migrate-m1` upgraded an existing `campus_m1` to `m1_0002`; all services healthy | Passed |
| Live D/M1/M3 tests on Compose, including the new `test_attendance_calls_reach_m1_through_d` | **11 passed** |
| M1 container logs after the sweep ran | No errors |

## Deliberate-defect checks

Each defect was injected on its own, the attendance tests were run, and the file was restored byte for byte (`eie-dev-tools/mutate_attendance.ps1`).

| Injected defect | Failing tests |
| --- | --- |
| Accept any room code | Opening window/code test; daily code test |
| Check-in still open at exactly T+15 | `test_check_in_closes_at_fifteen_minutes_past_start` |
| Room code ignores the date | `test_room_code_changes_daily_and_differs_by_room` |
| No-show marked one minute late (`<` instead of `<=`) | `test_no_show_at_fifteen_minutes_...` |

## Update after merging main again (16 Dec)

Main gained PRs 17 and 20–23 (M2 MVP, D approval policy, login race fix, M3 classroom client, M2 formatting). Herman resolved the two env-key conflicts in `e661160` (`.env.example` and `init_local.py` now list both `M1_CHECK_IN_SECRET` and `M2_D_SERVICE_TOKEN`), and `main` then merged cleanly.

Answering Natália's consumer review on Linear:
- The sweep now also runs at start-up, so after an M1 outage overdue no-shows are settled at once instead of one interval later. Test: `test_the_sweep_catches_up_as_soon_as_m1_starts` (failed before the change).
- `test_attendance_never_changes_a_classroom_hold`: a no-show and a completion next to an `M2_APPROVAL` hold leave the hold exactly as it was, and the room stays blocked.

| Check | Result |
| --- | --- |
| M1 `pytest` | **84 passed** |
| D `pytest`, including Herman's new approval tests and the browser tests | **100 passed** |
| `ruff check` / `ruff format --check` (M1, D, M2, `Project/tests`) | Passed |

## Fixes for Herman's review of PR 19 (requested changes, 9 Dec; fixed 16 Dec)

P-07 was accepted for the MVP on condition of attempt limiting (item 1).

| Review item | Change | Tests (each failed before the change) |
| --- | --- | --- |
| 1. Wrong codes not limited | New migration `m1_0003` adds `bookings.check_in_failures`. Each wrong code is counted and committed; after 5 (`M1_CHECK_IN_MAX_FAILURES`) check-in is refused with `429 CHECK_IN_LOCKED`, even with the right code. The `422` gives `attempts_left`. | `test_five_wrong_codes_lock_check_in_for_that_booking`; `test_wrong_codes_below_the_limit_do_not_block_the_right_one` |
| 2. A restriction could overwrite a simultaneous check-in or no-show | `Restrictions.create` locks the clashing rows (`FOR UPDATE`) after the room lock, and both its updates check the status they read (`CONFLICTS_CHANGED` if not). | `test_a_restriction_never_overwrites_a_simultaneous_check_in` (reproduced Herman's case A: the student was cancelled); `test_a_restriction_never_overwrites_a_simultaneous_no_show` (case B) |
| 3. Overdue bookings counted as live until the sweep | One rule, `store.LIVE`: from T+15 an unchecked booking no longer counts in search, previews or the active-booking limit. Booking a seat or placing a restriction first records the room's overdue no-shows (`settle_no_shows`) under the room lock, so the seat-overlap constraint is satisfied and a `cancel` restriction cannot erase a no-show. The sweep now works room by room under the same lock, and it also runs at start-up. | `test_an_overdue_booking_stops_counting_at_t15_before_any_sweep`; `test_a_cancelling_approval_records_the_no_show_instead_of_erasing_it`; `test_the_sweep_catches_up_as_soon_as_m1_starts` |
| 4. M1's 503 became D's generic outage | D's reservations relay passes module 503 error envelopes through (`module_errors=True`, the mechanism Herman added for M2). | `test_relay_passes_m1_check_in_unavailable_through` |
| 5. An empty key in `.env` was never filled | `init_local.py` fills empty values of known keys in place, keeping the line ending and `export` form; a rerun is byte-for-byte unchanged. | `test_init_local.py` (2 tests) |
| Nit: D protections tested for check-in only | Checkout and check-in: no session, a Bearer header, no CSRF token and a foreign Origin are all refused, and nothing reaches M1. | `test_attendance_posts_are_refused_without_csrf_session_or_with_a_bearer` (passed on first run: documents existing behaviour) |
| Nit: checkout body through D | Contract notes that D's relay needs `{}`. | Inspection |
| Nit: code changes at midnight mid-window | Check-in accepts the code from when the window opened as well as the current one. | `test_the_code_posted_before_midnight_still_works_just_after` |

Deliberate-defect checks (`eie-dev-tools/mutate_review.py`, each injected alone, files restored and checksummed):

| Injected defect | Caught by |
| --- | --- |
| No failure limit | `test_five_wrong_codes_lock_check_in_for_that_booking` |
| Overdue bookings still live | `test_an_overdue_booking_stops_counting_...`, `test_a_cancelling_approval_records_...` |
| Restriction does not record overdue no-shows first | `test_a_cancelling_approval_records_...` |
| The original restriction code (no row lock, unconditional updates) | `test_a_restriction_never_overwrites_a_simultaneous_check_in` |

The no-show race test does not depend on the row lock alone: recording the room's no-shows first already removes that booking from the conflict set. The check-in race test is the one that guards the lock.

| Check (16 Dec, after the fixes) | Result |
| --- | --- |
| M1 `pytest` | **91 passed** |
| D `pytest`, including browser tests in Edge | **104 passed** |
| `ruff check` / `ruff format` (M1, D) | Passed |
| Docker Compose: M1 database moved from `m1_0002` to the new `m1_0003`; all services healthy; no errors in the m1 logs | Passed |
| Live D/M1/M3 tests on Compose | **11 passed** |

## Limitations

- The live test checks routing and permissions, not timing. A real check-in through the browser needs a booking that starts within 10 minutes during opening hours, and the timing rules are covered by the controllable-clock tests.
- There is no automated test of check-in and the sweep racing each other. Both use a row lock and a conditional `UPDATE ... WHERE status = 'upcoming'`, so only one can win, but this is not proven by a test.
- Reminders, bans (M1-R11) and the 480-minute allowance (M1-R12) remain later work.
- This work was done by an AI coding agent and checked as above. Javid reviews it before committing.

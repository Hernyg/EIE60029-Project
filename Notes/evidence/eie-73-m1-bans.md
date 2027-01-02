# EIE-73 — M1 escalating booking bans: verification

**Status:** 7 December 2026. Candidate on `feature/EIE-73-m1-bans`, built on `feature/EIE-72-m1-attendance` (EIE-72 isn't merged yet). Not yet reviewed. Requirement: M1-R11 (requested policy), plus P-13 for what students can see.

## What was built

- Migration `m1_0004` (first written as `m1_0003`; renumbered on 16 Dec after EIE-72 gained its own `m1_0003`) adds `m1.bans`, at most one ban per triggering mark, and `violations.ban_checked`.
- The sweep checks each new mark in its own transaction, under the student's lock. It counts marks in the rolling 30 days up to the mark: 3, 6 and 9 marks give bans of 7, 14 and 30 days, and every further 3 gives another 30 days. Each ban queues a `booking_ban` notification.
  - **Why the separate transaction:** checking in the no-show transaction could deadlock with the same student re-booking that seat.
  - **Why it's crash-safe:** the check works from `ban_checked`, so a crash between the two steps only delays the ban to the next sweep.
- `POST /bookings` refuses a banned student with `403 BOOKING_BANNED`, before any other rule. A retry of a booking made before the ban still returns that booking, and existing bookings are kept.
- `GET /me/standing` returns the student's marks in the window and any active ban. D relays it.
- The `/bookings` page shows a warning when a student has marks, and a red banner with the end date while a ban is active, which also disables the search button.

## Test-first evidence

The 9 tests in `tests/test_bans.py` were written before the implementation, and all 9 failed. Their no-shows are produced the real way: book, don't check in, run the sweep.

While writing the tests, a planned "a ban during another ban starts when the first ends" rule turned out to be unreachable. A banned student can't book, and the 2-active-booking limit caps what they can hold from before the ban. The rule was dropped rather than shipped untested.

## Results

| Check | Result |
| --- | --- |
| M1 `pytest` | **91 passed** (82 plus 9 new); also 91 with `PGTZ=UTC` |
| `ruff check` / `ruff format --check` (M1, D, `Project/tests`) | Passed |
| D `pytest`, including Edge browser tests and the standing relay route | **56 passed** |
| Docker Compose: `migrate-m1` upgraded the existing `campus_m1` to the bans revision (then numbered `m1_0003`); all services healthy | Passed |
| Live D/M1/M3 tests on Compose | **11 passed** |
| Banner render check in Edge (`eie-dev-tools/ui_bans.py`): the browser's `/me/standing` call answered with sample "2 marks" and "banned" payloads | Warning and banned states shown correctly; search disabled while banned; no page errors |

The banner check substitutes the standing response inside the browser, because a real ban needs three real no-shows hours apart. The server-side rules are proven by the M1 tests above.

## Deliberate-defect checks (`eie-dev-tools/mutate_bans.ps1`)

| Injected defect | Failing tests |
| --- | --- |
| Count marks without the 30-day window | `test_marks_older_than_thirty_days_do_not_count` |
| Don't enforce the ban on booking | 3 tests (third-mark ban, check order, ban expiry) |
| Ban still active at its exact end (`>=`) | Ban-expiry test; escalation test |

Each file was restored byte for byte, and the suite passes afterwards.

## Limitations

- The behaviour past 9 marks (a further 30 days for every 3 marks) is an assumption, because M1-R11 stops at 9.
- There is no appeal or admin lifting of bans. P-13 retention and anonymisation, and the end-of-semester reset, are not implemented.
- Notifications are queued in M1's outbox; delivering them needs D.
- Done by an AI coding agent and checked as above. Javid reviews it before committing.

## Update after the PR 19 review fixes (16 Dec)

EIE-72 changed after Herman's review (`605dfcf`) and was merged into this branch.
- The bans migration is renumbered `m1_0004` and now follows EIE-72's `m1_0003` (wrong check-in code counter).
- Merge conflicts, all between the two M1 branches, were resolved by keeping both sides: the sweep's return value (now a count, plus `bans`), the settings (ban rules and the failure limit) and the contract (the Bans section kept).
- No-shows can now also be recorded when someone books a seat or places a restriction in the room. Their ban check still happens in the sweep, within `M1_SWEEP_SECONDS` (documented in the contract).

| Check | Result |
| --- | --- |
| M1 `pytest` | **100 passed** |
| D `pytest`, including browser tests in Edge | **104 passed** |
| `ruff check` / `ruff format --check` (M1, D, `Project/tests`) | Passed |
| Docker Compose: `campus_m1` upgraded from `m1_0003` to `m1_0004`; all services healthy; no errors in the m1 logs | Passed |
| Live D/M1/M3 tests on Compose | **11 passed** |

## Update after merging main with PR 19 and PR 24 (16 Dec, evening)

Herman merged PR 19 (EIE-72) and PR 24 (M1 booking operations: notification delivery to D, reminders, rebooking, catalogue revalidation, operations view). Four conflicts were resolved, keeping both sides:
- `app/main.py` wiring: D client with Herman's service token and his `Notifications`, plus our `Bans`.
- D `bookings.js` declarations: Herman's `pending` and `rebooking`, plus our `banned`. This also restores the `let pending` declaration, which an EIE-73 edit had overwritten by mistake.
- The M1 README: Herman's newer rows, with our M1-R11 row.
- The contract: our Bans section; reminders are no longer "not yet".

Herman's notification worker forwards every outbox kind to D, and D accepts any template name, so `booking_ban` notifications are delivered without further changes.

| Check | Result |
| --- | --- |
| M1 `pytest` | **112 passed**, 1 skipped (Herman's live notification test needs a D capture environment) |
| D `pytest`, including browser tests in Edge | **116 passed** |
| `ruff check` / `ruff format --check` (M1, D, `Project/tests`) | Passed |

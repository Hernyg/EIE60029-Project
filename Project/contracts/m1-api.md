# M1 reservations API: EIE-66 MVP

Implemented candidate for consumer review (Natalia for M2, Ayman for M3, Herman for D). Follows the [M1 availability contract proposal](../../Notes/decisions/m1-availability-contract-proposal.md); differences are listed at the end. Base path `/api/v1`, JSON, RFC 3339 timestamps with offset (responses in UTC). Errors use `{"error": {"code", "message", "details"}}`.

## Student and teacher endpoints

Authenticate with the D session: `Authorization: Bearer <D session token>`. M1 checks it with D `GET /auth/me` on every request. D unavailable → `503`. Only `student` and `teacher` roles may book.

| Endpoint | Purpose |
| --- | --- |
| `GET /availability?starts_at&ends_at[&room_id][&outlet_type]` | Seats with `reservable` and `reasons[]`: `{"source": "M2_APPROVAL"\|"M3_REPAIR", "record_id"}`, `M1_BOOKING`, `ROOM_CLOSED`, `SEAT_INACTIVE`, `DEPARTMENT_NOT_ALLOWED`, `DEPARTMENT_UNKNOWN`, `OUTSIDE_BOOKING_WINDOW` (start in the past or more than 72 hours ahead, the same rule create applies). Period up to 24 hours. `outlet_type`: `none`, `fixed`, `power_track` |
| `GET /rooms/{room_id}/seats` | Seats with current D labels, outlets and status, restricted to existing M1-bookable IDs |
| `POST /bookings` | Body `{seat_id, starts_at, ends_at}`. Optional `Idempotency-Key` header: same key and body → `200` with the original booking; different body → `409 IDEMPOTENCY_MISMATCH` |
| `GET /bookings[?status&limit&offset]` | Own bookings, newest first |
| `GET /bookings/{id}` | Own booking; others' bookings return `404` |
| `POST /bookings/{id}/rebook` | Body `{starts_at, ends_at}`. Book the seat from your own booking for a new period under current booking rules. Unowned and unknown bookings return `404 BOOKING_NOT_FOUND`. Returns `201` for creation or `200` for an idempotent retry using the same `Idempotency-Key`. |
| `POST /bookings/{id}/cancel` | Upcoming bookings until 15 minutes after start; repeat is a no-op `200` |

Booking errors: `422` `INVALID_DURATION`, `INVALID_START_TIME`, `OUTSIDE_BOOKING_WINDOW`, `OUTSIDE_OPENING_HOURS`; `403` `DEPARTMENT_NOT_ALLOWED`, `DEPARTMENT_UNKNOWN`, `PERMISSION_DENIED`; `404` `SEAT_NOT_FOUND`; `409` `BOOKING_OVERLAP`, `ACTIVE_BOOKING_LIMIT`, `SEAT_RESTRICTED` (details list the restrictions), `SEAT_UNAVAILABLE`, `ROOM_UNAVAILABLE`, `CANCEL_WINDOW_CLOSED`, `INVALID_STATE`.

D owns room and seat availability. Search uses the live D seat catalogue for the current M1 seat IDs and reports inactive seats as unavailable. Create and rebook verify current room and seat status shortly before inserting. A catalogue outage blocks fresh booking, and existing bookings, history, cancellations and successful idempotent replays remain valid. M1 needs `M1_D_SERVICE_TOKEN` for its internal room-seat catalogue calls. Newly registered seat IDs need a coordinated M1 migration before they can be booked.

## Reservation operations (M1-R09)

`GET /operations/rooms/{room_id}/reservations?starts_at&ends_at[&limit&offset]` requires D's explicit `reservations.operations.read` grant and a room visible in D's catalogue. Any authenticated user without the grant receives `403`. The operation lists reservations overlapping a period of at most 24 hours and returns `items`, `total`, `limit`, and `offset`. Reservation entries contain only the seat ID, start, end and status. The browser uses D's existing same-origin relay at `/api/v1/reservations/operations/rooms/{room_id}/reservations`.

## Notifications (M1-R07)

The periodic M1 sweep queues T−15 and T+10 reminders when applicable. It reuses the existing per-booking event uniqueness constraint. Bookings made within 15 minutes receive no past T−15 reminder. Obsolete reminders are retained without a delivery timestamp and excluded from forwarding. Set a matching `M1_D_SERVICE_TOKEN` on the M1 and D services to forward events to D's authenticated internal intake endpoint. The two reminder kinds carry a `valid_until` cutoff so D can suppress late delivery. M1 records the handoff after a matching durable receipt. Actual notification provider and production delivery remain separate. `M1_NOTIFICATION_POLL_SECONDS` defaults to 30; setting it to 0 disables the poller.

## Attendance (EIE-72)

Booking `status` values: `upcoming`, `checked_in`, `completed`, `cancelled`, `no_show`. Bookings also carry `checked_in_at`.

| Endpoint | Purpose |
| --- | --- |
| `POST /bookings/{id}/check-in` | Body `{code}`, the room's code of the day. Allowed from 10 minutes before the start until 15 minutes after it (exclusive). A repeat returns the original check-in unchanged |
| `POST /bookings/{id}/checkout` | Ends a checked-in booking now, rounded up to the minute (never after its end), and frees the seat. A repeat returns the same result. M1 needs no body; through D's relay, send `{}`, because the relay requires a JSON object on every POST |
| `GET /rooms/{room_id}/check-in-code` | Administrators only: `{room_id, date, code}` for today, to show in the room |
| `POST /maintenance/sweep` | Administrators only: runs the sweep now; it also runs once at start-up and then every `M1_SWEEP_SECONDS` |

- **Room code:** six digits per room per local day (Asia/Shanghai), derived from `M1_CHECK_IN_SECRET`. It changes at 00:00. A check-in window that crosses midnight accepts the code from when the window opened as well as the new day's code; otherwise the previous day's code is rejected. Without a secret, check-in returns `503 CHECK_IN_UNAVAILABLE` (fail closed), and D passes that error through to the page. P-07 is accepted for the MVP (Herman, PR 19 review): administrators read the code on `/bookings` and post it in the room. A room-display page is later work.
- **Wrong codes:** each wrong code counts against the booking. After `M1_CHECK_IN_MAX_FAILURES` (5) wrong codes, check-in for that booking is refused with `429 CHECK_IN_LOCKED`, even with the right code. The `422` response gives `attempts_left`.
- **Sweep:**
  - An `upcoming` booking not checked in by T+15 becomes `no_show`, with `ended_at` = T+15. The seat is freed, one violation is recorded (`m1.violations`), and a `booking_no_show` notification is queued.
  - A `checked_in` booking becomes `completed` at its end.
  - The sweep works from stored state, so a missed run is processed later with the original T+15. Retries add nothing. M1 runs the sweep as soon as it starts, so overdue no-shows from an outage are settled before other modules see them as conflicts.
  - Check-in and the sweep each use a conditional update, so exactly one of them wins.
  - **A missed booking stops counting at T+15 itself, not at the next sweep.** Search, the active-booking limit and conflict previews ignore it from T+15. Placing a booking or a restriction in the room first records the room's overdue no-shows, under the room lock, so a `cancel` restriction never erases a no-show.
  - Restrictions lock the clashing bookings before changing them. A check-in, checkout or no-show at the same moment either finishes first, and the restriction sees it, or waits until the restriction commits.
- **Errors:**
  - `422` `INVALID_CHECK_IN_CODE` (details: `attempts_left`); `429` `CHECK_IN_LOCKED`.
  - `409` `CHECK_IN_NOT_OPEN` (details: `opens_at`), `CHECK_IN_CLOSED`, `NOT_CHECKED_IN` (checkout before check-in), `INVALID_STATE`.
  - `403 PERMISSION_DENIED`; `404` `BOOKING_NOT_FOUND`, `ROOM_NOT_FOUND`; `503 CHECK_IN_UNAVAILABLE`.
- **Timings:** `M1_CHECK_IN_OPENS_MINUTES` (10) and `M1_NO_SHOW_AFTER_MINUTES` (15) follow proposal P-06 and are pending team agreement.

## Allowance (EIE-75, M1-R12 proposal)

A booking is accepted only if **every** 24-hour window holds at most **480 charged minutes** of the student's bookings, counting the new one. Windows are half-open, and there is no midnight reset: each charged minute counts for exactly 24 hours. The result depends on the booking's own time, not on when it is requested.

| Booking | Charged |
| --- | --- |
| Upcoming or checked in | The whole booking |
| Completed | Start to when it ended; an early checkout, or a restriction ending it, is rounded up to the minute |
| No-show (also before the sweep records it) | Start to T+15 |
| Cancelled by the student | Nothing before the start; after it, start to the cancellation, rounded up |
| Cancelled by an M2 or M3 restriction | Nothing |

- **Error:** `409 ALLOWANCE_EXCEEDED`, details `{window_starts_at, minutes_in_window, limit_minutes}`: the earliest 24-hour window with the highest total, in local time.
- **Check order:** `BOOKING_BANNED` → validation → eligibility → `BOOKING_OVERLAP` → `ACTIVE_BOOKING_LIMIT` → `ALLOWANCE_EXCEEDED` → `SEAT_RESTRICTED` → `SEAT_UNAVAILABLE`.
- **Concurrency:** checked under the per-student lock, so simultaneous requests can't exceed it together.
- **Settings:** `M1_ALLOWANCE_MINUTES` (480) and `M1_ALLOWANCE_WINDOW_HOURS` (24).
- **Open:** teacher exemptions (P-05) are undecided, so the allowance applies to everyone, as the two-active-booking limit does.

## Bans (EIE-73)

Each no-show is one violation mark. When a mark is recorded, M1 counts the student's marks in the rolling 30 days up to it:

| Marks in the 30-day window | Ban on new bookings |
| --- | --- |
| 3 | 7 days (`level` 1) |
| 6 | 14 days (`level` 2) |
| 9, then every further 3 | 30 days (`level` 3 and up) |

- **Start:** a ban starts at the triggering mark's time (T+15 of that booking) and ends exactly the given number of days later (half-open). Marks older than 30 days don't count, but an expiring mark never lifts an imposed ban.
- **When:** marks are checked for bans by the sweep. A no-show recorded when someone books a seat or places a restriction in the room (see Attendance) is checked at the next sweep, within `M1_SWEEP_SECONDS`.
- **Notification:** a `booking_ban` notification is queued with the reason, the mark count and the end date.
- **Duplicates:** each ban is tied to the mark that triggered it, so sweeps that are retried, restarted or run concurrently can't add a ban or restart one.
- **Enforcement:** `POST /bookings` returns `403 BOOKING_BANNED` (details: `ends_at`, `level`) **before any other rule**, as in the M1-R12 check order. An idempotent retry of a booking made before the ban still returns that booking. Existing bookings are kept.
- **`GET /me/standing`** (student session): `{violations_in_window, ban, allowance}`, where `ban` is `null` or `{starts_at, ends_at, level, marks_in_window}`. This is P-13: students see their own marks and bans.
  - `allowance` (EIE-76) is `{used_minutes, upcoming_minutes, busiest_minutes, limit_minutes, window_hours}`. `busiest_minutes` is the most charged time in any 24-hour window that has not yet ended; this, not `used_minutes + upcoming_minutes`, is what the limit applies to.
    - `used_minutes`: charged time in the last 24 hours.
    - `upcoming_minutes`: charged time from now on.
  - Both use the M1-R12 charging rules. They are for display: the booking check stays authoritative.
- **Settings:** `M1_BAN_WINDOW_DAYS` (30) and `M1_BAN_DAYS_BY_MARKS` (`{"3":7,"6":14,"9":30}`).
- **Assumptions pending review:** repeating 30-day bans past 9 marks; bans never overlap in practice, because a banned student can't book and holds at most 2 bookings made before the ban.

## M2 and M3 endpoints

Service-to-service: `Authorization: Bearer <M2_M1_SERVICE_TOKEN | M3_M1_SERVICE_TOKEN>` and `X-Acting-User: <user ID>` on writes. Missing or unknown credential → `401`; writing another module's source → `403 SOURCE_NOT_PERMITTED`.

| Endpoint | Behaviour |
| --- | --- |
| `GET /rooms/{room_id}/conflicts?starts_at[&ends_at]` | Live bookings (`booking_id`, `seat_id`, times, `status`, `holder_role`; never user IDs), overlapping restrictions and `conflict_token` |
| `PUT /restrictions/{source}/{record_id}` | Body: `room_id`, `starts_at`, `ends_at` (required for M2, `null` = open-ended for M3), `on_booking_conflict` (`reject` default, `cancel`, `keep`), `checked_in_occupants` (`remain` default, `end`), `conflict_token` (required with `cancel`), `reason`. `201` new (with `cancelled_bookings`, each with `action` `cancelled`/`ended`); `200` identical retry |
| `DELETE /restrictions/{source}/{record_id}[?reason]` | `204` always; unknown keys leave a tombstone. Reasons: M2 `M2_REJECTED`, `M2_TIMEOUT`, `M2_WITHDRAWN`, `M2_REPAIR_CANCELLED` (M2 cancelled an approved classroom booking because of a repair); M3 `M3_ACCEPTED`, `M3_AUTO_ACCEPTED`, `M3_CANCELLED`. A reason belonging to the other source → `400 VALIDATION_ERROR` |
| `GET /restrictions/{source}/{record_id}` | Restriction with `status` (`active`/`released`) and `cancelled_bookings`, or `404 RESTRICTION_NOT_FOUND` |

`PUT` errors: `409` `ALREADY_RELEASED`, `IDEMPOTENCY_MISMATCH`, `BOOKING_CONFLICT`, `CONFLICTS_CHANGED` (details: fresh `bookings` and `conflict_token`), `ROOM_UNDER_REPAIR`, `ROOM_ALREADY_RESERVED`; `400 VALIDATION_ERROR`; `404 ROOM_NOT_FOUND`.

**Record IDs (EIE-48, confirmed by Javid 24 November 2026):**
- `record_id` is chosen by the calling module and is immutable. M2 uses one record ID per approval attempt (for example the application ID plus its version), not the bare application ID.
- A released record ID can never be reused: M1 keeps it as released, and a later `PUT` returns `409 ALREADY_RELEASED`. An edit, withdrawal and resubmission, or re-approval therefore uses a new attempt ID.
- If a `PUT` response is lost, repeat the identical `PUT` (returns `200` with the existing restriction) or read `GET /restrictions/{source}/{record_id}` before reporting approval.

## Differences from the proposal

- Room existence for restrictions is checked against M1's temporary seat table, because service calls carry no D user session.
- `notifications` is `"queued"` only when bookings were affected, otherwise `"none"`.
- Service authentication uses static shared secrets per caller; SH-03 has not agreed a mechanism.
- `D_ADMIN` source and seat-only scope are not implemented.

# M1 reservations

Owner: Javid. Task: [EIE-66](https://linear.app/eie60029-group-7/issue/EIE-66) (MVP), requirements in [EIE-51](../../Notes/requirements/m1-seat-booking.md), contract in [EIE-48](../../Notes/decisions/m1-availability-contract-proposal.md). Candidate for review on a task branch; **nothing here is accepted or approved by the team.**

Seat search and booking for students and teachers, plus the room restriction interface that M2 (classroom approvals) and M3 (repairs) call to block and release rooms. API details: [contracts/m1-api.md](../contracts/m1-api.md).

**Browser page.** Students and teachers book at `http://127.0.0.1:8000/bookings` after the shared login. Like the repairs page, it is served by D, and D relays its `/api/v1/reservations/...` calls to M1 with the user's session as a bearer credential. M1 exposes no cookies or HTML itself ([contracts/d-api.md](../contracts/d-api.md)).

## Layout

| Path | Purpose |
| --- | --- |
| `app/rules.py` | Pure booking rules: duration, quarter-hour starts, 72-hour window, opening hours, department eligibility |
| `app/bookings.py` | Search, create (with `Idempotency-Key`), list, get, cancel |
| `app/restrictions.py` | Conflict preview, create/release/status of M2/M3 restrictions (contract sections 2.1-2.4) |
| `app/store.py` | Shared queries, conflict token and PostgreSQL advisory locks |
| `app/clients.py` | HTTP client for D (`/auth/me`, `/rooms`). No other module's database or code is used |
| `migrations/` | Alembic, schema `m1` in database `campus_m1` |
| `seeds/demo.py` | Idempotent synthetic seats (temporary, see below) |
| `tests/` | Real PostgreSQL; D replaced at the HTTP transport only |

## Behaviour to know

- **Seats are a temporary M1 table.** D owns seat master data, but has no seat API yet. `m1.seats` and its seed are a stopgap agreed by Javid for the MVP (9 November 2026); replace them with D lookups through a new migration when D publishes seats. Room data (hours, ownership, department, active) already comes from D.
- **Check order** follows M1-R12: ban (`BOOKING_BANNED`) → validation (`INVALID_DURATION`, `INVALID_START_TIME`, `OUTSIDE_BOOKING_WINDOW`, `OUTSIDE_OPENING_HOURS`) → eligibility (`DEPARTMENT_NOT_ALLOWED`, `DEPARTMENT_UNKNOWN`) → `BOOKING_OVERLAP` → `ACTIVE_BOOKING_LIMIT` → `ALLOWANCE_EXCEEDED` → `SEAT_RESTRICTED` → `SEAT_UNAVAILABLE`.
- **Concurrency.** Booking creation takes a per-user then per-room advisory lock; restriction creation takes a per-key then per-room lock. A PostgreSQL exclusion constraint also prevents two live bookings on one seat for overlapping times.
- **Restrictions never overwrite seats.** Each M2/M3 record is its own row keyed by `(source_module, source_record_id)`; releasing one leaves the others effective. A release that arrives before its create leaves a tombstone, so the late create returns `409 ALREADY_RELEASED`.
- **Service credentials.** M2 and M3 present shared bearer secrets (`M1_M2_SERVICE_TOKEN`, `M1_M3_SERVICE_TOKEN`); each may write only its own source. An empty secret disables that caller. This is an MVP stand-in until SH-03 agrees service authentication.
- **Notifications** for bookings cancelled by a restriction are written to `m1.notification_outbox` in the same transaction. Delivery through D does not exist yet.
- Policy values (`M1_MAX_DURATION_HOURS=4`, `M1_BOOKING_WINDOW_HOURS=72`, `M1_MAX_ACTIVE_BOOKINGS=2`, `M1_CANCEL_GRACE_MINUTES=15`) are settings, since several are proposals.

## Run the checks

Needs PostgreSQL at `127.0.0.1:55432` (`docker compose up -d db` from `Project/`), a generated `Project/.env` (`python d-shared/scripts/init_local.py`), and uv:

```powershell
cd Project\m1-reservations
uv sync --locked
uv run ruff check .
uv run ruff format --check .
uv run pytest -q
```

The suite creates a disposable database and the `m1_owner`/`m1_app` roles if missing; it never touches `campus_m1`. Native serving: `uv run alembic upgrade head`, `uv run python -m seeds.demo`, then `uv run uvicorn app.main:create_app --factory --port 8001` with `M1_OWNER_PASSWORD`/`M1_APP_PASSWORD` set.

## Not done (tracked, not dropped)

| Requirement | Status |
| --- | --- |
| M1-R03 / M1-R12 rolling 480-minute allowance (`ALLOWANCE_EXCEEDED`) | Done (EIE-75), as proposed in M1-R12 and pending team review; teacher exemptions (P-05) still open |
| M1-R04 teacher exemptions | Open policy (P-05); teachers currently follow student limits |
| M1-R05 check-in with daily room code | Done (EIE-72). The code's format and display owner are a proposal pending Herman (P-07) |
| M1-R06 checkout | Checkout and automatic completion done (EIE-72). Early checkout returns unused allowance time (EIE-75) |
| M1-R07 reminders and no-show cancellation | Queues T−15 and T+10 reminders and records T+15 no-shows with one violation and a notification. The notification worker can forward events to D. |
| M1-R11 bans | Done (EIE-73): 3/6/9 marks in 30 days give 7/14/30-day bans, enforced first on new bookings and shown on `/bookings`. Behaviour past 9 marks is an assumption pending review |
| M1-R08 rebooking a previous seat | Own history and same-seat rebooking on D's `/bookings` page or through the M1 API. |
| M1-R09 operations views and statistics | Date and room reservation view on D's `/bookings` page with `reservations.operations.read`. P-14 utilization and rate definitions await review. |
| Seat catalogue in D and deactivation | Search uses the current D catalogue, and create and rebook revalidate it. |
| HTML screens | D's booking page supports search, booking, history, rebooking, cancellation, check-in, checkout, administrator room codes and the privileged operations view. |
| M2 integration | M2 uses the M1 restriction API for classroom approvals. |

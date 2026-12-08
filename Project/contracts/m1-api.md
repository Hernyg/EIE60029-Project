# M1 reservations API: EIE-66 MVP

Implemented candidate for consumer review (Natalia for M2, Ayman for M3, Herman for D). Follows the [M1 availability contract proposal](../../Notes/decisions/m1-availability-contract-proposal.md); differences are listed at the end. Base path `/api/v1`, JSON, RFC 3339 timestamps with offset (responses in UTC). Errors use `{"error": {"code", "message", "details"}}`.

## Student and teacher endpoints

Authenticate with the D session: `Authorization: Bearer <D session token>`. M1 checks it with D `GET /auth/me` on every request. D unavailable → `503`. Only `student` and `teacher` roles may book.

| Endpoint | Purpose |
| --- | --- |
| `GET /availability?starts_at&ends_at[&room_id][&outlet_type]` | Seats with `reservable` and `reasons[]`: `{"source": "M2_APPROVAL"\|"M3_REPAIR", "record_id"}`, `M1_BOOKING`, `ROOM_CLOSED`, `SEAT_INACTIVE`, `DEPARTMENT_NOT_ALLOWED`, `DEPARTMENT_UNKNOWN`. Period up to 24 hours. `outlet_type`: `none`, `fixed`, `power_track` |
| `GET /rooms/{room_id}/seats` | Seats of a room (temporary M1 catalogue) |
| `POST /bookings` | Body `{seat_id, starts_at, ends_at}`. Optional `Idempotency-Key` header: same key and body → `200` with the original booking; different body → `409 IDEMPOTENCY_MISMATCH` |
| `GET /bookings[?status&limit&offset]` | Own bookings, newest first |
| `GET /bookings/{id}` | Own booking; others' bookings return `404` |
| `POST /bookings/{id}/cancel` | Upcoming bookings until 15 minutes after start; repeat is a no-op `200` |

Booking errors: `422` `INVALID_DURATION`, `INVALID_START_TIME`, `OUTSIDE_BOOKING_WINDOW`, `OUTSIDE_OPENING_HOURS`; `403` `DEPARTMENT_NOT_ALLOWED`, `DEPARTMENT_UNKNOWN`, `PERMISSION_DENIED`; `404` `SEAT_NOT_FOUND`; `409` `BOOKING_OVERLAP`, `ACTIVE_BOOKING_LIMIT`, `SEAT_RESTRICTED` (details list the restrictions), `SEAT_UNAVAILABLE`, `ROOM_UNAVAILABLE`, `CANCEL_WINDOW_CLOSED`, `INVALID_STATE`.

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

# M1 availability contract proposal for M2 and M3

- **Status:** Javid's proposal for the 29 October 2026 meeting. **Not an agreed contract or implemented API.** Nothing here has been run or tested.
- **Task / owner:** [EIE-48](https://linear.app/eie60029-group-7/issue/EIE-48) / Javid (producer). Requirements: [M1-R10](../requirements/m1-seat-booking.md), [M2-R04–R06](../requirements/m2-room-booking.md), [M3-R04–R06, R08](../requirements/m3-repairs.md).
- **Reviewers needed:** Natalia (M2 consumer), Ayman (M3 consumer), Herman (D: identity, service authentication, notifications, audit). Review pending.
- **Sources:** [assignment §2 cross-module integration](../assignment/assignment-brief.en.md), [architecture proposal](architecture-proposal.md), [shared decisions SH-05](shared-decisions.md), [shared foundation proposals](shared-foundation-proposals.md). [Chinese brief](../assignment/Pj-%E4%BB%BB%E5%8A%A1%E4%B9%A6.pdf) is authoritative.

## 1. Model

M1 stores a **restriction** for each external reason a room is unavailable. A restriction never overwrites a seat flag; M1 calculates reservability from catalogue data (D), bookings and all active restrictions.

| Field | Meaning |
| --- | --- |
| `source_module` | `M2_APPROVAL` or `M3_REPAIR` (later `D_ADMIN` for administrative deactivation, if agreed) |
| `source_record_id` | M2 application ID or M3 ticket ID. With `source_module`, this is the **idempotency key**: one restriction per source record |
| `room_id` | D catalogue room ID. Scope is the whole room and all its seats (assignment flows). Seat-only scope is out of scope for now |
| `starts_at`, `ends_at` | Half-open interval `[starts_at, ends_at)`. M2 always sends both. M3 sends `ends_at: null` = until released |
| `status` | `active` or `released` (`released_at`, `release_reason` recorded) |
| `created_by` / `released_by` | Acting user ID passed by the calling module, for audit through D |

**Seat state traceability (assignment §2):** each unavailable seat/period can be explained by one or more records: `M1_BOOKING` (booking ID), `M2_APPROVAL` (application ID) or `M3_REPAIR` (ticket ID). The availability query in §2.5 returns these reasons.

**Invariant:** a seat is reservable for `[s, e)` only if the room is active and open for the whole period, no active booking overlaps it and no active restriction on its room overlaps it. Releasing one restriction removes only that record; any other overlapping restriction stays effective.

## 2. Proposed endpoints

Conventions (proposed; SH-05 still open): base path `/api/v1`, JSON, timestamps in RFC 3339 with offset; M1 stores UTC; schedule time zone `Asia/Shanghai`. Errors use the D proposal's shape `{"error": {"code", "message", "details"}}`. Calls are service-to-service with a credential agreed in SH-03; `M2_APPROVAL` may only be written by M2 and `M3_REPAIR` only by M3 (`403 SOURCE_NOT_PERMITTED`). Callers pass `X-Acting-User` for audit. Example IDs are synthetic.

### 2.1 Preview conflicts — `GET /rooms/{room_id}/conflicts?starts_at=…&ends_at=…`

Used before restricting a room. `ends_at` may be omitted for open-ended repairs. Returns current conflicts and a `conflict_token` that changes whenever the conflict set changes.

```json
{
  "room_id": "room-demo-101",
  "bookings": [
    {"booking_id": "bk-1001", "seat_id": "seat-demo-101-01", "starts_at": "2026-11-03T09:00:00+08:00",
     "ends_at": "2026-11-03T11:00:00+08:00", "status": "checked_in", "holder_role": "student"},
    {"booking_id": "bk-1002", "seat_id": "seat-demo-101-07", "starts_at": "2026-11-03T14:00:00+08:00",
     "ends_at": "2026-11-03T15:00:00+08:00", "status": "upcoming", "holder_role": "student"}
  ],
  "restrictions": [
    {"source_module": "M2_APPROVAL", "source_record_id": "app-0042",
     "starts_at": "2026-11-03T18:00:00+08:00", "ends_at": "2026-11-03T20:00:00+08:00"}
  ],
  "conflict_token": "c7f3e1"
}
```

Privacy: consumers receive booking IDs, seats, times, status and holder role, not names or student numbers. M1 notifies affected users through D, so M2/M3 do not need contact details.

### 2.2 Create restriction — `PUT /restrictions/{source_module}/{source_record_id}`

```json
{
  "room_id": "room-demo-101",
  "starts_at": "2026-11-03T10:00:00+08:00",
  "ends_at": null,
  "on_booking_conflict": "cancel",
  "checked_in_occupants": "remain",
  "conflict_token": "c7f3e1",
  "reason": "Ticket rp-0007: ceiling leak"
}
```

| `on_booking_conflict` | Behaviour | Proposed use |
| --- | --- | --- |
| `reject` (default) | If any active booking overlaps, create nothing; `409 BOOKING_CONFLICT` with the conflicts | M2 default until Natalia decides (M2 open question) |
| `cancel` | Requires the latest `conflict_token`. M1 rechecks in the same transaction, creates the restriction and cancels the overlapping **upcoming** bookings | M3 after the M3-R06 warning and confirmation; M2 only if Natalia chooses cancellation |
| `keep` | Creates the restriction; existing bookings stay; only new bookings are blocked | **Open for Ayman:** M3-R04 says cancelling is optional. Not proposed for M2 |

`checked_in_occupants` applies only with `cancel`: `end` ends checked-in bookings at the restriction time (charged as an early checkout); `remain` keeps them until their booked end (M3-R04). New bookings are never allowed while the restriction is active.

Restriction-on-restriction rules (checked in M1, independent of `on_booking_conflict`):

| Existing active restriction | New request | Result |
| --- | --- | --- |
| `M3_REPAIR` on the room | `M2_APPROVAL` for an overlapping period | `409 ROOM_UNDER_REPAIR` (M2-R06) |
| `M2_APPROVAL` overlapping | another `M2_APPROVAL` | `409 ROOM_ALREADY_RESERVED`; two classroom bookings cannot share a room |
| `M2_APPROVAL` overlapping | `M3_REPAIR` | Allowed; both stay active. M1 does **not** cancel M2 approvals; M3 coordinates with M2 through M2's interface (open, M3/M2) |
| `M3_REPAIR` on the room | another `M3_REPAIR` (different ticket) | Allowed; the room reopens only after both are released |

Responses:

- `201 Created` — new restriction; body includes the restriction plus `cancelled_bookings` and `notifications: "queued"`.
- `200 OK` — same key and identical body already active (safe retry); returns the original result, cancels nothing again.
- `409 IDEMPOTENCY_MISMATCH` — same key, different room/period/options. Changing an approved period requires release and a new record (or a later agreed update operation).
- `409 ALREADY_RELEASED` — the key was released earlier (also when release arrived before the create; see §3).
- `409 CONFLICTS_CHANGED` — `cancel` with a stale token; body contains the fresh conflict list and token. Nothing changed; the technician must be warned again (M3-R06).
- `409 BOOKING_CONFLICT`, `ROOM_UNDER_REPAIR`, `ROOM_ALREADY_RESERVED` — as above; nothing changed.
- `400 VALIDATION_ERROR` (e.g. `ends_at <= starts_at`, M2 without `ends_at`), `404 ROOM_NOT_FOUND`, `401`, `403`, `503 SERVICE_UNAVAILABLE`.

Cancellations by a restriction never record a no-show violation and are charged under [M1-R12](../requirements/m1-seat-booking.md#m1-r12--allowance-accounting). Each cancelled booking stores `cancelled_by_source_module` and `cancelled_by_source_record_id`.

### 2.3 Release — `DELETE /restrictions/{source_module}/{source_record_id}?reason=…`

Body-less. Releases only that record. `204` whether it was active or already released (idempotent). Unknown key: M1 stores a `released` tombstone and returns `204`, so a delayed create cannot resurrect it. Reasons: `M2_REJECTED`, `M2_TIMEOUT`, `M2_WITHDRAWN`, `M3_ACCEPTED`, `M3_AUTO_ACCEPTED`, `M3_CANCELLED`. Releasing does not recreate cancelled bookings.

### 2.4 Status — `GET /restrictions/{source_module}/{source_record_id}`

Returns the restriction, its status and its cancelled bookings, or `404 RESTRICTION_NOT_FOUND`. Used for retries after an uncertain response and for reconciliation jobs.

### 2.5 Availability — `GET /availability?room_id=…&starts_at=…&ends_at=…&outlet_type=…`

Used by M1's own search, the frontend and the conversational agent. Per seat: `reservable` and, if not, `reasons[]` such as `{"source": "M3_REPAIR", "record_id": "rp-0007"}`, `{"source": "M1_BOOKING"}` (other users' booking IDs are not exposed), `ROOM_CLOSED`, `SEAT_INACTIVE`.

## 3. Retries, ordering and failures

- **Caller owns completion.** M2 and M3 keep their own state until M1 confirms. Proposed: M2 does not show an application as approved until M1 returns `201/200`; M3 does not show `under_repair` until M1 confirms. While M1 is unavailable the caller retries the **same** request with backoff and the record stays in a pending state (`approval_blocking` / `repair_starting`, names for Natalia/Ayman). M1 never reports success for a write it did not commit.
- **Uncertain response (timeout).** Retry the identical `PUT` or call §2.4. Because the key is the source record, a retry cannot create a duplicate restriction or cancel bookings twice.
- **Out-of-order calls.** If M2 times out an application while its create is still retrying, it sends `DELETE`; the tombstone makes the late `PUT` return `409 ALREADY_RELEASED`. Release always wins over a later create for the same key.
- **Release failure.** Callers retry `DELETE` until `204`; it is safe to repeat. Until then the room stays blocked (fail closed), which is visible through §2.4/§2.5.
- **Concurrency inside M1.** Booking creation and restriction creation for the same room are serialised (e.g. PostgreSQL row lock on the room or exclusion constraints). Whichever commits first wins: a later booking gets `409 SEAT_RESTRICTED`; a later `reject` restriction gets `409 BOOKING_CONFLICT`.
- **Notifications.** M1 writes notification requests in the same transaction (outbox) and delivers them to D afterwards with retries and a deduplication key per booking and cause. A notification failure never rolls back a restriction or cancellation.
- **Reconciliation.** Proposed nightly and on-startup job in M2/M3: compare their active approvals/repairs with M1 §2.4 and re-send missing creates or releases. Owners: Natalia, Ayman.

## 4. Acceptance examples for consumer review

All use room `room-demo-101` on 3 November 2026 (Asia/Shanghai) and real network calls in integration tests.

| # | Given | When | Then |
| --- | --- | --- | --- |
| C1 | No bookings 18:00–20:00 | M2 `PUT …/M2_APPROVAL/app-0042` 18:00–20:00, `reject` | `201`; seat search for 18:30–19:30 shows all seats unreservable with reason `M2_APPROVAL app-0042`; a student booking there gets `409 SEAT_RESTRICTED` |
| C2 | C1 succeeded but M2 saw a timeout | M2 repeats the identical `PUT` | `200` with the same restriction; exactly one restriction exists |
| C3 | Student booking 18:00–19:00 exists | M2 `PUT` app-0043 18:00–20:00, `reject` | `409 BOOKING_CONFLICT` listing the booking; no restriction; booking unchanged |
| C4 | app-0042 active | M2 `DELETE …/app-0042?reason=M2_TIMEOUT` twice | `204` both times; seats reservable again 18:00–20:00 unless another restriction applies |
| C5 | M2 never reached M1 for app-0044 | M2 `DELETE …/app-0044`, then the delayed `PUT` arrives | `204`, then `409 ALREADY_RELEASED`; no restriction is created |
| C6 | Upcoming booking bk-1002 14:00–15:00, checked-in bk-1001 09:00–11:00, now 10:00 | M3 previews, technician confirms, `PUT …/M3_REPAIR/rp-0007` `cancel`, `checked_in_occupants: remain`, token from preview | `201`; bk-1002 cancelled with cause `M3_REPAIR rp-0007`, no violation, user notified; bk-1001 continues; no new booking possible from 10:00 |
| C7 | As C6, but a new booking was created after the preview | M3 sends the old token | `409 CONFLICTS_CHANGED` with the new booking and a fresh token; nothing cancelled, no restriction |
| C8 | rp-0007 active and app-0042 (18:00–20:00) active | M3 `DELETE …/rp-0007?reason=M3_ACCEPTED` | `204`; seats are reservable except 18:00–20:00, still blocked by `M2_APPROVAL app-0042` |
| C9 | rp-0007 active | M2 `PUT` app-0045 for 16:00–17:00 | `409 ROOM_UNDER_REPAIR`; no restriction |
| C10 | rp-0007 and rp-0008 active | M3 releases rp-0007 | Room stays unreservable with reason `M3_REPAIR rp-0008` |
| C11 | Student and M2 send a booking and a `reject` restriction for the same slot simultaneously | Both commit attempts | Exactly one succeeds; the other receives its `409`; never both |
| C12 | M3 credential | `PUT …/M2_APPROVAL/app-0046` | `403 SOURCE_NOT_PERMITTED`; nothing changed |

Deliberate-defect checks to record when implemented: release all restrictions for a room instead of one (C8/C10 must fail); skip token recheck (C7 must fail); ignore tombstones (C5 must fail).

## 5. Questions for Natalia and Ayman

- **Natalia:** `reject` or `cancel` for existing seat bookings on approval? Should pending (not yet approved) applications hold a restriction? Approval-period changes: release and recreate, or an update operation?
- **Ayman:** is `keep` needed, or must repair always either cancel or not start? Is `ends_at: null` acceptable for repairs? Does M3 or M2 handle approved classroom events affected by a repair, and who notifies the teacher?
- **Both:** pending-state names and retry limits; who sees the reconciliation report; whether D administrative deactivation should reuse this API as `D_ADMIN` ([shared foundation proposals §4](shared-foundation-proposals.md)).
- **Herman:** service credential, `X-Acting-User` trust, audit event fields and notification outbox interface.

## 6. Review

| Reviewer | Decision / objections | Date |
| --- | --- | --- |
| Natalia (M2) | | |
| Ayman (M3) | | |
| Herman (D) | | |

Cross-module contract change: needs consumer review before merging; human acceptance before committing.

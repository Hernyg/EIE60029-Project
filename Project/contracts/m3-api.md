# M3 repair API — EIE-19/30/31/32/33/67

Producer: Ayman. Consumers: D/Herman, M1/Javid, M2/Natalia. Consumer review pending.
The generated [OpenAPI](m3-openapi.json) describes fields and response shapes.

## Identity and transport

All `/api/v1` calls require a D-issued bearer session; M3 validates it over D's public API.
Sessions flagged `password_change_required` receive 403 `PASSWORD_CHANGE_REQUIRED` for
repair business operations, including reads. Use D's password-change flow and sign in again.
Requesters see their own tickets; assigned technicians see their assigned tickets;
dispatchers/administrators see all. Unrelated ticket reads return 404.
Browser users use D's same-origin `/api/v1/repairs/tickets` bridge and HttpOnly cookie.
All bridge POSTs require a CSRF token and permitted origin. Browser credentials are not
stored in localStorage. Only explicitly listed ticket routes are forwarded; maintenance
and arbitrary upstream URLs are not exposed through the bridge.

## Operations

| Route (under `/api/v1`) | Method | Actor / behavior |
| --- | --- | --- |
| `/tickets` | POST | Student, teacher, dispatcher or admin reports; dispatcher/admin may report on behalf |
| `/tickets` | GET | Visible tickets; status filter; limit 1–100 and bounded offset |
| `/tickets/{id}` | GET | Visible ticket |
| `/tickets/{id}/events` | GET | Visible ticket's local audit history |
| `/tickets/{id}/dispatch` | POST | Dispatcher/admin; submitted or assigned ticket; `technician_id` accepts an active technician's D ID or login number and stores the canonical D ID |
| `/tickets/{id}/start` | POST | Assigned technician; expected completion and occupant decision |
| `/tickets/{id}/complete` | POST | Assigned technician; nonblank completion note; room stays blocked |
| `/tickets/{id}/accept` | POST | Original requester before acceptance deadline |
| `/tickets/{id}/reject` | POST | Original requester; nonblank reason; returns to in-repair |
| `/tickets/{id}/cancel` | POST | Requester before start; admin before acceptance stage, with reason |
| `/tickets/{id}/rating` | POST | Original requester, once, 1–5, within seven days of closure |
| `/tickets/{id}/followup` | POST | Original requester within seven days; creates a linked new ticket |
| `/maintenance/sweep` | POST | Administrator; automatic acceptance/escalation/overrun processing |

## Conflict confirmation and failure handling

Start calls M1 conflict preview. Conflicting bookings return 409
`CONFLICTS_REQUIRE_CONFIRMATION`, with `error.details.bookings` and `conflict_token`.
Starting requires `confirm_cancellations: true` and the current token. Changed conflicts
return a fresh warning requiring confirmation again. Declining starts no repair and cancels
no booking. Safety hazards prohibit `occupant_decision: remain`.

M3 uses the M1 service credential and restriction key `M3_REPAIR/{ticket-id}`.
The entire room is blocked from repair start until acceptance, without a guessed end time.
Completion alone does not release it. Release affects only that ticket's restriction.
M1 failure prevents the local transition; a lost start response is recovered by checking
the existing restriction before repeating the write. Repeat caller actions otherwise return
the current workflow's invalid-transition error rather than claiming a second transition.

Errors use `{ "error": { "code", "message", "details"? } }`. Validation is 422,
missing identity 401, denied actions 403, unavailable dependencies 503; M1 refusals may
return 502 `AVAILABILITY_REJECTED`. All request strings are trimmed before validation.

## Owner-selected timing — 17 November 2026

Ayman selected these defaults; all-team review is not claimed:

- Acceptance deadline: completion time plus 48 elapsed hours. Requester decisions require
  `now < deadline`; sweep auto-accepts at `now >= deadline`. Failed releases retry later.
- Dispatch escalation: four calendar hours after reporting; start escalation: 24 calendar
  hours after assignment. Entering the assigned stage resets the first-stage escalation.
- Repair overrun: once when `now > expected_completion`. Second rejection escalates to
  level two. Events and notification outbox entries record the actions.
- Rating/follow-up windows include the exact seven-day boundary; later requests fail.
- Compose runs sweep every 60 seconds; processing may occur up to a sweep interval after
  a deadline. Clock-based tests exercise boundaries without waiting 48 hours.

## Outstanding integration contracts

### Classroom conflicts and uncertain starts

M1 conflict preview also returns active `M2_APPROVAL` source records. When M2 coordination
is disabled, M3 checks them before writing a repair restriction. If present, start returns 409
`CLASSROOM_COORDINATION_REQUIRED`, with `error.details.classroom_reservations` and
`room_protected: false`; no individual booking is cancelled and no repair is started.

M3 rechecks after M1 confirms its restriction. This catches an approval that won the race
between preview and restriction creation. It retains its own protection, keeps the ticket
assigned, records a coordination event, and returns the same error with
`room_protected: true`. Retry after the owning classroom service resolves its restriction,
or use an authorized repair cancellation. M3 never releases an M2-owned source.

Uncertain start recovery preserves M1's original `starts_at` and occupant instruction;
retrying cannot silently rewrite those effects. Cancellation of an assigned ticket now
idempotently releases/fences its M3 source, because an uncertain start may already have
created protection. Release failure leaves cancellation uncommitted and visible for retry.
Unassigned/submitted ticket withdrawal still needs no availability write.

With M2 configured, the M3 protection fixes the repair scope before the classroom
preview. M3 returns `409 CLASSROOM_CONFIRMATION_REQUIRED` with the current application
references, versions, times and `classroom_conflict_token`. The assigned technician
submits that token with `confirm_classroom_cancellations: true`. M3 keeps the separate
confirmation for displaced individual seat bookings.

Before sending the cancellation, M3 persists the operation ID and exact classroom
batch without the technician's credentials. A timeout, malformed response, missing
status or pending status returns `409 CLASSROOM_CANCELLATION_PENDING` with the operation
ID. The ticket stays assigned and abort is refused until the same operation is confirmed.
An assigned technician may retry start to recover by service-only GET. If GET returns
missing, only the original, still-assigned technician can resend the same command and ID.
The reassigned technician can still recover a confirmed operation by GET. Aborting after
confirmation releases the M3 source only. A definitive changed-batch rejection on the
initial POST requires a fresh review.

Missing or malformed M1 preview data is considered unavailable. M3 checks that M1 no
longer reports an overlapping classroom source before recording the repair start.

The [M2–M3 proposal](m2-m3-repair-coordination-proposal.md) provides the background
for authorization, consistency and notification ownership.

### Remaining producer interfaces

D notification delivery and shared audit ingestion are unavailable.
Local audit and durable notification outbox are implemented; external delivery is not.
M2 classroom bookings are not queried or cancelled because no M2 contract exists yet.
Optional agent integration remains gated by completion of the team's core integrations.
These limits are required follow-up work, not removed requirements.

Technician lookup uses D `GET /api/v1/repair-technicians?reference=...` with the dispatcher's
session. Unknown/inactive/non-technician references return 422 `TECHNICIAN_NOT_FOUND`;
directory failure returns 503 without changing assignment. This addition awaits D owner review.

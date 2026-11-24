# EIE-48: classroom cancellation for repairs — M3 owner proposal

20 November 2026. Prepared for Ayman's acceptance and Natalia, Javid and Herman's review.
**Proposal, not a finalized cross-module contract.** No M2 endpoints are implemented or
called by this change. Existing M1 endpoints provide the interim safety behavior below.

## Answers to Natalia's requests

1. M3 initiates a cancellation request only after the assigned technician sees and explicitly
   confirms the current affected classroom applications and individual bookings. M2 alone
   changes application state and releases its own `M2_APPROVAL` records.
2. M3 waits for durable M2 cancellation confirmation before marking the repair `in_repair`.
   A timeout, refusal or uncertain result is not success. No classroom is silently cancelled.
3. M3 establishes and verifies its own `M3_REPAIR/{ticket-id}` protection before M2 releases
   its approved reservation. M1's source-aware records retain that protection throughout.
   Repair completion retains it; only acceptance or an allowed repair cancellation releases it.
4. M3 never uses M2's credential, writes an M2 restriction, or accesses M2's database.
5. Until the producer contract is approved and implemented, an M2 restriction is surfaced as
   `409 CLASSROOM_COORDINATION_REQUIRED`. Repair start waits for its owner to resolve it.
   M1's preview is evidence of a restriction, not a substitute for M2's application workflow.

## Proposed HTTP surface for Natalia to confirm

Both operations are M2-owned. Exact paths and service/delegated-actor authentication must
be approved with Natalia/Herman before implementation. Never place credentials in URLs,
logs or persisted operation payloads. Service identity alone must not authorize arbitrary
classroom cancellation: bind it to a confirmed M3 repair, room, time window and acting user.

### GET /api/v1/repair-coordination/conflicts

Query: `room_id`, timezone-aware `starts_at`, optional `ends_at` (null/open-ended while
repair remains active). Use half-open time intervals. An expected completion estimate is
not proof that the room is released; do not silently truncate protection at that estimate.

Return an envelope with the authoritative room/window, a bounded/paginated list of affected
applications, and an opaque confirmation token. Each entry needs application ID, current
version, state, active approval-attempt restriction ID, and start/end timestamps. Expose
only information necessary for the warning; requester identities/contact data are unnecessary.
An empty result is authoritative only after all pages are read. A failed lookup is not empty.

Account for an approval whose M1 restriction exists while M2 is reconciling its local state;
otherwise an approval/repair race can be missed. M3 also checks M1's active restriction
references. A reference unresolved by M2 must remain pending rather than being ignored.

### POST /api/v1/repair-coordination/cancellations/{operation_id}

Body: repair ticket ID, room, protected interval, M3 restriction reference, expected
application versions/restriction references, the fresh confirmation token and reason.
The operation ID is stable for this confirmed batch. A changed batch uses a new operation ID.

M2 atomically records the authorized cancellation intent and stale-version checks before
external release work. Same operation plus same payload returns its existing result;
same operation plus changed payload returns 409. Changed conflicts require a refreshed
warning and human confirmation, never implicit expansion to additional applications.

On 24 November Javid confirmed `M2_REPAIR_CANCELLED` and implemented it in commit
`8211747` on `feature/EIE-48-m2-repair-release-reason`. The fetched main still contains
only `M2_REJECTED`, `M2_TIMEOUT`, and `M2_WITHDRAWN`: the new reason is branch work until
reviewed and merged. Do not call it on a deployment that lacks support, mislabel a
repair-driven cancellation as a teacher withdrawal, or bypass M1 validation.

M2 verifies the active M3 protection through M1's public room-conflict preview before
releasing its source. It cannot read M3's private restriction status using an M2 source
credential; the current M1 API intentionally enforces source ownership. Review any extra
read capability with Javid rather than bypassing it.

Return `pending` or `confirmed` and per-application results. Confirmed means M2's durable
state and the release of every specified M2 source have been reconciled. Partial release
or an uncertain M1 response remains pending, with the M3 protection retained.

### GET /api/v1/repair-coordination/cancellations/{operation_id}

Recover the same durable operation after lost responses/restarts. M3 queries this result
before retrying the identical command; it must not infer success from a transient empty
conflict list. Define retention and access controls before implementing durable operations.

## Approval identity and concurrent changes

Use an immutable restriction ID per approval attempt, associated with the application ID
and version. M1 keeps a release tombstone; reusing the same ID for a later resubmission
would be rejected as `ALREADY_RELEASED`. M2 alone determines allowed edit/withdraw/resubmit
transitions; this proposal does not finalize Natalia's still-open application policies.

Javid explicitly confirmed the attempt-ID rule on 24 November. He also confirmed that
M1 rechecks conflicts under the room lock for `on_booking_conflict: reject`, that an
identical PUT or status GET recovers a lost response, that room IDs already match D's
catalogue, and that existing shared-token service authentication remains interim until
SH-03 is agreed. These M1 confirmations do not finalize M2 endpoint/authentication policy.

M1's room lock serializes final approval restriction creation against repair creation.
An M2 attempt after a repair restriction exists is refused with `ROOM_UNDER_REPAIR`.
If M2 wins the race, M3's post-create preview detects the M2 source, leaves its own room
protection active and does not claim repair start. Release ordering must not create a gap.

## Cancellation, failure and notifications

- M1 unavailable before protection: do not start or request cancellation.
- Cancellation fails or its response is lost: retain protection, surface pending state,
  recover the same operation; do not record `in_repair` prematurely.
- Aborting a repair must fence its own source, including a restriction created by an
  uncertain start. It cannot restore cancelled student/classroom bookings automatically.
- M1 owns individual-booking displacement/no-show exemption events; M2 owns classroom
  cancellation notifications; M3 owns repair/occupant/coordination events. All use D's
  eventual authenticated delivery/audit interfaces with stable event IDs and retryable
  outboxes; persistence in a producer's outbox is not successful delivery.
- Define who operates pending repairs during outages, timeout/escalation, and retention
  with all three owners. Do not invent automatic classroom cancellation deadlines.

## Required acceptance scenarios before full completion

1. Approved classroom conflict is listed; declining cancels nothing and starts no repair.
2. Changed application version or newly added conflict requires another confirmation.
3. M3 protection is active before M2 release; both release orders preserve unrelated sources.
4. Concurrent approval/start produces an explicit conflict or pending outcome without a gap.
5. Lost cancellation response/restart recovers the same durable operation exactly once.
6. Unauthorized actor/service or mismatched repair/room is refused with no mutation.
7. Partial M2/M1 failure remains pending and visible, with protection and retry evidence.
8. Displaced people receive one eventual notice and no no-show penalty; all business events
   retain their source and actor without exposing credentials or unnecessary personal data.

Current code verifies only the interim M1/M3 guards, source ownership and recovery.
These scenarios require the real M2 and D interfaces for final integration acceptance.

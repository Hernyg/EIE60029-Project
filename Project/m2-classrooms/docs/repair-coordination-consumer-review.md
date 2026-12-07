# EIE-71 / EIE-48 — M2 response to M3 consumer review

7 December 2026. **Proposal for Natalia, Ayman, Herman and Javid; not an approved
cross-module contract.** The default M2 verifier rejects all repair coordination
requests. The changes below do not establish service authentication.

## Conflict pages and confirmation

Each GET computes a token over the full ordered M2 application set, its versions,
approval-attempt IDs, room/window and active M1 M2 restriction references before
returning one page. Separate HTTP requests are not a database snapshot. M3 must
read every page using the same room/window, compare `total` and
`conflict_token`, and discard the entire warning if any page differs. The POST
recomputes the full token and compares the exact application/version/attempt
set before recording an intent. This also rejects an assembled stale page set.

**Backward-compatible proposed extension now implemented:** GET conflicts accepts
optional query `expected_conflict_token`. M3 sends the first page's token on
later pages. M2 returns `409 CONFLICTS_CHANGED` if the full snapshot differs.
An omitted parameter retains the existing response. This does not guarantee
that pages come from one transaction; it makes drift explicit and the POST
still performs the authoritative check. Natalia and Ayman should approve the
query name and whether M3 must use it before treating it as a final contract.

## Proposed wire contract

| Operation | Request | Success response | Key errors |
| --- | --- | --- | --- |
| GET `/api/v1/repair-coordination/conflicts` | Query `room_id`, RFC 3339 `starts_at`, optional `ends_at`, `limit` (1–100), `offset`, optional `expected_conflict_token` | `room_id`, `starts_at`, `ends_at`, `items` (application ID, version, status, approval attempt ID, start/end), `total`, `limit`, `offset`, `conflict_token` | 409 `CONFLICTS_CHANGED`; 503 on M1 or authorization failure |
| POST `/api/v1/repair-coordination/cancellations/{operation_id}` | JSON `ticket_id`, `room_id`, `starts_at`, optional `ends_at`, `m3_restriction_id`, full `applications` list (ID, version, approval attempt ID), `conflict_token`, nonblank `reason` | `operation_id`, `status` (`pending`/`confirmed`), `room_id`, `ticket_id`, `items` (application ID, approval attempt ID, status) | 409 `CONFLICTS_CHANGED`, `REPAIR_PROTECTION_REQUIRED`, `TERMINAL_ACTION_PENDING`, `OPERATION_MISMATCH`; 503 if M1 release capability or authorization unavailable |
| GET `/api/v1/repair-coordination/cancellations/{operation_id}` | Operation ID | Same durable result | 404 `OPERATION_NOT_FOUND`; 503 if authorization unavailable |

The POST records `pending_action=repair_cancelled` and an audit event without
changing the application status. Only after M1 confirms release of that
`M2_APPROVAL/{approval-attempt-id}` source does M2 set
`status=repair_cancelled` and mark the item confirmed. The operation becomes
confirmed only when every item is confirmed. Empty batches are allowed only
when the full conflict snapshot is empty; the token and M3 protection are
still checked. Same operation ID and identical body is idempotent; a changed
body returns 409. M2 never writes or releases `M3_REPAIR`.

## Decisions required before live integration

1. **Herman and Ayman — authentication:** define a trusted M3 service identity
   and delegated technician proof, how M2 verifies the ticket, room, interval,
   current assignment and explicit confirmation, and which failures mean 401,
   403 or 503. Caller-supplied headers or a service token alone are insufficient.
   The verifier must authorize each GET and POST for the specific scope.
2. **Herman and Ayman — expired session recovery:** after an authorized POST
   commits its intent, M2's worker may finish that same saved operation without
   a live technician session. A later GET or repeat POST needs a newly verified
   authorized M3 service/delegation context, or an explicitly approved
   service-only recovery privilege limited to that operation. Decide which;
   do not reuse an expired user token.
3. **Natalia and Ayman — operation retention:** propose retaining pending
   operations until resolved and confirmed results for at least 90 days (or
   the longer agreed audit period). No deletion or automatic timeout is
   implemented. Approve retention, access after technician reassignment and
   the escalation owner for permanently pending operations.
4. **Ayman and Natalia — abort:** propose that M3 keep its repair protection
   while M2 cancellation is pending. M2 stops further releases if the protection
   disappears, but already released classroom applications cannot be restored
   automatically. Define whether abort must wait for reconciliation or use a
   separate compensating workflow, and who alerts affected applicants.
5. **Javid — M1 readiness:** confirm deployment of `M2_REPAIR_CANCELLED` and
   its tombstone/idempotency behavior before enabling M2's feature flag.
   Local `main` still lacks the release reason from PR #18.
6. **Natalia and Ayman — acceptance:** approve the query/JSON names, error
   codes, response status semantics and M3's complete-page warning flow.
   Shared notification and audit delivery still need Herman's public interfaces.

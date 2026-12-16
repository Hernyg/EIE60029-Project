# EIE-71 / EIE-48 — M2 response to M3 consumer review

7 December 2026, with implementation-status notes updated 16 December.
**Proposal for Natalia, Ayman, Herman and Javid; not an approved
cross-module contract.** M2 now implements M3 service-token and delegated
technician-session checks, but missing credentials and unavailable D verification
still fail closed. The cancellation feature flag remains off by default.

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

1. **Herman and Ayman — authentication acceptance:** review the implemented M3
   service identity and D delegated technician-role check. M2 verifies the named
   room and interval against active M3 repair protection; M3 must verify the
   technician's current ticket assignment and explicit confirmation before calling
   M2. Confirm that ownership boundary and the final 401/403/503 semantics, then
   repeat the isolated live cancellation flow on the reviewed release target.
   A service token alone does not
   authorize a technician-scoped command.
2. **Herman and Ayman — expired session recovery review:** after an authorized
   POST commits its intent, M2's worker may finish that saved operation without
   a live technician session. The implemented status GET accepts the M3 service
   credential alone; repeat POST still verifies a technician session. Confirm
   whether this service-only recovery scope and its access after technician
   reassignment are acceptable. M2 does not reuse an expired user token.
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
5. **Javid — M1 deployment readiness:** PR #18 and the `M2_REPAIR_CANCELLED`
   release reason are in `main` and the M1 public contract. Confirm the actual
   demo or production service includes its tombstone/idempotency behavior before
   enabling M2's feature flag.
6. **Natalia and Ayman — acceptance:** approve the query/JSON names, error
   codes, response status semantics and M3's complete-page warning flow.
   D now exposes shared notification and audit intake; event ownership, payload
   mapping, delivery retries and acceptance still need affected-owner review.

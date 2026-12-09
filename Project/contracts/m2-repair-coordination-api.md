# M2 repair coordination API: draft final M2–M3 agreement (EIE-48)

9 December 2026. **Draft for acceptance.** Producer: Natalia (M2). Consumer: Ayman (M3).
Herman (D) decides service and delegated-user authentication. Javid (M1) reviews the
M1 dependencies.

Status markers used below:

- **Herman-decided (9 December):** authentication, the room and ticket binding, and
  recovery (§9). These are implemented in M2. Ayman still has to agree to the binding.
- **Proposal, pending Natalia/Ayman:** everything marked **Open**.
- Everything else restates what the EIE-48 thread already agreed, or what PR #17 does.

This draft builds on the [M3 owner proposal](m2-m3-repair-coordination-proposal.md), the
[M2 response](../m2-classrooms/docs/repair-coordination-consumer-review.md) and PR #17 at
`5f522e7`. Once accepted, it supersedes both earlier documents. If
`M2_M3_SERVICE_TOKEN` is unset, M2 returns `503` for every repair coordination request,
so none of these routes can change data in such a deployment.

## 1. Already agreed (EIE-48 thread, 20 November–7 December)

- There are three M2-owned operations: a conflict query, a cancellation command and an
  operation status read.
- M3 sends a cancellation only after the assigned technician explicitly confirms the
  current conflicts. M2 alone changes application state and releases only its own
  `M2_APPROVAL/{approval_attempt_id}` record, using `M2_REPAIR_CANCELLED`.
- M3 creates and verifies `M3_REPAIR/{ticket_id}` before M2 releases anything. M2
  checks that protection before every release and never writes or releases an M3 source.
- A cancellation records a durable intent first. A stable operation ID makes retries
  idempotent. An uncertain or partial result stays `pending` and is never reported as success.
- A changed conflict set requires fresh technician confirmation. It never expands an
  existing operation.
- M1 has the per-attempt record IDs, the release tombstone and `M2_REPAIR_CANCELLED`
  (PR #18, merged to `main` as `f59fbb4`).

## 2. Request and response fields

All routes are under `/api/v1/repair-coordination`. Times are RFC 3339 with an offset,
and M2 returns them in UTC. Intervals are half-open. `ends_at: null` means an open-ended
repair. Every response is sent with `Cache-Control: no-store`.

### GET /conflicts

| Query | Rule |
| --- | --- |
| `ticket_id` | **Required** (1–64 characters; Herman-decided, implemented). It binds the preview, and its `conflict_token`, to the repair ticket. A token from one ticket is rejected as `CONFLICTS_CHANGED` on another ticket's POST. |
| `room_id` | Required, 1–64 characters. |
| `starts_at`, `ends_at` | `starts_at` is required. `ends_at` is optional and must be later than `starts_at`. |
| `limit`, `offset` | `limit` is 1–100 (default 20). `offset` is 0–100 000. |
| `expected_conflict_token` | Optional for M2. M3 **must** send it on every page after the first ([§4](#4-consistent-conflict-pagination)). |

The `200` response contains `room_id`, `starts_at`, `ends_at`, `items`, `total`, `limit`,
`offset` and `conflict_token`. Each item contains `application_id`, `version`, `status`,
`approval_attempt_id`, `starts_at` and `ends_at`, ordered by `application_id`.

Items include approved applications, plus pending applications or applications with
another terminal action in progress if they already have an approval attempt. That
covers an approval that may already hold an M1 record. Applicant identity, purpose and
contact data are never returned.

### POST /cancellations/{operation_id}

M3 generates `operation_id` (1–64 characters) and stores it durably **before** sending
the request, for example as `{ticket_id}-{n}`. A new confirmation uses a new ID.

The body is strict JSON. Unknown fields return `422`:

| Field | Rule |
| --- | --- |
| `ticket_id`, `room_id` | 1–64 characters. |
| `starts_at`, `ends_at` | The confirmed protected window. It must equal the window used for the preview. |
| `m3_restriction_id` | Must equal `ticket_id`, because M3 uses the ticket ID as the `M3_REPAIR` record ID. |
| `applications` | Every previewed `{application_id, version, approval_attempt_id}`, with no duplicates. An empty list is allowed only when the full set is empty. |
| `conflict_token` | The token from the confirmed preview. |
| `reason` | Nonblank text, recorded on each application's audit event. |

The response is `200` for both a new operation and an identical replay by the same
technician. It contains `operation_id`, `status`, `room_id`, `ticket_id`,
`m3_restriction_id`, `starts_at`, `ends_at` (UTC; `null` if open-ended), `created_at`,
`confirmed_at` (`null` while pending) and `items`. Each item contains `application_id`,
`approval_attempt_id` and `status`.

The five scope and time fields were added on 9 December as a backward-compatible change,
so that M3 can confirm during recovery that the stored operation covers the window it is
protecting. **Open (Natalia/Ayman):** accept these field names.

An identical POST from a *different* technician returns `404 OPERATION_NOT_FOUND`, which
is PR #17's existing behaviour. After a reassignment, M3 should therefore read the status
with the service credential (§9) rather than resend the POST. **Open (Natalia/Ayman):**
should an identical replay return the stored result whichever technician sends it?

### GET /cancellations/{operation_id}

This returns the same result body. It never triggers a new release. M2's worker and
identical replays continue the work.

### Statuses

- Operation: `pending` or `confirmed`. [§7](#7-repair-abort) adds `aborting` and
  `aborted` only if option A is chosen.
- Item: `pending` or `confirmed`.
- `confirmed` means that M2 committed `repair_cancelled`, and M1 confirmed that the
  record was released with `M2_REPAIR_CANCELLED`, either directly or by status read
  after a lost response.

## 3. Errors

The error envelope is `{"error": {"code", "message"}}`. A `401` also carries
`WWW-Authenticate: Bearer`. M3 must not show `message` text as a business decision.

| Status | Code | Meaning | M3 action |
| --- | --- | --- | --- |
| 401 | `UNAUTHENTICATED` | Missing or invalid `X-Service-Token`, or a missing, invalid or expired technician session | Get a fresh session. Do not retry the request blindly. |
| 403 | `FORBIDDEN` / `PASSWORD_CHANGE_REQUIRED` | The D user is not a technician, the user must change their password, or the M3 token was sent to a non-coordination M2 route | Stop. Nothing was changed. |
| 404 | `OPERATION_NOT_FOUND` | Unknown operation, or one not visible to this caller | After an uncertain POST, the intent was **not** recorded ([§5](#5-when-fresh-technician-confirmation-is-required)). |
| 409 | `CONFLICTS_CHANGED` | The full conflict set differs from the token or the item list | Discard every page, re-query and get fresh confirmation under a new operation ID. |
| 409 | `REPAIR_PROTECTION_REQUIRED` | No active `M3_REPAIR/{ticket_id}` record covers the window | Re-verify M1 protection. Do not start the repair. |
| 409 | `TERMINAL_ACTION_PENDING` | An application already has another terminal action in progress | Refresh later. Do not report success. |
| 409 | `OPERATION_MISMATCH` | The same operation ID was sent with a different body | Treat it as an M3 bug. Never reuse an ID. |
| 422 | `INVALID_REQUEST` | The request failed validation | Do not retry. |
| 503 | `REPAIR_COORDINATION_UNAVAILABLE`, `REPAIR_AUTHORIZATION_UNAVAILABLE`, `D_UNAVAILABLE`, `M1_UNAVAILABLE`, `M1_REPAIR_RELEASE_UNAVAILABLE`, `CLASSROOM_RECONCILIATION_REQUIRED`, `DATABASE_UNAVAILABLE` | A dependency or configuration is unavailable, or an M1 record has no matching M2 application | Retry later. **Neither "no conflicts" nor success.** Keep the protection. |

**Open (Natalia):** M2 uses `FORBIDDEN` and `INVALID_REQUEST`, while D and M1 use
`PERMISSION_DENIED` and `VALIDATION_ERROR`. I recommend keeping M2's existing codes.
M3 should branch on the HTTP status, plus the specific `409` codes above.

## 4. Consistent conflict pagination

Separate GET requests are not a database snapshot. The token makes any drift
detectable, and the POST is the authoritative check.

1. Every page's `conflict_token` is an HMAC over the **full** ordered set. It covers ticket, room,
   window, each application's ID, version, status, attempt ID and times, and M1's active
   `M2_APPROVAL` references for the window. It does not depend on `limit` or `offset`.
2. M3 reads page 0 without a token. It reads every later page with the same room, window
   and `limit`, plus `expected_conflict_token` set to the page-0 token. M2 returns
   `409 CONFLICTS_CHANGED` if the current full set differs.
3. M3 discards the whole warning if any page fails or returns a different `total` or
   token. It then restarts from page 0. It never merges pages from different tokens.
4. An empty set is authoritative only from a successful response with `total == 0`. A
   failed or unavailable query never counts as empty.
5. Under row locks, the POST recomputes the token and compares the exact
   `(application_id, version, approval_attempt_id)` set. This also rejects a stale set
   assembled from mixed pages.

## 5. When fresh technician confirmation is required

Before any **new** operation, fresh confirmation (and a new operation ID) is required
when any of the following happens:

1. A page or POST returns `CONFLICTS_CHANGED`. That covers an application added *or
   removed*, a version, status or attempt change, a change to M1's active M2 references,
   and a different room or window.
2. M3 changes the protected room or window. That includes moving between bounded and
   open-ended.
3. A POST had an uncertain outcome and the service-credential status read returns `404`,
   so nothing was recorded. If the original technician session is still valid, M3 may
   resend the identical POST once (Herman-decided: any POST needs a live session). M2
   rechecks the token. Otherwise, fresh confirmation is required.
4. The ticket is reassigned before the intent is recorded. The new technician confirms
   for themselves, because every new POST needs the sending technician's live session.

Fresh confirmation is **not** required for:

- An identical replay of a recorded operation ID. It returns the stored result, even if
  the conflict set has changed since.
- Status reads and worker completion of a recorded operation.
- Changes to individual M1 seat bookings. M3's own M1 confirmation handles those.
- Pagination parameters.

A removal also requires fresh confirmation. This keeps the agreed "any changed set"
rule simple. Natalia and Ayman may relax this later by agreement.

## 6. Operation retention

- An operation ID is never reused, and a pending operation is never deleted or timed out.
- Confirmed operations and items are kept for at least 90 days after confirmation,
  or for the team audit period if that is longer. Application audit events stay with the
  application. The MVP has **no purge job**. A later purge needs a new agreement and
  must keep an `operation_id` and `payload_hash` tombstone, so a late replay cannot
  reuse an ID.
- **Proposal (Herman's recommendation; for Natalia/Ayman to decide):** keep operations
  for at least 90 days, with no purge job. Escalate to the M3 dispatcher and the M2
  operator after three failed worker attempts. Neither the escalation nor a
  failed-attempt counter is implemented.
- Reads after a reassignment are settled by §9 (Herman-decided): M3 reads with the
  service credential alone, so it no longer matters which technician is assigned.

## 7. Repair abort

**Invariant (proposed for both owners):** M3 does not release `M3_REPAIR/{ticket_id}`
while any M2 operation for that ticket is `pending`. It also keeps the protection while
a POST outcome is uncertain, which means sent but not yet known to be recorded. That
applies to ticket cancellation, administrator abort and M3's uncertain-start recovery.
A `503` or timeout from the status read counts as uncertain.

M2's safety net is already implemented: if the protection disappears, M2 stops releasing
and leaves the remaining items `pending`.

**Open (Natalia/Ayman): how an abort works.** Herman recommends option B and asked
that option A not be implemented unless Natalia and Ayman choose it.

- **Option B (recommended for the MVP): wait for confirmation.** While the operation is
  `pending`, M3 refuses to cancel or abort the ticket with
  `409 CLASSROOM_CANCELLATION_PENDING`. Once the operation is `confirmed`, the normal
  cancellation releases M3's protection. The cancelled classroom applications stay
  cancelled and are not restored automatically, and M2 notifies the affected teachers.
  M2 needs no new endpoint. The wait is bounded by M1 availability, because the M2
  worker finishes while the protection remains.
- **Option A: an abort handshake.** M3 sends `POST /cancellations/{operation_id}/abort`
  with `{ticket_id, reason}`. M2 sets `aborting` under the operation lock. The release
  path checks that status under the same lock, so no new M1 DELETE starts. After a grace
  period longer than M2's HTTP timeout, M2 reads M1's status for each pending item:
  - `released` with `M2_REPAIR_CANCELLED` → the item is `confirmed`.
  - `active` → the item is `restored`. M2 clears `pending_action`, the application stays
    approved and M2 audits `repair_cancellation_aborted`.
  - Unavailable → the item stays `aborting`.

  When no item is pending, the operation becomes `aborted`, and only then does M3
  release its protection. This option saves applications that were not yet released.
  However, it needs a migration, a new endpoint and a window for a late DELETE that is
  only partly closed.

## 8. Preserving M3 protection while an M2 release is uncertain

- **M2** checks M1 protection when it records the intent and again before **each** item
  release. It never touches `M3_REPAIR`. An unavailable or incomplete M1 read keeps the
  item `pending`.
- **M3** follows the invariant in §7. It reports `in_repair` only after the operation
  is `confirmed`. Repair completion keeps the protection, so it is only released by
  acceptance or an allowed cancellation.
- **Evidence (9 December, isolated stack):** the new live test runs against real merged
  M1. A POST without protection returns `409` and the M2 record stays active. With
  protection, the M2 record is released with `M2_REPAIR_CANCELLED` and `M3_REPAIR`
  stays active. With the create-time check deliberately removed, the per-item check
  still left the operation `pending` and the M2 record active.

## 9. Authentication (Herman-decided 9 December; implemented in M2)

These rules follow Herman's [EIE-48 service-authentication proposal](../../Notes/decisions/eie-48-service-authentication.md),
which is in the EIE-69 worktree and not yet merged.

| Rule | Detail |
| --- | --- |
| M3 service (Q1) | `X-Service-Token: <secret>`, a shared secret used only between M3 and M2. M3 reads it from `M3_M2_SERVICE_TOKEN`, and M2 is configured with `M2_M3_SERVICE_TOKEN`. M2 compares it in constant time. A missing or wrong token returns `401 UNAUTHENTICATED`, and M2 checks the token before it contacts D. Sending the token to any other M2 route returns `403 FORBIDDEN`. If the token is unset, every coordination route returns `503 REPAIR_AUTHORIZATION_UNAVAILABLE`. |
| Technician (Q2) | The conflict query and the POST also need `Authorization: Bearer <technician's current D session>`. M2 resolves the session with D's `GET /api/v1/auth/me`. It returns `401` if the session is missing or invalid, `403 PASSWORD_CHANGE_REQUIRED` if the user must change their password, `403 FORBIDDEN` without the `technician` role, and `503 D_UNAVAILABLE` if D cannot answer. The session is never stored, logged or included in the payload hash. The D user ID is recorded as the operation's `actor_id` and on M1 writes. |
| Binding (Q3) | `ticket_id` is required on the conflict query and the POST. M2 relies on M3's check that the technician is assigned to the ticket, room and window. Before recording a POST, M2 independently requires an active M1 `M3_REPAIR/{ticket_id}` record that covers the room and window. The conflict token is also bound to the ticket. **Ayman has not yet agreed to this binding.** |
| Recovery (Q4/Q5) | M2's worker finishes a recorded operation with no user session. `GET /cancellations/{operation_id}` needs only the service token, so recovery is unaffected if the session expires or the ticket is reassigned. Every POST, including a resend after a `404`, needs a live technician session. |

M3 has no client for these routes yet, so it does not send these headers.

**Deployment:** `Project/compose.yaml` runs M2 as `m2` (`http://m2:8003`). `M3_M2_BASE_URL` and
`M3_M2_SERVICE_TOKEN` default to empty for M3, and M3 treats empty as "M2 coordination not
configured". `init_local.py` still generates the token. M2 does not yet call D's
approval-policy endpoints with `M2_D_SERVICE_TOKEN`. Herman assigned wiring that client to
Natália in EIE-71 / PR #17.

**Evidence (9 December, real HTTP):**

- **Compose stack** (D, M1, M2 and M3 containers): service, session, role and route-scope
  refusals all worked. A technician could query and POST with an empty conflict set, and
  the operation was confirmed. A service-only status read returned the same result.
- **Live pytest:** the full cancellation path passed using the seeded technician's real
  D session.

## 10. Remaining acceptance cases (real HTTP, synthetic data)

These need authenticated D, M1, M2 and M3 instances, once the M3 client exists and
Natalia and Ayman have decided the open items. M2's side of cases 6, 7 and 11 is already
covered by unit tests and the live pytest:

1. A technician previews and declines. Nothing is cancelled and no repair starts.
2. A technician previews multiple pages and confirms. M3 creates protection, then M2
   cancels. M1 shows `M2_REPAIR_CANCELLED` while `M3_REPAIR` stays active, and M3
   reaches `in_repair` only after `confirmed`.
3. A changed set between pages, or between preview and POST (an added, removed or
   re-versioned application), gives `CONFLICTS_CHANGED`. Fresh confirmation follows,
   under a new operation ID.
4. A concurrent final approval during start gives `ROOM_UNDER_REPAIR`. Alternatively,
   M3's post-create recheck finds the new source, with no unprotected gap.
5. A lost POST response or an M2 restart is recovered by status read or replay, with
   exactly one M1 release. A `404` after an uncertain POST leads to the identical
   resend or fresh confirmation.
6. The technician's session expires after the intent is recorded. The M2 worker
   finishes, and M3 recovers the status under the Q4 rule.
7. Refusals with no mutation:
   - wrong or missing service token;
   - a student or another technician;
   - a technician not assigned to the ticket (M3's check, because M2 trusts M3 here);
   - a ticket and room mismatch;
   - a window not covered by protection;
   - a password change required.
8. M1 is unavailable during the release. The operation stays `pending` with the
   protection retained, and ticket cancel or abort follows the §7 option and invariant.
9. During a pending operation the ticket is reassigned. The status stays readable with
   the service credential, and the new technician's resend needs a fresh preview.
10. Notifications: affected teachers get one classroom cancellation notice, and
    displaced seat holders get no no-show penalty. This depends on D notification delivery.
11. Deployment: M2 runs in the shared compose stack with
    `M2_M1_REPAIR_CANCEL_SUPPORTED=true` against M1 at or after `f59fbb4`. With the
    flag on but an older M1, the operation stays `pending` instead of succeeding.

## Open decisions for Natalia and Ayman

1. Accept the field and error contract in §2–§3, including the added result fields and
   the M2 error-code names.
2. Make `expected_conflict_token` mandatory for M3 on every page after the first (§4).
3. The fresh-confirmation rules in §5, including that a removed application requires
   fresh confirmation.
4. Retention and escalation (§6): at least 90 days, no purge, and escalation after three
   failed worker attempts.
5. The abort option (§7): B is recommended, or A.
6. Whether an identical replay from a different technician returns the stored result (§2).
7. Ayman: agree to the Q3 binding in §9, under which M2 trusts M3's assignment check.

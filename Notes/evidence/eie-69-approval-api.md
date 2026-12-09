# EIE-69 local verification

D implementation on `feature/EIE-69-m2-approval-policy`, based on main `2677034`. Uncommitted, awaiting Herman's acceptance. See the [API contract](../../Project/contracts/d-m2-approval-api.md) and [EIE-48 credential note](../decisions/eie-48-service-authentication.md).

## 9 December 2026: reconciliation with the EIE-48 decisions

Changes: policy reads became service-only (`X-Service-Token`, `D_M2_SERVICE_TOKEN`) and gained `policy_revision`. Rooms default to one stage. Teachers get `classroom.application.submit` instead of a policy-read grant. Stage 2 authority depends on the live campus assignment, not the room's current stage count. The authority check requires the M2 service token as well as the approver's session.

- **Red.** With the updated tests and the old implementation, 19 of 37 approval and database tests failed for the intended reasons: missing service authentication and revision, the unconfigured-room 404, the old teacher grant, and the stage 2 denial after a policy change.
- **Green.** All 83 D tests passed against an isolated PostgreSQL 17.11 container (port 55469, removed afterwards). This includes migration replay from empty and from `0002`, seed reruns, and the browser tests. Ruff lint and format, `uv pip check` and `scripts.export_contract --check` passed. The OpenAPI contract was regenerated.
- **Deliberate defects**, each restored and rerun green (24 passed):
  - Matching any room assignment for stage 1 failed the scope and revocation tests.
  - Requiring the current policy to include stage 2 failed the policy-change test.
  - Accepting any service token failed all six credential tests.
- **HTTP smoke test.** Uvicorn on loopback, migrated and seeded twice. Policy read with the service token: `200`, `[1,2]`, revision 1. Without it, or with only a teacher session: `401 SERVICE_UNAUTHENTICATED`. The room approver passed stage 1 and the campus approver passed stage 2 (`200`). The room approver got `403` for stage 2. A missing session got `401 UNAUTHENTICATED`. After changing the room to one stage, the policy returned `[1]` with revision 2 and the campus approver still passed stage 2. The server log did not contain the token.

Decisions confirmed afterwards on 9 December, with the M2 side from the EIE-71 worktree, and recorded in the contract:

- The policy read stays service-only.
- Token names and `401 SERVICE_UNAUTHENTICATED` are accepted, with no overlap rotation.
- `policy_revision` increases when the stage count or campus changes.
- Queues use one authority check per room and stage; D adds no scope-listing endpoint.
- A room or time edit restarts at stage 1 with a new snapshot of the current policy.
- Approver read access, including history, is checked live, so revocation removes it at once. This also applies to completed applications, through M2's `GET /api/v1/applications?room_id=&stage=&include_completed=true`.
- Campus approvers see only requests whose stages include stage 2.

These changed documentation only; no code changed after the checks above.

Not verified: a live M2 caller (PR #17), the M2 relay and the calendar, which are not built yet, and GitHub CI.

## 9 December 2026: same-origin M2 relay

- **Tests.** `tests/test_classrooms_relay.py` adds 15 cases against a stand-in M2 on a real socket. The full D suite passed (98 tests, isolated PostgreSQL 17.11). Ruff, `uv pip check`, OpenAPI export and `--check` passed. The relay routes are excluded from the public OpenAPI, like the M1 and M3 relays.
- **Deliberate defects**, each restored and rerun green (15 passed):
  - Forwarding browser cookies failed the credential test.
  - Skipping CSRF on `PUT` failed two tests.
  - A catch-all route instead of the allowlist failed all six allowlist tests.
  - Passing every M2 `5xx` through failed the error-mapping test.
- **Live path.** Three local processes on loopback against one disposable PostgreSQL container:
  - D from this worktree.
  - M1 and M2 from copies of the EIE-71 worktree (`5f522e7` plus its uncommitted changes), placed in a scratch directory.
  - M2 used a scratch-only HTTP `RoomPolicy` that called D's approval endpoints with the M2 service token and the request's bearer. M2 has no real D client yet.

  All 31 checks passed, with every browser call going through D's relay with cookies and CSRF:
  - A teacher submitted to room 101 and to the two-stage room 201. The room approver approved stage 1. For 201 the campus approver approved stage 2.
  - After room 201 moved to one stage, a stored `[1,2]` request was still approved at stage 2. A new submission finished at stage 1, and the campus approver could not read it.
  - `include_completed` history matched each application's stored stages and the approver's live assignments. Revoking the campus assignment, then one room assignment, removed history and detail access (`403`/`404`).
  - The teacher edited a request (`PUT`), withdrew one and listed their own.
  - Refusals: no session `401`, bearer only `401`, missing CSRF `403`, foreign Origin `403`.
  - M1 held four active `M2_APPROVAL` restrictions for the four approved applications.
  - No service token appeared in the D, M1 or M2 logs.

## 26 November 2026: first draft (superseded)

Teacher-session policy reads and a stage 2 check tied to the current policy. 73 tests passed. The exact-room deliberate defect was caught. Both behaviours were replaced on 9 December.

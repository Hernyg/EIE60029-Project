# EIE-48 cross-service authentication proposal

Owner: Herman (D). Herman recorded the D–M2 decisions on 9 December ([EIE-48 comment](https://linear.app/eie60029-group-7/issue/EIE-48/agree-api-contracts-and-integration-rules#comment-64339c39-7251-421c-a758-bd0cb1daa89c)); the exact headers and scopes in the [D–M2 contract](../../Project/contracts/d-m2-approval-api.md) await Natalia's confirmation. The M3 rows remain proposals. Reviewers: Natalia (M2) and Ayman (M3). Javid reviews changes affecting M1. See [EIE-48](https://linear.app/eie60029-group-7/issue/EIE-48) and [EIE-69](https://linear.app/eie60029-group-7/issue/EIE-69).

## Recommended credential handoff

For new user-initiated service endpoints, send `X-Service-Token: <caller-to-destination secret>` and `Authorization: Bearer <current D session>`. Provision a different random secret for each caller and destination. The destination verifies the service credential and limits it to the permitted routes. D validates the live session. A destination outside D resolves the actor with D's `GET /api/v1/auth/me` and enforces its own business permissions. The browser uses D's same-origin cookie and existing CSRF flow. The server passes the current actor's bearer credential only over the internal call. Keep credentials out of URLs, payloads, logs and persisted jobs; use TLS outside isolated local development. `X-Acting-User` is audit context on the existing M1 interface.

| Call | Caller credential | Actor and authorization |
| --- | --- | --- |
| M2 → D policy read | `M2_D_SERVICE_TOKEN` in `X-Service-Token`, scope `classroom.approval_policy.read` | Service only; no user session. Eligibility to apply is the teacher's separate `classroom.application.submit` permission, which M2 reads from `/auth/me`. |
| M2 → D current approver check | Same M2 → D secret, scope `classroom.approval_authority.check` | The deciding approver's own D session, with `classroom.approval.decide` and a current assignment to the room for stage 1 or to the campus D's catalogue records for the room for stage 2. D does not consult the room's current stage count. M2 obtains room and pending stage from its saved application and handles self-approval and stage order. |
| M2 → D working-day calendar | Same M2 → D secret, scope `calendar.working_days.read` (reserved) | Service only. Not yet implemented. |
| M3 → M2 conflict preview and cancellation submission | `M3_M2_SERVICE_TOKEN` in `X-Service-Token`, restricted to repair coordination | The assigned technician's current D session. M3 verifies the assignment and human confirmation. M2 validates the actor, repair, room, interval, and confirmation evidence against the producer contract. Cancellation also requires verifiable M3 protection and current M2 application versions. Natalia and Ayman still need to agree how M2 verifies the repair-to-actor binding. |
| M3 → M2 recovery | Same M3 → M2 secret | Proposed service-only read of a durable cancellation operation owned by that caller, after the original user-authorized request. Return its status and results for recovery. A delayed job without a current user session cannot initiate a fresh cancellation. Status exposure and operation retention require M2 review. |
| M2/M3 → M1 restrictions | Existing `Authorization: Bearer <M2_M1_SERVICE_TOKEN or M3_M1_SERVICE_TOKEN>` | Existing `X-Acting-User` on writes supports attribution. M1 enforces service/source ownership. Any move to verified actor sessions needs Javid's review and a compatibility plan for asynchronous release and recovery. |

Use 401 when a required credential is missing or invalid, 403 when an authenticated caller or actor lacks access, and 503 when a required authority service is unavailable. A denied or unavailable check stops the dependent state change. Logged operational IDs and actor IDs provide attribution without including credentials.

## Approval policy changes during an application

Decided 9 December. Rooms default to one stage. M2 stores the ordered stages and D's `policy_revision` when the teacher submits and keeps them if the room policy later changes. New submissions use the current policy. D checks only the approver's live permission and room or campus assignment, so a room moving to one stage does not block stage 2 of an existing request. D owns campus mapping and scoped assignments.

## Remaining D dependencies

| Dependency | Next review or verification |
| --- | --- |
| Notifications | D to confirm delivery channel, event/recipient contract and retry/deduplication behavior with producers. Producers own business events and retain stable event IDs across retries. |
| Shared audit ingestion | D to confirm authenticated ingestion, actor/source attribution, stable event IDs, access, redaction and retention. Existing D login audit is local to D. |
| Seat-reference validation | D and Javid to agree a catalogue lookup for opaque seat IDs, room membership and activation. D owns master data and M1 owns time-dependent availability. |
| Setup verification | Track the independent teammate setup trial under [EIE-50](https://linear.app/eie60029-group-7/issue/EIE-50). |
| Stack, scope, architecture, data model and TDD/review | Track owner sign-off and evidence through [shared decisions](../decisions/shared-decisions.md) and the [implementation plan](../meetings/implementation-plan.md). The current Linear statuses need verification. |
| Portal polish | Team backlog. [EIE-70](https://linear.app/eie60029-group-7/issue/EIE-70) |

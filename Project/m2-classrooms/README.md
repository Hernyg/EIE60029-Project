# M2 classrooms

Owner: Natalia. Backend MVP: EIE-71. [M2 requirements](../../Notes/requirements/m2-room-booking.md)

M2 stores whole-room applications, stage deadlines, decision history and M1 restriction
references in its own PostgreSQL schema. Pending applications hold no seats. After each
required stage is approved, M2 uses M1's atomic `reject` conflict mode to protect the room
without displacing seat bookings.

For new applications, M2 snapshots the verified required approval stages (`[1]` or
`[1, 2]`) and D's per-room `policy_revision` at submission or a room/time edit. It
checks the approver's current room- or campus-scoped authority before each decision.
Without `M2_D_SERVICE_TOKEN`, the default D policy boundary remains unavailable
and fails closed.

## Run locally

Use Python 3.13, uv and a dedicated PostgreSQL database. From `Project/m2-classrooms`,
one disposable local setup is:

```sh
docker run --rm -d --name campus-m2-postgres \
  -p 127.0.0.1:55433:5432 -e POSTGRES_USER=m2 \
  -e POSTGRES_PASSWORD=m2-local -e POSTGRES_DB=m2 postgres:17
uv sync --python 3.13
export M2_DATABASE_URL='postgresql+psycopg://m2:m2-local@127.0.0.1:55433/m2'
uv run alembic upgrade head
uv run uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8003
```

Open [Swagger UI](http://127.0.0.1:8003/docs), or call `/health/live` for process liveness
and `/health/ready` to check PostgreSQL. To connect the producer services, use the
[D setup guide](../d-shared/README.md) and [M1 setup guide](../m1-reservations/README.md).
Export `M2_D_BASE_URL` and `M2_M1_BASE_URL` if their addresses differ from
`http://127.0.0.1:8000` and `http://127.0.0.1:8001`. Set `M2_M1_SERVICE_TOKEN`
to the same value that M1 receives as `M1_M2_SERVICE_TOKEN`. For separate migration
and runtime users, set `M2_MIGRATION_DATABASE_URL` and grant the runtime user schema
usage, select/insert/update on `m2.applications`, insert on `m2.application_events`
and usage on its ID sequence.

When running D from Herman's unmerged EIE-69 branch, set `M2_D_SERVICE_TOKEN`
on the M2 server to the same secret D receives as `D_M2_SERVICE_TOKEN` (at least
32 characters). M2 sends it only as `X-Service-Token` to D's approval-policy and
approval-authority endpoints. Authority requests also forward the current user's
D bearer session. Neither credential is stored in application records or sent to
the browser. Without the token, M2 returns 503 for policy-dependent actions.
Production use also requires D's same-origin browser relay, the approved working-day
calendar provider and a production deadline calculator; the built-in elapsed-hour
calculator is development-only. The `create_app(policy=...)` injection remains for
isolated tests. A generic administrator role grants no approval privilege, and
self-decisions are refused.

## HTTP endpoints

All application routes use `Authorization: Bearer <D session token>`. Use
RFC 3339 start/end values with offsets.

| Method and path | Request and behavior |
| --- | --- |
| `POST /api/v1/applications` | `room_id`, `starts_at`, `ends_at`, `purpose`. Create at level 1. |
| `GET /api/v1/applications` | List own applications. `room_id` and `stage` together select an authorized approval queue, excluding the applicant's own submissions. Adding `include_completed=true` returns that room's history for the stage: applications, pending or completed, with a verified snapshot requiring that stage (same newest-first order; current authority is checked for every returned item, and a revoked approver gets 403). Supports `limit` and `offset`. |
| `GET /api/v1/applications/{id}` | Read your own application, or any application (pending or completed) for which you hold a current assignment for one of its required stages. |
| `PUT /api/v1/applications/{id}` | Applicant-only edit of a pending request: `room_id`, `starts_at`, `ends_at`, `purpose` and required `expected_version`. A room or time change restarts approval at stage 1 with the current policy and a new deadline; a purpose-only change keeps the stage and deadline. Refused (409) once a final approval attempt or terminal action exists. |
| `GET /api/v1/applications/{id}/events` | Paginated history under the same read rule as details. |
| `POST /api/v1/applications/{id}/approve` | JSON with the expected `stage` (1 or 2). Final approval requires confirmation of the M1 restriction. |
| `POST /api/v1/applications/{id}/reject` | JSON with expected `stage` and a nonblank `reason`. |
| `POST /api/v1/applications/{id}/withdraw` | Applicant-only request for a pending application or an approved booking before it starts (`409 BOOKING_STARTED` from the start time). The current policy provider must explicitly permit it. |

M1 conflicts return 409 with the producer's conflict code. An uncertain restriction
write returns 503 unless M1 confirms exactly the attempted restriction via status
lookup. If the application is still at the same stage, the same authorized approver
can retry with the same stage and M2 reuses the persisted attempt ID. If the request's
outcome was lost, retrieve the application to check its state. Rejection,
withdrawal and expiry fence or release only the associated `M2_APPROVAL` record.
When a DELETE response is lost, M2 checks M1's source-owned restriction status and
accepts only a matching released record and reason. When release cannot be confirmed,
the API exposes the requested terminal transition
in `pending_action` and the worker retries it. The worker also expires pending
stages after 24 hours. `M2_SWEEP_SECONDS` defaults to 60, and zero disables the
worker. `M2_TIMEOUT_ACTOR_ID` labels automatic actions in the local audit and M1 write.

### Lifecycle policy groundwork

`app/deadlines.py` defines deadline-calculator and working-calendar interfaces.
An approved calendar provider must return explicit, timezone-aware working
intervals for each requested date: an empty list means a confirmed non-working
day; missing data fails closed. This can represent holidays and make-up
workdays without assuming that weekends are always closed. The calculator is
injected through `create_app(deadline_calculator=...)` and used when an
application enters stage 1 or stage 2. An unavailable or invalid deadline
returns `503 DEADLINE_UNAVAILABLE` and rolls back that stage entry. The default
remains **24 elapsed hours for development only**; no D working calendar is
configured and this default is not the approved production expiry policy.
Herman has named D as the source of Fudan's official working-day calendar,
including holidays and make-up days, and clarified 24 working hours per stage
in Asia/Shanghai. The available D API and OpenAPI expose no calendar route.
`WorkingCalendar.intervals_for(day)` is M2's fail-closed adapter boundary;
no D URL, holiday list, weekday fallback or working-hours deployment setting
has been invented. M2 needs Herman to publish:

- A route and service authentication for authoritative calendar days or ranges,
  with `Asia/Shanghai` dates, explicit working intervals (or an agreed
  definition of hours counted on each working day), and an explicit closed-day
  result distinct from missing data.
- Coverage sufficient to calculate the entire 24-working-hour deadline,
  including official holidays and make-up workdays; a source revision or
  effective date and rules for calendar changes after a deadline is stored.
- Failure, caching and retry semantics. An unavailable or incomplete answer
  cannot be treated as an ordinary non-working day or as permission to expire.

Application versions are checked under a row lock for decisions and edits, and
earlier decisions remain in append-only application events (`edited` or
`edited_restarted`; old/new field values are not yet recorded). Approver read
access is checked against D's live assignment on each request, so a revoked
assignment removes access to the queue, details and history. Each transition
re-reads the clock after the authority check; a stage that expired meanwhile is
recorded as expired and does not advance or start a new deadline. Withdrawal still requires an
explicit injected `RoomPolicy.can_withdraw` decision; the default policy fails
closed. When an M1 release is uncertain, M2 retains
`pending_action=withdrawn` and retries the source-specific release before
recording withdrawal as complete. An approved booking can be withdrawn only
before its start time, re-checked after the policy call; an intent recorded before
the start is still completed by retry or the sweep afterwards.
An applicant with the same authorized withdrawal intent may retry with the
original `expected_version` after an uncertain M1 response; M2 does not create
a second intent or audit event. M1's documented DELETE returns 204 and leaves
a release tombstone even when its source key did not exist. This fences a late
approval write and confirms either no hold or release of that attempt. A
timeout, unknown GET result or unconfirmed DELETE keeps withdrawal pending.
An application with an unconfirmed M1 attempt cannot be edited; withdraw it instead.

Revision 0004 adds a nullable `required_stages` array with a constraint allowing only
`[1]` or `[1, 2]` for known snapshots. It does not assign stages to pre-existing rows:
their values remain `NULL` because their original room policies were not recorded.
Revision 0005 adds nullable positive `policy_revision` without backfilling history.
Known-stage legacy rows with a NULL revision keep their stored stages; rows without
verified stages still fail closed for approver reads and decisions. A later room-policy
change does not rewrite an existing application's snapshot.
Approval and rejection of such rows return `503 APPROVAL_STAGES_UNAVAILABLE` after
authorization and version checks. Existing expiry and authorized withdrawal remain
available, including M1 release recovery. A verified migration or explicit review of
historical records is needed before those rows can receive further decisions. M2 does
not disclose those rows to approvers through the queue, details, or history; the applicant
can still read their own record. M2 does not refresh a stored stage count when a room
policy changes; any additional handling of pending applications after a policy change
still needs team agreement.

## Integration limits

- M2 checks for active repair protection through the public M1 preview and relies on M1's
  locked restriction creation to reject final approval if a repair won the race. M3 can see
  active M2 restrictions in its existing conflict preview. The three repair coordination
  routes below implement the EIE-48 proposal behind a fail-closed authorization boundary.
  The final M2-M3 wire contract remains under review. The default deployment
  cannot use these routes without an M3 service token and a coordination secret;
  cancellation additionally requires explicit M1 repair-release support. See the [M3 API](../contracts/m3-api.md)
  and [coordination proposal](../contracts/m2-m3-repair-coordination-proposal.md).
- Decisions, attempts, and terminal transitions are audited locally. Shared D audit
  ingestion and notification delivery are pending producer contracts.
- The backend is served directly by M2. A D browser proxy for M2 has no public contract.

### Repair coordination boundary

Herman's EIE-48 authentication direction uses `X-Service-Token`, configured on M2 as
`M2_M3_SERVICE_TOKEN`. Conflict previews and cancellation commands also require the
technician's current D session in `Authorization: Bearer`. M2 verifies it through D
`/auth/me`, requires the `technician` role and does not persist the session. M2 relies
on M3 to verify that technician's assignment to the ticket, room and repair window;
this binding still needs Ayman's agreement. M2 independently requires matching active
`M3_REPAIR/{ticket_id}` protection in M1 before releasing its own restriction.
Operation-status reads require only the M3 service token, allowing recovery after the
technician's session expires. A missing M3 service token fails with 503
`REPAIR_AUTHORIZATION_UNAVAILABLE`, even if the coordination secret is also missing.
Configure `M2_COORDINATION_SECRET` privately for conflict tokens. Keep
`M2_M1_REPAIR_CANCEL_SUPPORTED=false` until the deployed M1 version and full workflow
are verified; this is the default. `create_app(repair_authorizer=...)` remains available
for explicitly injected test verifiers. The M3 service token is refused on other M2
routes. The proposed wire fields and abort behavior are not yet final.

| Method and path | Proposed request and response |
| --- | --- |
| `GET /api/v1/repair-coordination/conflicts` | Query required `ticket_id`, `room_id`, `starts_at`, optional `ends_at`, `limit`, `offset`. Returns affected application IDs, versions, states, approval attempt IDs, periods, total and a ticket-bound `conflict_token`. |
| `POST /api/v1/repair-coordination/cancellations/{operation_id}` | JSON `ticket_id`, `room_id`, `starts_at`, optional `ends_at`, `m3_restriction_id`, `applications` (ID, version, attempt ID), `conflict_token`, `reason`. Returns durable `pending` or `confirmed`, the ticket and protected window, creation and confirmation times, and per-application results. |
| `GET /api/v1/repair-coordination/cancellations/{operation_id}` | Returns the same durable result after a lost response or restart. |

The POST requires an active matching M3 restriction in M1's preview, a fresh
conflict token and the exact application/version/attempt set. M2 records the
intent and audit event before releasing only its `M2_APPROVAL/{attempt-id}`
restriction with reason `M2_REPAIR_CANCELLED`. An uncertain release remains
pending; the background worker retries only while M3 protection remains
visible. The normal expiry worker does not complete repair cancellations.
The operation is idempotent for an identical payload and rejects changed
payloads under the same ID. This local design still needs Natalia/Ayman's final
field and response review, plus operation-retention and repair-abort decisions,
before an end-to-end M3 integration is claimed.
The [7 December consumer-review proposal](docs/repair-coordination-consumer-review.md)
documents page-token checks, current response fields, errors and open decisions.

[Verification commands](tests/README.md) cover schema migration, workflow and optional
live D/M1 acceptance. Select a room in the existing preview to inspect the catalogue ID
that the picker submits when mounted inside a form.

## Try the room picker

Start D using the [local setup guide](../d-shared/README.md). From `Project/`, copy the preview assets into the running local D container:

```powershell
docker compose cp m2-classrooms/app/room-picker.js d:/service/app/static/room-picker.js
Get-ChildItem m2-classrooms/preview -File | ForEach-Object {
  docker compose cp $_.FullName "d:/service/app/static/$($_.Name)"
}
```

Log in with the demo teacher account, then open [the room picker preview](http://127.0.0.1:8000/static/room-picker-preview.html) on that same origin. Selecting a room shows the ID that the form receives.

Run the picker tests from the repository root with Node.js 22:

```powershell
node --test Project/m2-classrooms/tests/room-picker.test.mjs
```

## Reviewing a current application

Detail and list responses include `version`. Include its value as `expected_version`
alongside `stage` when approving or rejecting. M2 checks it under the application row
lock before recording the decision or contacting M1. A stale review receives
`409 STALE_APPLICATION`. Fetch the application again and review its current state.
Withdrawal also accepts an optional JSON body with `expected_version`. An owner can
repeat a completed withdrawal idempotently. Existing stage-only decisions and bodyless
withdrawals retain their original behavior.

Revision 0002 establishes version 1 for existing records. Starting a restriction attempt,
recording a release intent and completing a transition each advance the application
version. New audit events carry the resulting version. Earlier events retain their original
timestamps and ordering without an inferred revision.

The room picker preview reads D's catalogue and supplies the selected room ID. The
teacher application form exists, but its production D browser bridge remains outstanding.
Editable fields, eligible stages and approval restart behavior still require team agreement
under EIE-52.


## Classroom application interface

The [classroom application preview](preview/classroom-applications.html) uses the
existing plain HTML, CSS and JavaScript stack and the M2 room picker. It shows the
application form, overview, details and decision history. Only active rooms offering
`whole_room` booking appear in the picker. The form validates the selected room,
start/end times and purpose before making a request.

For a complete **synthetic teacher preview**, run `python3 -m http.server 8765`
from `Project/m2-classrooms` and open
`http://127.0.0.1:8765/preview/classroom-applications-demo.html`. It injects
sample catalogue, application and history responses; no D or M2 service or
credential is used. Reviewers can select a room, load the next room page,
submit a request, open details, and load the next overview and history pages.
The preview also supports `?scenario=empty`, `denied`, `service`,
`detail-service`, `history-service`, `conflict`, `closed`, `rooms-empty`, and
`rooms-denied` to reproduce empty, authorization, retry, conflict, closed-room
and catalogue states. Use `?scenario=race` to
check rapid detail selection. These scenarios simulate API responses and do
not verify production authentication, persistence or M1 restrictions.

To view the preview on D's authenticated origin, start D using its local setup guide.
From `Project/`, copy the M2 assets into the local D container:

```sh
docker compose cp m2-classrooms/app/room-picker.js d:/service/app/static/room-picker.js
docker compose cp m2-classrooms/app/classroom-applications.js d:/service/app/static/classroom-applications.js
docker compose cp m2-classrooms/preview/classroom-applications.html d:/service/app/static/classroom-applications.html
docker compose cp m2-classrooms/preview/classroom-applications-preview.js d:/service/app/static/classroom-applications-preview.js
docker compose cp m2-classrooms/preview/classroom-applications.css d:/service/app/static/classroom-applications.css
```

These are copied assets. After changing M2 JavaScript or CSS, copy the updated
files again and hard-refresh the D-hosted preview; an older CSS copy can still
show the previous error-colored submission notice.

Sign in on D, then open
[the application preview](http://127.0.0.1:8000/static/classroom-applications.html).
D's `GET /api/v1/rooms` supplies room choices. The preview leaves submission and
the overview disconnected because D currently has no classroom application bridge,
and the D browser session cookie cannot be sent to M2's bearer-only API by this page.
It does not request a token from the user or store a bearer credential.

The reusable `mountClassroomApplications(root, { request, roomRequest })` controller
accepts an authenticated `request(path, options)` function and calls M2's real
create, list, detail and events endpoints, and exposes client calls for edit and
withdrawal, and an approver room-history call. `roomRequest` calls D's room catalogue. Entered times are campus time
(Asia/Shanghai) whatever the device time zone, and displayed times are labelled
Shanghai time.
An approved D same-origin proxy can supply these functions after its contract exists.
The controller handles 401, 403, 409, stale-version, 422 and 503 responses. It does
not yet render withdrawal or editing controls.
It offers retry controls after failed overview, detail or history requests and
shows room-specific validation messages when M2 supplies them.
Run `node --test tests/room-picker.test.mjs tests/classroom-applications.test.mjs`
to check the picker and API request handling.

## Approver interface

The [approver dashboard](preview/approver-dashboard.html) uses the same plain
HTML/CSS/JavaScript components and M2 client. It selects a catalogue room and
approval stage, loads the M2 room/stage queue, and shows applicant, period,
purpose, status, deadline and decision history. Approval and rejection submit
the displayed `version` as `expected_version`; rejection requires a reason.
The queue response is the server's current permission check for that room and
stage. The dashboard shows decision controls only for a detail retrieved from
that queue while it is still pending and before its deadline. M2 independently
rechecks authorization and application state on every decision. An applicant's
own application is excluded from the approver queue even if the actor has a
room-scoped permission. After a decision, the dashboard reloads the queue and
attempts to refresh details; an approver may lose read access when the
application leaves their stage, so the decision response remains visible.

For a data-only local preview, use the same local server and open
`http://127.0.0.1:8765/preview/approver-dashboard.html`.
The preview injects synthetic applications and simulated API responses. It
supports queue selection, stage 1 and stage 2 approval, and rejection with a
reason. It uses no campus credentials and makes no live M2 or D requests. The reusable
`mountApproverDashboard(root, { request, roomRequest })` accepts authenticated
request functions once D provides its browser-to-M2 bridge. Without `request`,
the queue and decision controls are disabled. D's current browser contract
has no M2 proxy, and M2's default room-policy provider returns 503 until D's
room approval policy and scoped assignments can be verified. The dashboard
does not infer authority from browser roles or expose a service token.

Run `node --test tests/room-picker.test.mjs tests/classroom-applications.test.mjs tests/approver-dashboard.test.mjs`
to check the frontend request and gating behavior.

# EIE-60: Shared foundation proposals

**Status:** Herman's proposals awaiting team review; not an approved contract or implemented system.  
**Prepared:** 29 October 2026; completed for review 3 November 2026
**Task:** [EIE-60 — Prepare shared foundation proposals for Thursday](https://linear.app/eie60029-group-7/issue/EIE-60)

This meeting proposal records Herman's answers for local setup, identity and the room/seat catalogue. It supplements the [shared decisions](shared-decisions.md) (SH-01–SH-09) and [architecture proposal](architecture-proposal.md); it does not replace the requirements baseline. The earlier web-frontend proposal differs from the Mini Program choice below. Reconcile those documents after team review rather than treating this as team consensus.

Use the [assignment](../assignment/assignment-brief.en.md) and existing [M1](../requirements/m1-seat-booking.md), [M2](../requirements/m2-room-booking.md) and [M3](../requirements/m3-repairs.md) requirements when reviewing. Unresolved policies in those documents remain open.

## 1. Local development setup — SH-01, SH-02

| Area | Herman's selection | Reason / consequence |
| --- | --- | --- |
| Backend | Four Python/FastAPI services: D, M1, M2, M3 | Matches module ownership and provides real network integration; network failures need explicit handling |
| Database | One PostgreSQL instance per environment, separate module schemas and restricted credentials | Shared infrastructure with enforced data ownership; no cross-module database access |
| Database code | SQLAlchemy and Alembic, with each module owning its migrations | Versioned schema evolution and replay from an empty database |
| Local runtime | Docker Compose starts all four backends, PostgreSQL and a development email inbox | Repeatable local environment without waiting for cloud access |
| Frontend | WeChat Mini Program, run separately in its development tools | Selected interface; initial login uses number and password |
| Notifications | Email; capture messages locally during development | Verify reminders/cancellations without sending real mail |

Each teammate runs an independent local environment with synthetic seed data. Keep database storage persistent during normal development; document an explicit test-data reset procedure. Seed scripts must be idempotent and separate from migrations. Configure development reload for the backends; production must use deployment-specific settings instead.

Proposed startup sequence: configure local environment values, start PostgreSQL/email capture, apply each module's migrations, load synthetic seeds, start backends, then connect the Mini Program development client. Candidate versions are listed below. Executable commands, lockfiles and configuration files will be supplied and verified with the starter in EIE-50; none are implemented by this document.

Ownership remains D/Herman, M1/Javid, M2/Natalia and M3/Ayman. D owns identity and catalogue definitions. M1 owns time-dependent availability. M2/M3 call M1's public APIs for blocks/outages; all modules consume D through public interfaces. Four services can run on one computer and do not imply four servers.

Alternative considered: two deployments would reduce running components but combine three owners' applications. Herman selected four services for clearer independent ownership. Frontend ownership and D support/fallback still need team agreement.

### Proposed versions and dependency tooling

The following is Herman's candidate baseline as of 3 November 2026, not a tested dependency lock or team-approved stack. Release availability was checked against upstream documentation and package metadata. The starter task must resolve dependencies, verify installation and exercise the real database before treating this combination as compatible.

| Component | Candidate | Reason / verification still needed |
| --- | --- | --- |
| Python | 3.14.10, standard GIL build | Maintained release with Windows tooling; verify all chosen dependencies in local and container environments |
| FastAPI | 0.162.0 | Current checked release; review its release notes and validate request/error behavior in the starter |
| PostgreSQL | 17.11 | Supported major series; use the same patch in local/test/production and verify migration replay and restricted schema access |
| SQLAlchemy | 2.1.6 | Database mapping and transactions; keep business/data ownership inside each service |
| Alembic | 1.20.1 | Versioned migrations; each service owns its migration history |
| PostgreSQL driver | Psycopg 3.3.7 | Proposed SQLAlchemy driver; validate installation and connection behavior on the team's platforms |
| Dependency tool | uv 0.13.7 | One service-local `pyproject.toml` and committed `uv.lock` per backend; use a shared reviewed baseline without importing another service's implementation |
| Development email | Mailpit 1.33.0 | Capture synthetic mail locally; default SMTP 1025 and browser inbox 8025; no real student mail |
| Local orchestration | Docker Compose v2 plugin | One environment starts four backends plus PostgreSQL and Mailpit; record a tested plugin/Engine version and exact image digests in EIE-50 |

Pin these candidates and transitive dependencies only after the starter verifies them; review security updates through ordinary PRs. Do not use floating `latest` images in delivered environments. The Mini Program development tool/AppID and frontend owner remain review items; no npm wrapper or frontend framework is assumed. The temporary plain HTML client discussed on 30 October is an MVP option, not a replacement for the Mini Program direction.

Sources checked 3 November 2026: [Python release](https://www.python.org/downloads/release/python-31410/), [FastAPI release notes](https://fastapi.tiangolo.com/release-notes/), [PostgreSQL 17](https://www.postgresql.org/docs/17/) and [support policy](https://www.postgresql.org/support/versioning/), [SQLAlchemy 2.1](https://docs.sqlalchemy.org/en/21/), [Alembic](https://alembic.sqlalchemy.org/en/latest/), [Psycopg metadata](https://pypi.org/pypi/psycopg/3.3.7/json), [uv release](https://github.com/astral-sh/uv/releases/tag/0.13.7) and [lockfile guidance](https://docs.astral.sh/uv/concepts/projects/sync/), [Mailpit release](https://github.com/axllent/mailpit/releases/tag/v1.33.0) and [installation](https://mailpit.axllent.org/docs/install/). These sources establish release/tool information, not successful project integration.

## 2. Identity proposal — SH-03

| Decision | Proposed behavior |
| --- | --- |
| Provisioning | Admin-created accounts; synthetic accounts for development/demo |
| Login identifier | Students and TAs use their student number; teachers/staff use their staff number |
| Multiple roles | One account can hold several roles; a TA retains one student-number login with both student and teacher roles |
| Password reset | Admin issues a temporary password; change required at next login before normal business operations |
| Session duration | One week; exact implementation and expiry/refresh policy require technical review |
| Revocation | Design must support logout, account disabling and password-reset revocation; permission changes must not wait a week to take effect |
| WeChat | Number/password login first; verified WeChat linking is deferred |

Use a stable internal user ID distinct from the login number. Roles, department and scopes come from trusted server-side account records, never from fields a client submits to obtain privileges. Candidate rule: treat the login number as a string (preserve leading zeros), require it to be globally unique across student and staff accounts, and reject duplicate provisioning for administrator review rather than selecting an account or merging identities automatically. A TA retains one account with multiple roles. If the university actually reuses numbers across populations, revisit the login contract with an explicit account namespace in EIE-48; never guess which identity a password belongs to. Final number format and case/whitespace normalization require trusted university input.

Support configurable roles and permissions as required by the assignment. Include student, teacher, room administrator, operations administrator, repair staff and system administrator capabilities; exact permission names require consumer review. A role does not automatically bypass another workflow's eligibility rules.

**Scope proposal, not an assignment mandate:** room administrators manage assigned rooms; system administrators manage all rooms. Operations administrators view permitted reservation/statistics data. Which roles may approve M2 applications remains Natalia's workflow decision. Admin UI placement and ownership are unresolved.

### Illustrative identity API

All endpoint names, payloads, error codes, permission names and authentication details below are **draft examples for review**, not an approved OpenAPI contract. Example IDs/data are synthetic. A bearer token is shown only to illustrate credential transport; opaque versus signed tokens, storage, refresh, service authentication and revocation mechanisms remain undecided. Never log passwords or tokens.

Login request: `POST /api/v1/auth/login`

```json
{
  "identifier": "DEMO-STUDENT-001",
  "password": "<entered password>"
}
```

Successful response, `200`:

```json
{
  "access_token": "<session credential>",
  "token_type": "Bearer",
  "expires_in": 604800,
  "password_change_required": false,
  "user_id": "user-demo-001"
}
```

The example assumes one credential valid for seven days. If short-lived access tokens with refresh are selected, this shape and duration must change while preserving the agreed user-facing session length. Temporary-password login must provide only the access needed to change the password; its exact response remains open.

Invalid credentials, `401` (avoid revealing whether the account exists):

```json
{
  "error": {
    "code": "INVALID_CREDENTIALS",
    "message": "Invalid identifier or password."
  }
}
```

Current-user request: `GET /api/v1/auth/me`, with `Authorization: Bearer <session credential>`.

Example TA response, `200`:

```json
{
  "id": "user-demo-001",
  "identifier": "DEMO-STUDENT-001",
  "department_id": "department-demo-a",
  "roles": ["student", "teacher"],
  "permissions": ["seat.reserve", "classroom.apply"],
  "managed_room_ids": [],
  "password_change_required": false
}
```

This response helps the client present actions; each receiving backend must still enforce authorization using trusted information. It is not a client-supplied authorization proof. Include only necessary personal fields in consumer-facing responses.

### Proposed permission verification and denial example

For the first slice, propose opaque sessions stored and revocable in D. A receiving backend forwards the presented bearer credential to D's `GET /api/v1/auth/me` over a trusted server connection for each protected request, then evaluates its own action and resource scope against D's current user/permission response. It must not trust a client-supplied role list or forward arbitrary client headers as proof of service identity. This avoids stale permission caches initially, at the cost of a D network dependency.

Disabled/revoked/expired sessions return `401`; an authenticated user lacking the required permission or room scope receives `403`. If D cannot be reached, fail closed with `503` and no business write, rather than reporting the user as invalid or accepting cached client claims. Password-change-required sessions permit only the agreed account-recovery operations. EIE-48 must finalize the internal verification endpoint, service credential, transport, timeouts and temporary-password restrictions; this is a concrete review candidate, not an implemented security protocol.

Synthetic denial example: a student calls proposed `PATCH /api/v1/rooms/room-demo-101` with `{"active": false}`. D verifies the session but finds no `catalogue.room.manage` permission; response `403`:

```json
{
  "error": {
    "code": "PERMISSION_DENIED",
    "message": "You cannot manage this room."
  }
}
```

Expected observable outcome: room state stays unchanged, no cancellation requests or notifications are sent, and an authorized audit record identifies the denied action without storing the password or token. A room administrator with that permission but assigned only another room receives the same denial. The route and permission name are illustrative; administrative write contracts remain EIE-48 work.

## 3. Room and seat catalogue — SH-04

| Entity | Proposed fields / behavior |
| --- | --- |
| Room | Stable ID, building, name/number, ownership (department or university-wide), weekly hours, booking modes, active status |
| Opening hours | One opening/closing interval per weekday; days may be closed. Overnight hours and holiday exceptions deferred |
| Booking modes | Admin selects individual seats, whole-room booking, or both |
| Seat | Stable ID, room reference, seat number, outlet type and administrative active status |
| Outlet type | None, fixed outlet or power-track outlet |
| Capacity | Derived from registered seats; propose exposing total registered and active seat counts separately |

Department-owned study rooms remain restricted to their department's students for student seat booking. Candidate identifier rule: room and seat IDs are immutable, opaque strings issued by D; clients do not derive them from labels. Building/room labels and seat numbers may change without changing identity; seat number is unique within its room. Existing `room-demo-*` and `seat-demo-*` values are synthetic examples. Validate that opening times precede closing times, each weekday has at most one interval, department-owned rooms reference a known department, and seats reference a known room; reject invalid writes without partial changes. Final identifier encoding, administrative validation, time-zone convention and how ownership rules apply to other actors need consumer review. Administrative active status is not real-time reservability: M1 must also consider bookings, opening hours, classroom blocks and repairs.

### Illustrative catalogue API

Endpoints and payloads are review drafts. `Asia/Shanghai` is an explicit proposed schedule time zone for this campus project, not a previously agreed team convention. An empty weekday list means closed; one interval means open. Hours are local wall-clock times in that zone.

Room request: `GET /api/v1/rooms/room-demo-101`, with the agreed authenticated credential.

Response, `200`:

```json
{
  "id": "room-demo-101",
  "building": "Demo Building A",
  "number": "101",
  "name": "Study Classroom 101",
  "ownership": "department",
  "department_id": "department-demo-a",
  "time_zone": "Asia/Shanghai",
  "opening_hours": {
    "monday": [{"opens": "08:00", "closes": "22:00"}],
    "tuesday": [{"opens": "08:00", "closes": "22:00"}],
    "wednesday": [{"opens": "08:00", "closes": "22:00"}],
    "thursday": [{"opens": "08:00", "closes": "22:00"}],
    "friday": [{"opens": "08:00", "closes": "22:00"}],
    "saturday": [],
    "sunday": []
  },
  "booking_modes": ["seat", "whole_room"],
  "active": true,
  "registered_seat_count": 30,
  "active_seat_count": 28
}
```

Seat request: `GET /api/v1/seats/seat-demo-101-01`.

Response, `200`:

```json
{
  "id": "seat-demo-101-01",
  "room_id": "room-demo-101",
  "number": "01",
  "outlet_type": "fixed",
  "active": true
}
```

List/filter endpoints, pagination, not-found/permission errors and administrative write endpoints will be defined in EIE-48 after these fields are reviewed. The examples do not promise availability for a requested time.

## 4. Deactivation and notifications — SH-05, SH-06

Herman selected cancellation and notification rather than refusing administrative deactivation while bookings exist.

- Deactivating a room affects current/future individual reservations and whole-classroom bookings; pending classroom applications are closed. Preserve historical records and record the administrative cause.
- Notify affected users by email. Administrative cancellations must not create no-show violations or penalties.
- D requests changes through the owning modules' public APIs. It must not update M1/M2 database records directly. Owners must coordinate source records and prevent new bookings during the transition.
- Seat-only deactivation cancels affected seat reservations. Its effect on whole-room bookings/capacity needs explicit M2 agreement; do not silently treat a single inactive seat as a fully inactive room.
- This is administrative deactivation, not a replacement for M3's technician-confirmed repair workflow. Reconcile shared integration behavior with M3 without overwriting its requirements.

Request ordering, idempotency, partially completed cancellations, recovery after a service failure, notification retry/deduplication and what the admin sees while work is incomplete remain unresolved. Do not describe deactivation as atomically completed across services before this recovery contract exists. Reactivation must not remove independent repair/classroom restrictions or silently recreate cancelled bookings.

## 5. Open decisions for the team

| Topic | Review needed / owner |
| --- | --- |
| Versions and dependency tooling | Herman + all owners: review the candidate versions, uv lockfile approach and Mailpit choice above; EIE-50 verifies the resolved dependencies, platform installation and container pins |
| Sessions and service authentication | Herman + consumers: review the opaque-session/per-request D verification candidate; finalize credential storage, expiry, revocation, service authentication and failure behavior in EIE-48 |
| Account administration | Herman: review the globally unique login-string candidate; confirm university numbering constraints, temporary-password delivery/expiry and account/department maintenance |
| Scope and catalogue details | Herman + Javid: role scope, timezone, identifiers, administrative validation and opening-hour changes affecting existing reservations |
| Deactivation recovery | All owners: cancellation ordering, concurrent bookings, retries, partial failure and seat-only impact on M2 |
| Privacy and email | Herman + consumers: recipients, required account email, real delivery service, audit/notification retention and authorized visibility |
| Mini Program ownership | All owners: frontend owner(s), administrator/staff interfaces and development/network configuration |
| Huawei Cloud access | Workspace owner + Herman: exact service, separate teammate access, test/production environments and deployment permissions; reported access is not verified |
| WeChat prerequisites | Frontend owner: confirm Mini Program account/AppID and development-tool access separately; Huawei Cloud access does not establish this |
| First delivery and tests | All owners: select a small flow, acceptance criteria, test tools, CI gates and integration-test ownership |

## 6. EIE-60 preparation completion and review handoff

EIE-60 is complete in scope when concrete proposals and request/response examples are ready for review. It does not require runnable services or approval of every later design decision.

- [x] Local setup proposal covers service boundaries, database, migrations, frontend, candidate versions/tooling and startup order (section 1).
- [x] Identity proposal covers login, student/staff identifiers, roles, trusted permission verification and success/failure examples (section 2).
- [x] Catalogue proposal covers fields, stable identifiers, opening hours and room/seat responses (section 3).
- [x] Open choices have named reviewers and follow-up scope (sections 4-5).

The 30 October OBS transcript was inspected at 08:15-11:35: it supports the described setup direction and discusses a temporary HTML client, but does not review identity/catalogue details or prove all-owner sign-off. Transcript and summary are prepared separately on `docs/meeting-2026-10-30-obs`, pending human acceptance and PR review. On 3 November Herman confirmed that the current proposals are good and no change was recalled. This retains them as proposals ready for review; it does not invent other members' approval.

Review prompts: all owners review the candidate versions and service arrangement (EIE-45/46); Herman and consumers review the login uniqueness/session-trust candidate (EIE-47/48); Javid reviews catalogue validation and the distinction from availability (EIE-47/48); frontend owners reconcile the older web proposal with the Mini Program and temporary HTML direction (EIE-45/50). Record actual decisions, objections and review dates in the existing tasks, without duplicating the baseline.

### Follow-up review, outside EIE-60's preparation gate

- [ ] All owners review setup and boundaries; note reasons and objections.
- [ ] Consumers review identity and catalogue examples; finalize contracts in EIE-48.
- [ ] Agree recovery before implementing destructive administrative workflows.
- [ ] Update SH-01–SH-09 and the architecture proposal after agreement; retain unresolved items.
- [ ] Choose the first implementation task with a requirement ID, owner, reviewer and observable acceptance criteria.

Proposed verification for implementation: valid/invalid login; TA multi-role behavior; forced password change; seven-day session expiry and revocation; scoped permission denial; weekly closed-day handling; catalogue versus reservability distinction; deactivation cancellation/notification without no-shows; cross-service partial-failure recovery; empty-database migration replay and idempotent seeds. Follow behavior-first TDD and test effectiveness checks in [AGENTS.md](../../AGENTS.md).

This change supplies proposals and illustrative examples only. No application, migration, endpoint or automated test has been implemented or executed by preparing this document.

| Reviewer | Decision / objections | Date |
| --- | --- | --- |
| Herman | | |
| Javid | | |
| Natalia | | |
| Ayman | | |

# Architecture proposal for team review

Status: **Proposed — not team-approved or implemented**  
Date: 25 October 2026  
Coordinator: Herman  
Related work: [EIE-45](https://linear.app/eie60029-group-7/issue/EIE-45), [EIE-46](https://linear.app/eie60029-group-7/issue/EIE-46), [EIE-49](https://linear.app/eie60029-group-7/issue/EIE-49)

## Goal and constraints

Choose the smallest practical system that supports the assignment and the four owners working independently. See the [assignment translation](../assignment/assignment-brief.en.md) and [original brief](../assignment/Pj-%E4%BB%BB%E5%8A%A1%E4%B9%A6.pdf). The brief requires a demonstrated network call between modules, but does not require four separately deployed services. It also requires meaningful tests, migrations, automated test deployment, approved production releases and rollback.

User decisions recorded on 25 October 2026 select Python/FastAPI, student-number/password login with future WeChat linking, and Herman as primary D owner; see [shared decisions](shared-decisions.md). Teacher/staff login identifiers, ownership rationale/support and team sign-off remain pending. Behaviour-first TDD is required by the project rules. Four services, PostgreSQL and Docker Compose remain proposals.

## Proposed structure

| Area | Proposal | Reason |
| --- | --- | --- |
| Repository | One repository; implementation under `Project/`, planning under `Notes/` | Shared review and coordinated releases |
| Backend | Python/FastAPI selected; four services M1/M2/M3/D proposed | Matches ownership and makes network integrations explicit |
| Frontend | One shared web application; framework to be agreed | A single user interface for the module workflows |
| Storage | One PostgreSQL instance per environment, with separate schemas and restricted credentials for each module | Fewer database servers while enforcing ownership |
| Runtime | Docker Compose for local development and team environments | Repeatable startup and deployment without orchestration infrastructure |
| Delivery | Coordinate the four services as one release; CI tooling and hosting remain to be agreed | Meets the requirement to deploy all delivered modules together |

Do not add a message broker, service discovery platform or Kubernetes to this baseline. Revisit only if a concrete requirement justifies the added work. Versions, session/security details, migration tooling and frontend framework remain open; the selected login direction is recorded above.

## Ownership and communication

| Module | Owner | Owns |
| --- | --- | --- |
| D | Herman | Users, RBAC including custom roles, room/seat catalogue and configuration, notifications, audit; infrastructure coordination |
| M1 | Javid | Reservations, check-in, reminders/no-show rules, history, utilization and time-dependent availability with source records |
| M2 | Natalia | Classroom applications, multilevel approval, timeouts and requests to block/release rooms in M1 |
| M3 | Ayman | Reporting, dispatch, repair, escalation, acceptance/evaluation and requests to remove/restore rooms in M1 |

The web application calls public backend APIs. M1, M2 and M3 consume D's public capabilities. M2 and M3 call M1 over HTTP for availability changes. Each service accesses only its own schema; cross-module references use agreed identifiers and public APIs, not cross-schema queries or shared business implementations.

D defines what a room or seat is, its department, opening hours and administrative availability. M1 determines whether a seat is reservable for a particular time, considering those definitions, reservations, classroom blocks and repair outages. A single mutable availability flag must not overwrite independent blocking reasons. Proposed invariant: releasing one source leaves any other active source effective.

The assignment's repair flow removes all seats in a room while a ticket is under repair and restores them after acceptance, subject to other active restrictions. Classroom approval blocks the relevant period. Source module and source record must remain traceable. Exact APIs and recovery behavior belong in EIE-48; this document does not define a wire contract.

## Alternatives and tradeoffs

| Candidate | Benefit | Cost or limitation |
| --- | --- | --- |
| Four services (proposed) | Direct match to module owners; clear APIs and network demonstrations | More startup/configuration work; network failure and consistency handling |
| Two deployments: M1 plus a modular application containing D/M2/M3 | Fewer running services while retaining genuine M2/M3-to-M1 network flows | More shared application coordination; ownership must still be enforced internally |
| One modular application | Simplest runtime and local transactions | On its own, does not provide the required module-to-module network demonstration |

Recommend reviewing four services first because the kickoff already organizes work around independent modules. Choose two deployments if the team judges the service overhead too high. No implementation should treat the recommendation as settled before that review.

## Decisions needed and first handoff

- All four review stack, deployment boundaries and shared-layer workload. Record the outcome, reasons, objections and actual sign-off; do not prefill consensus.
- Each module owner supplies requirements and acceptance examples. Preserve mandatory department access, whole-hour reservations, configurable four-hour limit, daily room code and reminder/no-show timings.
- Current behaviour is recorded in [M1](../requirements/m1-seat-booking.md), [M2](../requirements/m2-room-booking.md) and [M3](../requirements/m3-repairs.md); use those documents for student allowances/bans, teacher-only room applications and technician-confirmed repair cancellations. Unresolved items there remain open.
- Herman coordinates identity, permissions and catalogue contracts; Javid produces availability contracts with Natalia and Ayman as consumers. Agree identifiers, time handling, errors, concurrency, retries/idempotency and recovery before implementing integrations.
- Decide how classroom blocks and repairs affect existing bookings, notification failures and no-show records. Resolve M2 approval/timeout transitions and M3 escalation/acceptance policies explicitly.
- Agree frontend ownership, hosting, CI checks and release coordination. No cloud access is needed to begin local work.
- After agreement, implement a small authorized room-listing flow with tests, database setup, synthetic seeds and automated checks. Teammates can use agreed contract-based test doubles until D is available; these are not integration evidence.

Application scaffolding, concrete API contracts and pipeline implementation are separate changes. Use the [requirements template](../requirements/template.md) and [project rules](../../AGENTS.md) to prepare those tasks.

# Team decisions before implementation

Status: **Worksheet — awaiting team answers and review**

Updated 25 October 2026: user-selected policies are recorded in [M1](../requirements/m1-seat-booking.md), [M2](../requirements/m2-room-booking.md), [M3](../requirements/m3-repairs.md) and [shared decisions](../decisions/shared-decisions.md). Those documents supersede older suggestions here; team review/sign-off remains pending.

Meeting date: __________________  25.10.2026
Participants: Javid Natalia Herman
Notes maintained by:

Use this during the team meeting. Check an item only after writing the answer and obtaining agreement from the affected owners. Suggestions are not decisions. For an unresolved item, record who will resolve it and which work it blocks.

Start with section 1. Section 2 must be settled before implementing the affected feature; it need not delay unrelated foundation work. Section 3 must be settled before deployment. Link final decisions and acceptance criteria back to Linear and the requirement baseline.

References: [assignment](../assignment/assignment-brief.en.md), [architecture alternatives](../decisions/architecture-proposal.md), [requirements template](../requirements/template.md), [AGENTS.md](../../AGENTS.md).

## 1. Agree before the first implementation task

### 1.1 Scope and first delivery — EIE-44, EIE-50

- [ ] Agree the smallest first working flow and its acceptance criteria.

Suggestion: authenticated room listing, including a permission-denied example, backed by seeded data and automated tests.

**First flow and intended user:** ____________________  
**Included behavior:** ____________________  
**Acceptance examples (Given / When / Then):** ____________________  
**Required dependencies:** ____________________  
**Requirement IDs and task links:** ____________________  
**Owner and reviewer:** ____________________

- [ ] Separate required scope, team additions and the additional conversational-agent task.

Required items remain in the baseline even when scheduled later. Do not remove unfinished requirements to shrink scope.

**Required baseline document:** ____________________  
**Optional additions excluded for now:** ____________________  
**Agent task: planned / deferred, and start condition:** ____________________  
**Questions for the professor and person asking:** ____________________

### 1.2 Ownership and D decision record — EIE-46

- [ ] Confirm module owners and how the shared-layer workload will be supported.

Existing kickoff assignment: Javid = M1; Natalia = M2; Ayman = M3; Herman = D and infrastructure.

**Confirmed owners / changes:** ____________________  
**Frontend ownership by module and shared UI owner:** ____________________  
**D ownership choice and alternatives considered:** ____________________  
**Reasoning: workload, contract governance and fault accountability:** ____________________  
**Fallback if D blocks others:** ____________________  
**How agreement was reached and objections:** ____________________  
**Final shared-layer decision-record link:** ____________________

### 1.3 Stack and deployment boundaries — EIE-45, EIE-46

- [x] Choose a common backend stack and runtime/dependency tooling.

Python/FastAPI is selected by the user. Versions, frontend, service boundaries, PostgreSQL and Docker Compose remain open/proposed; team sign-off is pending.

**Backend and runtime version:** ____________________  
**Dependency manager and lockfile approach:** ____________________  
**Team experience / reasons for choice:** ____________________

- [x] Choose the service arrangement after reviewing the architecture alternatives.

Candidates: four services (M1/M2/M3/D), or fewer deployments with explicit module boundaries. A real module-to-module network call must remain demonstrable.

**Chosen arrangement and reason:** ____________________  
**Network integration to demonstrate:** ____________________  
**Data owned by each module:** ____________________  
**Permitted shared code and public-interface rules:** ____________________

- [x] Choose storage, migrations and local startup tooling.

Proposal: PostgreSQL with isolated module schemas and credentials; Docker Compose. Application implementation stays under `Project/`.

**Database/version and isolation approach:** ____________________  
**Migration tool and per-module ownership:** ____________________  
**Local startup approach and folder structure:** ____________________  
**Synthetic seed data and repeatable reset approach:** ____________________

- [ ] Agree the frontend approach or explicitly defer it until a named task.

**Web UI framework/approach:** ____________________  
**If deferred: first backend-only task and point when UI choice is required:** ____________________

### 1.4 Minimum D contracts for the first flow — EIE-47, EIE-48

- [ ] Agree how users authenticate and how the first permissions are enforced.

Selected login: student number and password, with future verified WeChat linking for quick login. Teacher/staff identifiers, account provisioning, sessions and permission contracts remain open.

**Login approach and synthetic test accounts:** ____________________  
**Session/token handling and trusted identity source:** ____________________  
**Initial roles/permissions and scope:** ____________________  
**How consumers verify identity and permissions:** ____________________

- [ ] Agree the minimum room/seat and API conventions needed by the first flow.

D owns catalogue/configuration; M1 owns time-dependent availability. Exact endpoints belong in the reviewed contracts, not assumptions in module code.

**Required room/seat fields and identifiers:** ____________________  
**Time zone and timestamp convention:** ____________________  
**API location, errors and validation conventions:** ____________________  
**Contract links, producer and consuming reviewers:** ____________________  
**Test doubles allowed until real D is ready:** ____________________

### 1.5 TDD, review and local verification — EIE-49, EIE-50

- [ ] Agree behavior-first TDD and the first automated checks.

Proposal: write and observe a meaningful failing test, implement, then refactor. Use real database tests for database behavior and real network tests to prove integration. Documentation and presentation-only changes use appropriate inspection.

**Test tools and test locations:** ____________________  
**One Given / When / Then example from each owner:** ____________________  
**Test-data isolation and controllable clock approach:** ____________________  
**How red/green and deliberate-defect evidence will be recorded:** ____________________  
**CI checks required from the first implemented flow:** ____________________  
**Who owns cross-module integration tests:** ____________________

- [ ] Confirm branch, review and completion rules in AGENTS.md.

Current policy: human acceptance before committing AI changes; one ordinary reviewer, two approvals for shared-layer/schema/cross-module changes; humans resolve conflicts.

**Agreed rules / amendments:** ____________________  
**Definition of done and requirement-to-test links:** ____________________  
**Teammate who will independently try setup instructions:** ____________________

## 2. Agree before each affected feature

These decisions can be made while the first foundation is being built. Record acceptance examples in the requirement baseline, not just meeting answers.

### 2.1 M1 reservations — Javid, EIE-51

Assignment constraints: department-owned rooms are limited to that department's students; bookings use whole-hour units with a configurable four-hour maximum; room-associated codes are displayed daily; reminders occur at T−15 and, if not checked in, T+10; after T+15 without check-in, cancel, release, notify and record a violation. Search/history/rebooking, operations views and power-outlet indicators are required.

- [x] Agree booking limits and cancellation behavior.

Student policy: 1–4 whole-hour bookings starting at :00/:15/:30/:45, up to three days ahead; at most two active bookings and eight hours per rolling 24 hours, with no overlap. Completion frees a slot but used time remains charged until it ages out. Teacher seat exemptions remain open; teacher whole-room rules are in M2.



**Booking window / active booking limit / back-to-back rules:** ____________________  
**Cancellation and early-leave rules:** ____________________  
**Missing department data and closed-room behavior:** ____________________

- [ ] Agree check-in, scheduled-job boundaries and violations.

Early checkout frees a slot and refunds unused time only. Checked-in bookings end automatically at expiry and charge full duration; unchecked-in bookings follow T+15 no-show cancellation. Three/six/nine marks in rolling 30 days trigger seven/14/30-day new-booking bans; detailed boundaries and cancellation accounting remain open.

**Code rotation/display and allowed check-in window:** ____________________  
**Exact cutoff/race behavior and restart handling:** ____________________  
**Violations only or additional penalty policy:** ____________________  
**Visibility, retention and correction/appeal handling:** ____________________

- [ ] Agree search, rebooking and operations acceptance examples.

**Filters and behavior when a historical seat is unavailable:** ____________________  
**Required statistics and who can see them:** ____________________  
**Requirement/test links and reviewers:** ____________________

### 2.2 M2 classroom approvals — Natalia, EIE-52

Multilevel approval and automatic timeout cancellation are required; a single-level flow must not replace the required multilevel behavior.

Selected: only teachers apply; no added advance-window, minimum-notice, duration or application-count limits. Availability, hours, permissions, multilevel approval and timeout cancellation still apply. Approval roles, timeout duration and existing-seat conflicts remain open.

- [ ] Agree applicants, approval stages and transitions.

**Who may apply and eligibility checks:** ____________________  
**Approval levels, roles and order:** ____________________  
**Lead time and timeout at each level:** ____________________  
**Edit, reject and withdraw rules before/after approval:** ____________________  
**When a block is created/released, including rejection/timeout:** ____________________  
**Requirement/test links and reviewers:** ____________________

### 2.3 M3 repair workflow — Ayman, EIE-53

Reporting, dispatch, repair, timeout escalation, acceptance and evaluation are required. Under-repair room tickets remove all seats; restoration follows acceptance and must respect other active restrictions.

Selected: one generic technician role. Original requester accepts/rejects completion; nonresponse leads to automatic acceptance after an undecided deadline. Technicians may cancel room/seat bookings after a conflict warning and explicit confirmation, and choose whether occupants leave or remain. New bookings are always blocked from repair start until acceptance.

- [ ] Agree ticket states and authorized transitions.

**Who reports, dispatches, repairs and accepts:** ____________________  
**States and permitted transitions:** ____________________  
**Escalation threshold and recipient:** ____________________  
**Rejected completion / reopening / acceptance nonresponse:** ____________________  
**Cancellation rules and rating visibility:** ____________________  
**Requirement/test links and reviewers:** ____________________

### 2.4 Shared D capabilities — Herman, EIE-44, EIE-47, EIE-48

- [ ] Agree the complete permission and catalogue behavior before implementing it.

**Admin-created roles, permission granularity and data scope:** ____________________  
**Room/seat registration, opening hours and administrative unavailability:** ____________________  
**Deletion/deactivation and historical-reference handling:** ____________________

- [ ] Agree notification and audit responsibilities.

**Notification channel, local test delivery and templates:** ____________________  
**Delivery retries/failures and duplicate prevention:** ____________________  
**Events audited, fields, access and retention:** ____________________  
**Requirement/test links and reviewers:** ____________________

### 2.5 Cross-module consistency — all owners, EIE-48

- [ ] Agree overlapping blocks and affected reservations.

**How M1 stores source module, source ID and effective period:** ____________________  
**How releasing one block preserves others:** ____________________  
**M2 conflict with existing student bookings:** ____________________  
**M3 outage impact on existing bookings and approved M2 events:** ____________________  
**Notifications and protection from incorrect no-show records:** ____________________

- [ ] Agree failure, retry and concurrency behavior before integrating.

**State if M1 is unavailable or a request times out:** ____________________  
**Idempotency and safe retries after an uncertain response:** ____________________  
**Recovery after restart or partial success, with responsible module:** ____________________  
**Protection against simultaneous reservations/blocks:** ____________________  
**Network integration acceptance tests and owners:** ____________________

- [ ] Discuss whether additional integration points are needed.

**Additional integrations or reason none are needed:** ____________________  
**Reviewed contract links and consumer approval:** ____________________

## 3. Agree before deployment — coordinate early

Local implementation does not require cloud access. Assign hosting questions now so they do not become a late blocker.

- [ ] Confirm test/production environments and access.

**Hosting, environment isolation and access owner:** ____________________  
**Secrets provisioning and notification delivery:** ____________________  
**Unknowns, person resolving them and target date:** ____________________

- [ ] Agree automated deployment and release controls.

**CI platform, automatic test deployment trigger and required gates:** ____________________  
**How one deployment covers all delivered modules:** ____________________  
**Deployment coordination to avoid misleading integration-test failures:** ____________________  
**Production approver, version tags and running-version visibility:** ____________________  
**Rollback method, including database compatibility and data protection:** ____________________  
**Empty-database migration replay and seed verification:** ____________________

- [ ] Agree milestones and assessment evidence.

**Review dates / professor questions / realistic team availability:** ____________________  
**Owners of clean-environment, schema-change and rollback demonstrations:** ____________________  
**Where review, test-effectiveness and ethics evidence is recorded:** ____________________

## 4. Readiness and sign-off

- [ ] Section 1 answers are agreed and sufficient for the first task.
- [ ] First task has an owner, reviewer, requirement ID and acceptance criteria.
- [ ] Unresolved feature decisions have owners and do not silently block the selected first task.
- [ ] Team decisions have been reflected in the architecture record, AGENTS.md and relevant Linear tasks where necessary.

**Approved first implementation task:** ____________________  
**Date:** ____________________

| Member | Reviewed sections | Agreement / objections | Date |
| --- | --- | --- | --- |
| Herman | | | |
| Javid | | | |
| Natalia | | | |
| Ayman | | | |

### Unresolved decisions

| Decision / question | Owner | Work blocked | Resolve by | Outcome / link |
| --- | --- | --- | --- | --- |
| | | | | |
| | | | | |
| | | | | |

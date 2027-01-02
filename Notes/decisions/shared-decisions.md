# Shared decisions outside module workflows

- **Status:** User decisions recorded on 25 October 2026; remaining answers and owner/team sign-off pending. Unselected proposals remain proposals.
- **Coordinator:** Herman; all owners participate. Scope: D, architecture, integration and delivery; module policies stay in [M1](../requirements/m1-seat-booking.md), [M2](../requirements/m2-room-booking.md), [M3](../requirements/m3-repairs.md).
- **Sources:** [Assignment §§2–7](../assignment/assignment-brief.en.md), [project plan](../meetings/implementation-plan.md), [architecture proposal](architecture-proposal.md), [project rules](../../AGENTS.md). [Chinese brief](../assignment/Pj-%E4%BB%BB%E5%8A%A1%E4%B9%A6.pdf) is authoritative.

## Answer before implementation

- **SH-01 — Ownership / EIE-46 — all owners:** **Selected:** Herman primarily owns D. **Open:** supporting owners/fallback, frontend responsibilities and ownership rationale/alternatives. **Done when:** named responsibilities and rationale are reviewed by all owners.
- **SH-02 — Stack / EIE-45, EIE-46 — all owners:** **Selected:** Python with FastAPI. **Open:** versions, frontend, service boundaries, database, migration tool and local startup; PostgreSQL and Docker Compose remain proposals. **Done when:** choices/reasons are recorded, with a real cross-module network flow planned.
- **SH-03 — Identity / EIE-47 — Herman + consumers:** **Selected:** student-number/password login; future WeChat account linking for quick login. **Open:** teacher/staff login identifiers, account provisioning/reset, trusted role/department data, sessions and secure linking/unlinking. **Done when:** valid credentials authenticate, invalid credentials fail, consumers enforce trusted configurable permissions, and future WeChat login requires a verified account link. WeChat support is planned, not implemented.
- **SH-04 — Room data / EIE-47 — Herman + Javid:** required room/seat fields, opening hours, departments, outlet types, administration and deactivation effects? **Done when:** catalogue contract and effects on existing bookings are explicit.
- **SH-05 — Public contracts / EIE-48 — all owners:** identifiers, project time zone, timestamps, errors, conflict ordering, safe retries and partial-failure recovery? **Done when:** producer/consumers review contracts; availability retains source/ticket IDs and independent restrictions; no cross-module database access.
- **SH-06 — Notifications/privacy / EIE-47, EIE-48 — Herman + consumers:** delivery channel, retries, audit access/retention, personal-data visibility, violation appeals and corrections? **Done when:** recipients, recovery, access and retention rules are recorded, including notification failures and disputed cancellations/bans.
- **SH-07 — First delivery / EIE-44, EIE-50 — all owners:** which small flow comes first, and who owns its frontend, verification and review? **Done when:** one task has scope, dependencies and observable acceptance criteria; required unfinished work remains tracked.

## Answer before integration and deployment

- **SH-08 — Verification / EIE-49, EIE-50 — Herman + owners:** test tools, synthetic data, controllable clock, integration-test owner and required CI checks? **Done when:** meaningful red/green and deliberate-defect evidence is recorded; database behaviour uses real PostgreSQL if adopted and integration uses real network calls.
- **SH-09 — Delivery / EIE-44 — Herman + all owners:** hosting/access, test/production separation, deployment windows, release approver and rollback owner? **Done when:** failed checks block merge/delivery; test deployment is automatic; production requires approval; tags, rollback, empty-database migration replay and idempotent seeds are verified.
- **SH-10 — Agent and assessment / EIE-44 — all owners:** when will the required conversational agent follow the core modules, and who owns each demonstration? **Done when:** agent operations call public interfaces, clarification handles uncertainty, and deployment/testing/rollback/network-demo responsibilities are assigned. Link follow-up tasks; do not mark this work optional.

## Record each answer

- Add **decision, reason/alternatives, owner, date, reviewers/objections and evidence/task link** beneath the relevant ID; keep unanswered items visible.
- Record actual privacy/fairness/AI-verification concerns and participating owners' responses for individual reflection; no resolution is claimed yet.
- Human acceptance of AI-generated changes precedes commits. The current root `AGENTS.md` requires at least one other team member's PR approval for every change, including shared, schema and cross-module changes; select an affected owner or API consumer where relevant. A stricter two-approval rule would require a separate team decision and update to `AGENTS.md`. This historical decision checklist is not itself evidence of implementation or tests.

## 16 December 2026 implementation decisions

- **SH-04 catalogue status.** Block new bookings after a room or seat is disabled. Preserve existing bookings and their normal check-in, history and cancellation access. Reactivation permits new bookings under the ordinary rules. Coordinator decision recorded, pending affected-owner review.
- **SH-05 repair recovery.** After an uncertain M2 cancellation response, M3 retains its protection until M2 confirms the matching operation's outcome. Missing or pending status keeps the repair protected. Preserve the technician's original confirmation and service ownership during recovery. Coordinator decision recorded, pending affected-owner review.
- **EIE-72 attendance environment.** Keep the M1 room-code secret and the M2-to-D service token. The two configuration files were locally tested against current main. Both application capabilities need their own key.

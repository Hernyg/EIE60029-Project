# M2 whole-room booking requirements

- **Status:** Development baseline updated 20 November 2026. Open decisions below apply to the affected features.
- **Task / owner:** [EIE-52](https://linear.app/eie60029-group-7/issue/EIE-52) / Natalia. Herman (D) endorsed Natalia’s room-dependent approval design on 20 November 2026. PR review and affected-owner contract review remain pending.
- **Sources:** [Assignment §2](../assignment/assignment-brief.en.md), [project plan §2.2](../meetings/implementation-plan.md), user decisions on 25 October 2026. [Chinese brief](../assignment/Pj-%E4%BB%BB%E5%8A%A1%E4%B9%A6.pdf) is authoritative.
- **Scope:** whole-room applications and approvals; individual seat bookings remain in [M1](m1-seat-booking.md). M1 student limits do not automatically apply to M2.

## Requirements and acceptance

- **M2-R01 — Apply:** only teachers may submit room applications, with room, time period and purpose; permissions come from D. No added advance-window, minimum-notice, duration or application-count limits for teachers. Room availability, opening hours, permissions, required multilevel approval and approval timeout still apply. **Check:** eligible teacher requests succeed without student quotas; non-teachers and invalid requests create no application. Required fields need final review.
- **M2-R02 — Multilevel approval:** applications pass an ordered chain of authorized approvers, who approve or reject. **Check:** final approval requires every required stage; users cannot skip stages or approve without permission. The room administrator acts first. A campus space administrator acts second only when required by the room policy.
- **M2-R03 — Timeout:** automatically cancel applications when approval times out. **Check:** expiry prevents later approval and releases any associated occupation; retries do not duplicate cancellation. Use 24 hours per required stage as the development default, measured from entry into the stage. At the deadline the stage expires.
- **M2-R04 — Occupy/release:** final approval blocks every seat in the room for the reserved period through M1; rejection/timeout releases only this application's occupation. **Check:** real network calls enforce the block; other reservations/restrictions survive release; conflicts/failures cannot be reported as successful approval.
- **M2-R05 — Status/withdrawal:** applicants query their own application and withdraw it; transition/withdrawal limits need agreement. **Check:** unauthorized access fails; allowed withdrawal releases its occupation; rejected withdrawal leaves state unchanged. Source: assignment §5's agent-operation examples.
- **M2-R06 — Repair intervention:** no booking of rooms under repair until repair acceptance. Technicians may cancel affected room bookings after a conflict warning and explicit confirmation, per [M3](m3-repairs.md). **Check:** repair blocks cannot be bypassed; confirmed cancellation is traceable and communicated; failed cancellations remain visible.

## Crucial questions

- **Natalia/Herman:** which rooms may each teacher request, and do violation bans also block room applications?
- **Natalia/Herman:** confirm substitute approvers, administrative overrides and self-approval handling.
- **Natalia/Javid:** confirm the M1 contract for checking conflicts and creating the room restriction without displacing existing seat bookings.
- **Natalia:** when may applicants edit/withdraw, and does an edit restart approval? What happens if withdrawal races with approval?
- **All affected owners:** notification recipients, retry/recovery rules and handling of existing approvals after room closure or repair cancellation?

## Verification and review

- All requirements: draft/unimplemented; code, test and review evidence pending under EIE-52. Planned: permission/workflow tests, controllable-clock expiry tests, interface checks and real M1/D/M3 network tests for conflicts, concurrency and retries. None run.
- Review fair room access, displaced seat users and applicant privacy with Natalia/Javid/Herman; responses pending. Cross-module changes require review by affected owners and approval under the current AGENTS.md policy; human acceptance before committing.

## Approval workflow

Every application starts with an administrator assigned to the room. The room policy requires a second approval from a space administrator assigned to the room’s campus for designated rooms. D owns the room policy and approver assignments. M2 owns stage progression and verifies the approver’s current authority against D when recording a decision.

Seed both approval paths for the demo. Defer in-app policy editing. Use 24 hours per stage and place no seat holds while an application is pending. Preserve existing seat bookings if they conflict with the requested restriction. Final approval requires M1 confirmation. Natalia and Javid still need to confirm the M1 contract that enforces these rules.

```mermaid
flowchart TD
    A[Teacher submits application] --> B[Validate teacher permissions and room details]
    B -->|Invalid or unauthorized| C[Request rejected without creating application]
    B -->|Valid| D[Pending level 1 approval]
    D -->|Level 1 approved; level 2 required by room policy| E[Pending level 2 approval]
    D -->|Level 1 approved; no level 2 required| H[Request room restriction through M1]
    D -->|Rejected| F[Rejected]
    E -->|Rejected| F
    D -->|Timeout| G[Expired - cancelled due to timeout]
    E -->|Timeout| G
    E -->|Approved by level 2| H[Request room restriction through M1]
    H -->|M1 confirms restriction| I[Approved]
    H -->|Conflict or integration failure| J[Approval not finalized; recovery required]
    D -.->|Withdrawal if permitted| K[Withdrawn]
    E -.->|Withdrawal if permitted| K
    I -.->|Withdrawal if permitted and M1 releases restriction| K

    D -.->|Edit requested, if permitted| L[Validate changes and restart approval]
    E -.->|Edit requested, if permitted| L

    L -->|Valid changes| D


```

### Open workflow questions

- Review the public D contract for room policy and approver assignments with Herman and Natalia.
- Confirm when edits and withdrawals are permitted and whether edits restart approval.
- Define retry and recovery behavior for failed or uncertain M1 restriction and release requests. Final approval must not be reported before M1 confirms the restriction.
- Confirm that withdrawing an approved application releases only its own M1 restriction, without affecting unrelated reservations or repair restrictions.
- Confirm the M2–M3 integration contract with Ayman: how M3 can query affected classroom applications, request cancellation when a repair conflicts with an approved booking, and coordinate the safe release of M2-owned M1 restrictions. API endpoints, authorization, notifications and failure handling remain pending team agreement.

## Roles and permissions

| Role | Submit application | View application | Approve / Reject | Withdraw |
|---|---|---|---|---|
| Teacher (applicant) | Yes, subject to D permissions | Own applications | No, unless separately authorized and not self-approving | Own applications, subject to agreed rules |
| Level 1 approver (administrator assigned to the room) | Only if also an authorized teacher | Assigned applications | Level 1 only | No |
| Level 2 approver (space administrator assigned to the room’s campus) | Only if also an authorized teacher | Assigned applications | Level 2 only | No |
| System administrator | Only if also an authorized teacher | As authorized by D | Only with explicit approval permission | No, except an explicitly authorized administrative action |
| Student | No | No access to other applicants' records | No | No |

### Authorization rules

- D is responsible for authentication, roles and permissions.
- M2 must verify permissions before allowing an action.
- Approvers must follow the agreed approval order.
- Self-approval is proposed to be prohibited.
- Applicants may view their own applications.
- Unauthorized actions must not change application status.
- All approval, rejection and withdrawal actions must be recorded for audit purposes.

### Open decisions

- Confirm which teachers are eligible to request each room.
- Confirm substitute approvers and administrative overrides.
- Confirm whether an applicant may edit or withdraw an approved reservation.
- Confirm whether violation restrictions affect teacher applications.


## Proposed data model and module dependencies (pending team review)

This section identifies the information required by M2. It is a conceptual data model, not an approved database schema.

### Information stored by M2

| Entity | Information | Purpose |
|---|---|---|
| Room application | Application ID, applicant ID, room ID, start time, end time, purpose, current status, creation/update timestamps | Identify and track each classroom reservation request |
| Approval stage | Application ID, stage number, assigned approver role or ID, status, deadline | Track the ordered approval process |
| Approval decision | Application ID, stage, approver ID, decision, timestamp, optional reason | Record approval and rejection decisions |
| Availability restriction reference | Application ID, M1 restriction source (proposed: M2_APPROVAL), record_id, room ID, time interval, synchronization status | Associate an approved application with its M1 seat restriction |
| Workflow event | Application ID, actor ID, action, timestamp, previous/new status | Support traceability and audit integration |

These fields are proposed. Exact identifiers, database relationships, timestamps and ownership must be reviewed with Herman and the relevant module owners.

### Dependencies on other modules

| Module | M2 needs | Integration responsibility |
|---|---|---|
| D — Shared services | Authentication, teacher permissions, room catalogue, room approval policy, scoped approver assignments, opening hours, notifications and audit | M2 accesses D through agreed public interfaces |
| M1 — Seat reservations | Room availability/conflict checks, seat restriction creation and release | M2 requests changes through M1's public API |
| M3 — Repairs | Room repair status and confirmed cancellation requests | Coordinate repair restrictions and affected classroom reservations through agreed public interfaces |

### Integration rules

- M2 must not directly modify M1, M3 or D databases.
- M2 must not report final approval before M1 confirms the required room restriction.
- Failed or uncertain integration requests require traceable handling and safe retries.
- Releasing a restriction must not remove unrelated seat reservations or repair restrictions.
- Authentication, authorization, notification and audit responsibilities must be agreed with D.
- API contracts and failure handling remain pending team review.

### Questions for architecture and data review

- Which identifiers and room attributes does D expose?
- Which M1 endpoints support availability checks and idempotent block/release operations?
- How will M2 reconcile a successful M1 operation if the network response is lost?
- Which service owns notification delivery and audit retention?
- How will concurrent approvals, withdrawals and repair interventions avoid inconsistent states?

## Acceptance scenarios (EIE-52)

These scenarios describe expected behavior for M2-R01–M2-R06. Automated verification is pending. The withdrawal scenario depends on the open withdrawal policy.

### Successful scenarios

#### S1 — Authorized teacher submits a valid application (M2-R01)

**Given** a teacher authenticated through D is authorized to request room A101, and the room is available during the requested period  
**When** the teacher submits a request for room A101 from 14:00 to 16:00 with a purpose  
**Then** M2 creates an application associated with the teacher and the requested room and time  
**And** the application enters the first required approval stage  
**And** no individual student booking quota is applied\
**And** the pending application does not hold any seats.

#### S2 — Both approval stages complete successfully (M2-R02, M2-R04)

**Given** a valid application has passed level 1 approval
**And** the selected room's approval policy requires a second approval stage
**And** the authorized level 2 approver is reviewing the application  
**And** M1's conflict check reports no blocking conflicts for the requested room and time period 
**When** the level 2 approver approves the application  
**Then** M2 requests the room restriction through M1's public interface  
**And** the application becomes approved only after M1 confirms the restriction  
**And** the room's seats cannot be individually booked for the approved period.

#### S3 — Applicant checks and withdraws a pending application (M2-R05)

**Given** a teacher owns an application awaiting approval  
**And** withdrawal at this stage is permitted by the agreed policy  
**When** the teacher requests the application status and then withdraws it  
**Then** M2 displays the current status to the applicant  
**And** changes the application to withdrawn  
**And** records the withdrawal for auditing  
**And** does not remove restrictions belonging to other applications.

#### S4 – Room approval with a single required stage (M2-R02, M2-R04)

**Given** a valid classroom application is awaiting approval
**And** the selected room's approval policy requires only the room administrator's approval
**And** the room administrator is authorized to review the application
**When** the room administrator approves the application
**Then** M2 requests the room-wide restriction through M1's public interface
**And** the application becomes approved only after M1 confirms the restriction
**And** the room's seats cannot be individually booked for the approved period.

### Rejected or exceptional scenarios

#### E1 — Unauthorized user attempts to request a classroom (M2-R01)

**Given** a student is authenticated through D but is not authorized to submit whole-room applications  
**When** the student attempts to submit a room application  
**Then** M2 rejects the request  
**And** no application is created  
**And** the student's permissions remain unchanged.

#### E2 — Approval deadline expires (M2-R03)

**Given** an application is waiting for a required approval stage  
**And** 24 hours have elapsed since the application entered that stage without a decision\
**When** the timeout process evaluates the application  
**Then** M2 automatically cancels the application due to timeout  
**And** an approver cannot approve the expired application  
**And** any restriction owned by that application is released safely  
**And** repeating the timeout process does not duplicate the cancellation.

#### E3 — M1 cannot confirm room restriction (M2-R04)

**Given** an application has completed the required human approval stages  
**And** M1 detects conflicting seat reservations or cannot confirm the restriction  
**When** M2 requests the room-wide restriction  
**Then** M2 does not report the application as finally approved  
**And** the conflict or integration uncertainty remains visible for recovery  
**And** existing student reservations and unrelated restrictions are preserved  
**And** the event is recorded for subsequent verification.

### Verification status

- All seven scenarios are documented. Automated verification is pending.
- Integration behavior requires agreed D, M1 and M3 public contracts.
- Withdrawal rules and the M1 conflict and restriction contract remain open with the affected owners.
- Automated tests and evidence will be added during implementation.

## Proposed editing and concurrency rules (pending team review)

The following rules are proposals for EIE-52 and require team approval before implementation.

### Editing applications

- Applicants may request changes while an application is pending approval, subject to the agreed policy.
- Changes to the room, time interval or purpose are proposed to restart the approval workflow from the first stage.
- Invalid edits must be rejected without changing the existing application or its approval state.
- Editing an already approved application requires a separate agreed policy. Existing M1 restrictions must not be modified silently.
- Accepted edits must be recorded for auditing, including the previous and updated values.

### Concurrent operations

- Approval decisions must reference the current application version.
- If an application is modified while an approver is reviewing it, an approval based on the outdated version must be rejected.
- Concurrent withdrawal and approval must not result in an approved reservation for a withdrawn application.
- M1 restriction creation and release requests must be idempotent, so retries do not create duplicate restrictions or release unrelated reservations.
- If M1's response is lost or uncertain, M2 must not report final approval until the actual restriction state is confirmed.
- Concurrent repair cancellations and room approvals require a coordinated policy with M3.

### Decisions pending team review

- Which fields can applicants edit, and during which approval stages?
- Should every accepted edit restart the approval process?
- Can an approved reservation be withdrawn or rescheduled?
- How will application versions and concurrent updates be handled?
- Which recovery process applies when M1 creates a restriction but M2 does not receive confirmation?



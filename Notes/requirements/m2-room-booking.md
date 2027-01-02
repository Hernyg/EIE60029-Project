# M2 whole-room booking requirements

- **Status:** Requirements baseline from 20 November 2026, with implementation evidence reviewed on 16 December 2026. Open policy and acceptance decisions remain visible below; this is not production sign-off.
- **Task / owner:** [EIE-52](https://linear.app/eie60029-group-7/issue/EIE-52) / Natalia. Herman (D) endorsed Natalia’s room-dependent approval design on 20 November 2026. Remaining policy exceptions and cross-module acceptance still need affected-owner review.
- **Sources:** [Assignment §2](../assignment/assignment-brief.en.md), [project plan §2.2](../meetings/implementation-plan.md), user decisions on 25 October 2026. [Chinese brief](../assignment/Pj-%E4%BB%BB%E5%8A%A1%E4%B9%A6.pdf) is authoritative.
- **Scope:** whole-room applications and approvals; individual seat bookings remain in [M1](m1-seat-booking.md). M1 student limits do not automatically apply to M2.

## Requirements and acceptance

- **M2-R01 — Apply:** only teachers may submit room applications, with room, time period and purpose; permissions come from D. No added advance-window, minimum-notice, duration or application-count limits for teachers. Room availability, opening hours, permissions, required multilevel approval and approval timeout still apply. **Check:** eligible teacher requests succeed without student quotas; non-teachers and invalid requests create no application. Required fields need final review.
- **M2-R02 — Multilevel approval:** applications pass an ordered chain of authorized approvers, who approve or reject. **Check:** final approval requires every required stage; users cannot skip stages or approve without permission. The room administrator acts first. A campus space administrator acts second only when required by the room policy.
- **M2-R03 — Timeout:** automatically cancel applications when approval times out. **Check:** expiry prevents later approval and releases any associated occupation; retries do not duplicate cancellation. The development default is 24 elapsed hours from stage entry. Production requires 24 working hours in Asia/Shanghai from an approved Fudan calendar snapshot; missing coverage blocks new stage deadlines. At the stored deadline the stage expires.
- **M2-R04 — Occupy/release:** final approval blocks every seat in the room for the reserved period through M1; rejection/timeout releases only this application's occupation. **Check:** real network calls enforce the block; other reservations/restrictions survive release; conflicts/failures cannot be reported as successful approval.
- **M2-R05 — Status/withdrawal:** applicants query their own application. The implemented rule allows withdrawal while pending or while approved before the booking starts; any M1 hold must be confirmed absent or released before completion. Policy exceptions and production acceptance need review. **Check:** unauthorized access fails; allowed withdrawal releases only its occupation; rejected withdrawal leaves state unchanged. Source: assignment §5's agent-operation examples.
- **M2-R06 — Repair intervention:** no booking of rooms under repair until repair acceptance. Technicians may cancel affected room bookings after a conflict warning and explicit confirmation, per [M3](m3-repairs.md). **Check:** repair blocks cannot be bypassed; confirmed cancellation is traceable and communicated; failed cancellations remain visible.

## Crucial questions

- **Natalia/Herman:** which rooms may each teacher request, and do violation bans also block room applications?
- **Natalia/Herman:** confirm substitute approvers, administrative overrides and self-approval handling.
- **Natalia/Javid:** confirm the M1 contract for checking conflicts and creating the room restriction without displacing existing seat bookings.
- **Natalia:** review exceptions to the implemented edit/withdraw rules and the accepted recovery behavior when withdrawal races with approval.
- **All affected owners:** notification recipients, retry/recovery rules and handling of existing approvals after room closure or repair cancellation?

## Verification and review

- On `main` commit `b4f8803`, [Campus delivery run 49789988946](https://github.com/Hernyg/EIE60029-Project/actions/runs/49789988946) passed M2 Python (95 passed, 1 skipped), M2 JavaScript (22 passed), cross-module Python (18 passed, 1 skipped), and a separate live M2-to-M1 write-back test (1 passed). D, M1 and M3 suites, fresh migrations and the test-environment deployment also passed in that run. This is CI evidence for that revision, not signed production acceptance or proof of the skipped M2–M3 flow.
- Review fair room access, displaced seat users and applicant privacy with Natalia/Javid/Herman; responses pending. Cross-module changes require review by affected owners and approval under the current AGENTS.md policy; human acceptance before committing.

## Approval workflow

Every application starts with an administrator assigned to the room. The room policy requires a second approval from a space administrator assigned to the room’s campus for designated rooms. D owns the room policy and approver assignments. M2 owns stage progression and verifies the approver’s current authority against D when recording a decision.

Seed both approval paths for the demo. Defer in-app policy editing. Use 24 elapsed hours per stage only in development and 24 verified working hours in production; place no seat holds while an application is pending. Preserve existing seat bookings if they conflict with the requested restriction. Final approval requires M1 confirmation. The [M1 API](../../Project/contracts/m1-api.md) specifies the restriction conflict mode and source-specific release; verify the deployed service before acceptance.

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
- Review exceptions to the implemented edit and withdrawal rules below with affected owners.
- Verify the implemented retry and recovery behavior against deployed M1. Final approval must not be reported before M1 confirms the restriction.
- Confirm that withdrawing an approved application releases only its own M1 restriction, without affecting unrelated reservations or repair restrictions.
- Review the [M2–M3 repair coordination proposal](../../Project/contracts/m2-m3-repair-coordination-proposal.md) with Ayman. Its three operations and fail-closed authorization boundary are implemented, but final wire semantics, notification ownership and live acceptance still need agreement.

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
- Self-approval is prohibited by the current M2 workflow; affected-owner acceptance of any exception remains open.
- Applicants may view their own applications.
- Unauthorized actions must not change application status.
- All approval, rejection and withdrawal actions must be recorded for audit purposes.

### Open decisions

- Confirm which teachers are eligible to request each room.
- Confirm substitute approvers and administrative overrides.
- Confirm any exception to the implemented rule: approved reservations cannot be edited, and applicants may withdraw before the booking starts.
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
- D and M1 public contracts are implemented; final M2–M3 wire semantics and notification ownership remain pending team review.

### Questions for architecture and data review

- Which identifiers and room attributes does D expose?
- Which M1 endpoints support availability checks and idempotent block/release operations?
- How will M2 reconcile a successful M1 operation if the network response is lost?
- Which service owns notification delivery and audit retention?
- How will concurrent approvals, withdrawals and repair interventions avoid inconsistent states?

## Acceptance scenarios (EIE-52)

These scenarios describe the original expected behavior for M2-R01–M2-R06. Automated workflow and cross-module checks now exist; scenario-by-scenario human acceptance remains outstanding. S3 follows the implemented withdrawal rule described below.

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
**And** the stored stage deadline has been reached without a decision\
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

- All seven original scenarios are documented. M2 backend and frontend checks, fresh migrations, and cross-module tests ran in [Campus delivery run 49789988946](https://github.com/Hernyg/EIE60029-Project/actions/runs/49789988946); this is not a signed scenario-by-scenario user acceptance record.
- D and M1 interfaces are implemented and covered by a live write-back check. The M2–M3 cancellation test remains skipped in the default CI configuration; it passed once in an isolated local stack on 16 December with the test-only capability enabled. Its final consumer semantics still need owner review.
- Applicant editing and withdrawal are implemented and tested under the rules below. An approved Fudan calendar snapshot and production acceptance remain outstanding.

## Editing and concurrency: original proposals and current implementation

The November proposals below are retained as decision history. Current M2 behavior is: an applicant may edit room, time or purpose while pending, with `expected_version`; a room or time change restarts at stage 1 with the current room-policy snapshot, while a purpose-only change preserves the stage and deadline. An unconfirmed M1 restriction attempt blocks editing. The applicant may request withdrawal while pending, or while approved before the booking starts; completion waits for confirmed M1 source release where needed. The backend rechecks identity, authorization, version, deadline and state. Edit events now retain old/new values only for changed fields; the applicant sees those values, while approvers see the action without the field diff. Exceptions, retention and production acceptance still need owner review.

### Editing applications

- Applicants may request changes while an application is pending approval, subject to the agreed policy.
- The original proposal restarted approval for every change; the implemented rule restarts only for room or time changes. Purpose-only edits retain the current stage.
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

### Remaining decisions and evidence

- Confirm any policy exceptions for room deactivation, substitute approvers, administrator overrides and approved-booking rescheduling. The current implementation does not edit approved bookings.
- Review retention and any broader visibility of the newly stored edit-field values, especially previous purpose text. M2 currently returns the diff only to the applicant; approved users may still see the action, actor, time, status and version.
- Confirm M2–M3 cancellation retention, recovery and notification ownership; repeat the isolated live flow on the reviewed release target after agreement. The default CI configuration still skips it.
- Supply and approve the authoritative Fudan calendar snapshot and correction process before production working-hour mode is accepted.



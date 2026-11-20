# M3 repair system requirements

- **Status:** Owner policies updated 17 November 2026; core backend and browser verification recorded in [completion evidence](../evidence/m3-core-completion-2026-11-17.md). Cross-module dependencies and human acceptance remain open.
- **Task / owner:** [EIE-53](https://linear.app/eie60029-group-7/issue/EIE-53) / Ayman.
- **Sources:** User-requested policies, [assignment §2](../assignment/assignment-brief.en.md); [Chinese brief](../assignment/Pj-%E4%BB%BB%E5%8A%A1%E4%B9%A6.pdf) is authoritative.
- **Reviewers:** Javid (M1), Natalia (M2), Herman (D); review pending.

## Repair rules

- **M3-R01 — One repair role** *(requested policy)*
  - One generic repair technician role; no separate electrician/plumber roles.
  - **Acceptance:** authorized technicians can act within their agreed scope; students/teachers without repair permissions cannot, including through direct API requests.
- **M3-R02 — Requester acceptance** *(requested policy)*
  - Technician marks work completed and awaiting acceptance. The original requester accepts or rejects it.
  - Rejection returns the ticket to `in_repair` (Ayman selected the draft default on 17 November 2026).
  - **Acceptance:** requester decisions are recorded; technicians cannot accept on the requester's behalf; conflicting decisions produce one outcome.
- **M3-R03 — Automatic acceptance** *(requested policy)*
  - Automatically accept completed work if the requester neither accepts nor rejects within 48 elapsed hours after submission for acceptance (owner-selected default, 17 November 2026).
  - Requester decisions require time strictly before the deadline; automatic acceptance is eligible at the deadline and runs on the next sweep. Release failure preserves pending state for retry.
  - **Acceptance:** no early automatic acceptance; prior rejection prevents it; each completion attempt has its own timer; retries/races produce one recorded outcome.
- **M3-R04 — Booking overrides and occupants** *(requested policy)*
  - Technicians may choose to cancel affected student/teacher room or seat bookings to proceed with repair, after the M3-R06 warning and confirmation.
  - Technicians can choose whether current occupants must leave or may remain; this never permits new bookings during repair.
  - **Acceptance:** confirmed cancellations and occupant instructions are recorded and communicated; unauthorized actions fail; failed booking changes are not reported as successful.
- **M3-R05 — Room unavailable during repair** *(assignment)*
  - Starting repair makes the entire room and all its seats unavailable for new bookings. Technicians cannot keep it bookable during repair.
  - Keep the repair restriction until requester or automatic acceptance; completion alone does not reopen the room. Releasing it preserves other active restrictions.
  - **Acceptance:** student/teacher booking attempts during the restriction fail, including direct requests; acceptance releases only the ticket's restriction; booking cannot bypass an in-progress repair restriction.
- **M3-R06 — Warn technicians before cancelling bookings** *(requested policy)*
  - Before cancelling bookings to proceed with repair, show the technician the affected room/seat bookings and warn that proceeding will cancel them.
  - Require explicit confirmation; declining/dismissing cancels no bookings and does not start the requested repair intervention.
  - **Acceptance:** current conflicts are rechecked before proceeding; changed conflicts require a refreshed warning/confirmation; direct requests cannot bypass confirmation; cancellations occur through M1/M2 public interfaces.
- **M3-R07 — Complete workflow** *(assignment)*
  - Retain reporting, dispatch, repair-in-progress, timeout escalation, acceptance and evaluation.
  - Completed-awaiting-acceptance differs from accepted; automatic acceptance records its source.
  - **Acceptance:** agreed actors/transitions govern each stage; overdue repairs escalate; acceptance releases only the ticket's repair restriction; evaluation stays linked to the ticket.
- **M3-R08 — Integration and audit** *(assignment + project boundaries)*
  - M3 changes availability through M1's public interface and coordinates classroom effects with M2; no access to other modules' databases or business internals.
  - D supplies permissions, notifications and audit. Record ticket, actor/process and outcome for overrides, occupant instructions, restrictions and acceptance.
  - **Acceptance:** unauthorized actions change no state; retries cause no duplicates or unrelated releases; failures remain visible for recovery.

## Decisions still open

### 20 November M2 coordination review

Natalia's request is addressed on the M3 side by preserving classroom conflict references,
pausing start before a conflicting approval, detecting an approval race after protection,
and retaining source-specific protection until coordination or safe cancellation.
`CLASSROOM_COORDINATION_REQUIRED` distinguishes this from student-booking confirmation.
Recovery preserves the original occupant choice and start time. D's temporary-password
gate is enforced in repair endpoints. See [current evidence](../evidence/eie-48-m3-coordination-2026-11-20.md).

The [consumer proposal](../../Project/contracts/m2-m3-repair-coordination-proposal.md)
recommends M3 initiating an explicitly confirmed request, M2 performing its cancellation
and own-source release, and M3 waiting for durable confirmation. Actual M2 calls, shared
authentication, notifications and final team contract agreement remain incomplete.

- **Affected-owner review:** Ayman selected 48 elapsed hours from completion, a strict requester cutoff at the deadline, 4-calendar-hour dispatch and 24-calendar-hour start escalation, requester rejection returning to repair, and requester-only ratings within seven days. Consumer/team approval remains to be recorded.
- **Ayman/team:** service hours, holidays and emergency/out-of-hours handling.
- **Ayman/Herman:** who reports/dispatches, who receives the technician role and technician ticket/room scope.
- **All owners:** affected periods/bookings, occupant notifications, existing classroom approvals, public contracts and failure/retry recovery when cancellations or room blocking only partially succeed.
- **Ayman/affected-owner review:** requester may cancel before repair starts; administrators may cancel before the acceptance stage with a reason. Original requester rates once, 1–5, within seven days of closure. Reassignment is limited to submitted/assigned tickets; repeated rejection escalates to administrator. These implemented draft rules still need team review.
- **Ayman/Herman:** unavailable requesters, evaluation visibility and notification failures.

## Verification and review

- Executed checks and requirement-to-test links are in [completion evidence](../evidence/m3-core-completion-2026-11-17.md). Real D/M1 checks exist; real M2 and D notification/audit delivery checks remain blocked by unavailable interfaces.
- Review displacement, safety while occupants remain, informed confirmation and privacy with Ayman/Javid/Natalia/Herman; responses pending.
- Follow the current root AGENTS.md: at least one other team member approves every PR; choose an affected owner/consumer for shared changes. Human acceptance is required before committing.

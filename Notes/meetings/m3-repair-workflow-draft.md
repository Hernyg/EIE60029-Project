# M3 Repair Ticket Workflow: Draft for 29 Oct Team Review

**Owner:** Ayman · **Tasks:** EIE-53 (workflow rules and acceptance examples), EIE-48 (API contracts and integration rules) · **Feeds:** EIE-44 (shared scope baseline)

**How to read this draft**

- **[Owner policy]** = a decision already recorded on 25 Oct.
- **[Proposed]** = a suggestion for the team to accept, change or reject. It is *not* agreed policy.
- IDs use the prefix `M3-W` (workflow) and `M3-AC` (acceptance) so they do not collide with M3-R01–R08.

---

## 1. Scope and assignment mapping

| Capability | Brief reference | Status |
|---|---|---|
| Fault reporting | §2 module table, M3 | Required |
| Dispatch | §2 module table, M3 | Required |
| "Under repair" status | §2 module table, M3 | Required |
| Timeout escalation | §2 module table, M3 | Required |
| Completion acceptance and rating/evaluation | §2 module table, M3 | Required |
| Hide all seats of a room while a ticket is "under repair"; restore after acceptance | §2 cross-module, M3 → M1 | Required |
| Seat state records its write source (M3 repair takedown) | §2 cross-module, M1 traceability | Required |
| Every requirement has acceptance criteria; unfinished items stay listed | §3 other requirements | Required |
| Requester can report, query status and cancel a ticket through a natural-language agent | §5 bonus, M3 examples | Optional (bonus). It implies the API must support cancel and status query |
| Photos on a report, fault categories, severity flag | Not in brief | Optional [Proposed] |
| Ethics integration (safety, transparency, fairness to displaced students) | §4 | Required in the individual paper; see §12 |

## 2. Roles and permissions

Roles come from D's RBAC. **[Owner policy]** There is one generic technician role.

| Action | Requester | Dispatcher (property admin) | Technician | System | Admin |
|---|---|---|---|---|---|
| Report a fault | ✔ | ✔ (on behalf) | – | – | ✔ |
| View own ticket | ✔ | – | – | – | ✔ |
| View all tickets | – | ✔ | – | – | ✔ |
| Dispatch / reassign | – | ✔ | – | – | ✔ |
| View assigned tickets | – | – | ✔ | – | ✔ |
| Start repair / mark complete | – | – | ✔ (assigned only) | – | – |
| Accept / reject completion | ✔ (original requester only) **[Owner policy]** | – | – | – | – |
| Auto-accept at deadline | – | – | – | ✔ **[Owner policy]** | – |
| Cancel ticket | ✔ before repair starts [Proposed] | – | – | – | ✔ any time, reason required [Proposed] |
| Rate completed ticket | ✔ | – | – | – | – |
| Cancel affected bookings at repair start | – | – | ✔ after warning + explicit confirmation **[Owner policy]** | – | – |

**Who may report** [Proposed]: any authenticated user who can see that room under M1's visibility rules. Department rooms are open to that department's students only, so only they can report on them.

## 3. State diagram

```mermaid
stateDiagram-v2
    [*] --> Submitted: report fault
    Submitted --> Assigned: dispatch
    Submitted --> Cancelled: withdraw / admin cancel
    Assigned --> Assigned: reassign
    Assigned --> InRepair: start repair
    Assigned --> Cancelled: withdraw / admin cancel
    InRepair --> PendingAcceptance: mark complete
    InRepair --> Cancelled: admin cancel
    PendingAcceptance --> Closed: accept / auto-accept
    PendingAcceptance --> InRepair: reject (reopen)
    Closed --> [*]
    Cancelled --> [*]
```

| State | Meaning | Room blocked in M1? |
|---|---|---|
| Submitted | Reported, not yet assigned | No |
| Assigned | Technician assigned, repair not started | No |
| InRepair | Technician has started repair | **Yes** |
| PendingAcceptance | Technician says done; requester deciding; deadline running | **Yes** **[Owner policy]**: blocked until acceptance |
| Closed | Accepted (manual) or auto-accepted; `closure_reason` records which | No (block released) |
| Cancelled | Withdrawn or admin-cancelled; `cancel_reason` recorded | No |

**[Owner policy]** Repair start blocks the **entire room (all seats)** until acceptance. The earlier "seats stay bookable during repair" proposal is superseded. Fault severity therefore no longer decides seat vs room; see §5 for what severity does.

## 4. Transition table

| ID | From → To | Trigger | Actor | Guard (must be true) | Effects |
|---|---|---|---|---|---|
| M3-W-T01 | (none) → Submitted | Report fault | Requester / Dispatcher / Admin | Room exists and is visible to reporter; description non-empty | Notify dispatcher; audit |
| M3-W-T02 | Submitted → Assigned | Dispatch | Dispatcher / Admin | Technician exists with the technician role | Notify technician and requester; audit |
| M3-W-T03 | Assigned → Assigned | Reassign | Dispatcher / Admin | New technician has the role | Notify old and new technician; audit |
| M3-W-T04 | Assigned → InRepair | Start repair | Assigned technician | Expected completion time entered; conflict check run; if conflicts exist, technician has explicitly confirmed cancellations and chosen the occupant decision (§8) | M3 → M1 room block applied; affected bookings cancelled; notifications; audit |
| M3-W-T05 | InRepair → PendingAcceptance | Mark complete | Assigned technician | Completion note entered | Acceptance deadline starts; notify requester; room stays blocked; audit |
| M3-W-T06 | PendingAcceptance → Closed | Accept | Original requester | Deadline not yet passed | Release M3 block (M1 restores seats only if no other block remains); enable rating; audit |
| M3-W-T07 | PendingAcceptance → Closed | Auto-accept | System | Deadline passed with no decision | Same as T06, flagged `closure_reason = auto_accepted`; notify requester; audit |
| M3-W-T08 | PendingAcceptance → InRepair | Reject | Original requester | Reason entered; deadline not passed | Room stays blocked; notify technician and dispatcher; reopen count + 1; audit |
| M3-W-T09 | Submitted/Assigned → Cancelled | Withdraw | Requester | Repair not yet started | No M1 effect (never blocked); audit |
| M3-W-T10 | Submitted/Assigned/InRepair → Cancelled | Admin cancel | Admin | Reason entered | If InRepair: release M3 block; audit |
| M3-W-T11 | Closed → (new linked ticket) | Follow-up report | Original requester | Within 7 days of closure [Proposed] | New ticket in Submitted, linked to the original; original stays Closed |

## 5. Timing, escalation and severity rules [Proposed]

All durations are placeholders for discussion. Tune them with demo data.

| Rule | Proposed value | Behaviour |
|---|---|---|
| Dispatch deadline | 4 working hours after Submitted | Escalate level 1: notify admin |
| Start deadline | 1 working day after Assigned | Escalate level 1: notify dispatcher and admin |
| Repair overrun | When `now > expected_completion` while InRepair | Notify technician and admin; technician must update the expected completion, which re-runs the conflict check for the extended window |
| Acceptance deadline | 48 calendar hours after Mark complete | Auto-accept (T07). Calendar, not working, hours, because a blocked room costs students seats over weekends |
| Repeated rejection | 2nd rejection of the same ticket | Escalate level 2: notify admin; suggest reassignment |
| Severity flag | `Normal` / `Safety hazard` | Does **not** choose seat vs room (whole room is policy). A safety hazard shortens the SLAs above and forces occupants to leave at repair start (§8) |

## 6. Rejection, reopening and cancellation [Proposed]

- **Rejection:** the requester must give a reason. The ticket returns to InRepair with the same technician unless the dispatcher reassigns. The room **stays blocked** throughout, consistent with the owner policy.
- **Reopening after closure:** not a state change. It creates a new linked ticket within 7 days (T11). This protects auto-accepted tickets where the fault was not actually fixed.
- **Cancellation:** the requester may withdraw before repair starts (this also supports the bonus agent's "cancel ticket"). Once InRepair, only an admin may cancel, with a reason, because a block and possibly cancelled bookings are already in play.

## 7. Rating and visibility [Proposed]

- The original requester may rate once, 1–5 plus an optional comment, after Closed (including auto-accepted tickets), within 7 days.
- Visible to: the requester, the assigned technician (own tickets), and admin/dispatcher. Not public.
- Admin sees per-technician aggregates. Technicians see ratings but not other tickets' requesters' identities beyond their own tickets.

## 8. Conflict warning and booking cancellation at repair start

**[Owner policy]** Technicians may cancel affected room/seat bookings after a conflict warning and explicit confirmation. They also decide whether current occupants leave or remain.

Flow at T04:

1. Technician enters the expected completion time.
2. The system queries M1 for individual bookings in the room overlapping `[now, expected_completion]`, and M2 for approved whole-room bookings overlapping the same window.
3. If any exist, a **conflict warning** lists each affected booking: who, when, and its source (M1 or M2).
4. The technician either confirms cancellation of all listed bookings or does not start the repair (the ticket stays Assigned).
5. The technician chooses the **occupant decision** for people in the room now: `leave` or `remain`. [Proposed] If the ticket carries the safety-hazard flag, `remain` is not offered.
6. On confirmation: the M3 block is applied first, then the listed bookings are cancelled with reason code `MAINTENANCE`, and each booker is notified through D.

[Proposed] Bookings cancelled for maintenance are **not** counted as student violations. Students can rebook through M1's history/rebooking feature once the room reopens.

Bookings that start after `expected_completion` are not cancelled automatically. If the repair overruns, the overrun rule in §5 re-runs the check for the longer window.

## 9. M1 and M2 interactions

| Direction | Interaction | Notes |
|---|---|---|
| M3 → M1 | Apply block on room when repair starts; release when the ticket closes or is cancelled | Seat state records `source = M3 repair takedown` and the ticket ID (brief §2) |
| M3 → M1 | Cancel listed individual bookings, with reason `MAINTENANCE` and a "no violation" flag | New M1 API needed |
| M1 → M3 | List bookings overlapping a room and time window | New M1 API needed |
| M3 → M2 | Cancel approved whole-room booking with reason `MAINTENANCE` | New M2 API; M2's own approve/reject rollback is unchanged |
| M2 → M3 | List approved whole-room bookings overlapping a window | New M2 API |
| M2 | New requests or approvals for a blocked room during repair | Open question (§11) |
| Overlap | M2 block and M3 repair on the same room/time | Both are blocks in M1. The room reopens only when **no** block remains |
| Overlap | Two M3 tickets on the same room | Each has its own block. Closing one does not reopen the room while the other is open |

**Design consequence for M1:** seat state cannot be a single value. It must hold a **set of block records** (source + reference ID), and the room is bookable only when that set is empty. This is also what makes the "write source" traceability requirement work.

## 10. Data the module stores

**Ticket:** ID; requester ID; room ID; optional seat ID; description; category [Proposed]; severity flag; photos [Proposed]; status; assigned technician; created, assigned, started and completed timestamps; expected completion; completion note; acceptance deadline; `closure_reason` / `cancel_reason`; rejection history (reason, time); reopen count; escalation level; M1 block reference; occupant decision; list of cancelled booking IDs and who confirmed; rating and comment; linked-ticket ID.

**Dependencies on D:**

- **Identity/RBAC:** the roles in §2, and "original requester" identity.
- **Room and seat master data:** valid room/seat IDs and visibility.
- **Notification service:** dispatch, completion, acceptance deadline, escalation, booking cancellation.
- **Audit log:** every transition, cancellation (with actor and affected booking IDs), auto-acceptance, escalation, rating.

## 11. Acceptance examples (Given / When / Then)

### Successful scenarios

**M3-AC-S1: Happy path, no conflicts**
- **Given** a student has reported a broken light in Room A, a dispatcher has assigned Technician T, and Room A has no bookings in the next 4 hours
- **When** T starts repair with an expected completion in 3 hours, marks it complete, and the student accepts before the deadline
- **Then** the ticket goes Assigned → InRepair → PendingAcceptance → Closed; all Room A seats are unbookable from repair start until acceptance; they reappear after acceptance; M1 seat history shows source `M3` with this ticket ID (T04, T05, T06)

**M3-AC-S2: Start repair with conflicts, technician confirms**
- **Given** Room A has two M1 seat bookings and one approved M2 whole-room booking inside T's expected repair window
- **When** T starts repair, sees the conflict warning listing all three, confirms cancellation and chooses `leave` for current occupants
- **Then** the room is blocked first, the three bookings are cancelled with reason `MAINTENANCE` and no violations recorded, every booker is notified, and the audit log lists the cancelled booking IDs and T as confirmer (T04)

**M3-AC-S3: Auto-acceptance**
- **Given** a ticket is PendingAcceptance and the requester has not responded for 48 hours
- **When** the deadline passes
- **Then** the system closes the ticket with `closure_reason = auto_accepted`, releases the M3 block, M1 restores the seats, the requester is notified, and the audit log records the system as actor (T07)

**M3-AC-S4: Withdrawal before repair starts**
- **Given** a ticket is Assigned and repair has not started
- **When** the requester withdraws it
- **Then** the ticket is Cancelled, no M1 block was ever applied so no seat changes, and the technician is notified (T09)

### Rejected scenarios

**M3-AC-R1: Wrong technician acts**
- **Given** a ticket is assigned to Technician T
- **When** a different technician tries to start repair or mark it complete
- **Then** the action is refused, the status does not change, no block is applied, and the attempt is audited (T04/T05 guard)

**M3-AC-R2: Conflicts present but not confirmed**
- **Given** the conflict warning lists existing bookings
- **When** the technician does not confirm cancellation
- **Then** repair does not start, the ticket stays Assigned, the room is not blocked, and no bookings are cancelled (T04 guard)

**M3-AC-R3: Requester cancels after repair started**
- **Given** a ticket is InRepair
- **When** the requester tries to withdraw it
- **Then** the request is refused with a message that only an admin can cancel at this stage; the block stays (T09 guard, T10)

**M3-AC-R4: Requester tries to decide after auto-acceptance**
- **Given** the ticket has already been auto-accepted
- **When** the requester clicks "reject"
- **Then** the action is refused because the ticket is Closed, and the requester is offered the follow-up report option within 7 days (T11)

**M3-AC-R5: Competing accept and auto-accept**
- **Given** the requester accepts at the same moment the deadline fires
- **When** both actions reach the system
- **Then** exactly one transition succeeds, the other is refused as "already closed", and there is only one release of the block

### Failure scenarios

**M3-AC-F1: M1 unavailable when applying the block**
- **Given** the technician has confirmed the conflict warning
- **When** the M3 → M1 block call fails or times out
- **Then** the ticket does not enter InRepair, no bookings are cancelled, the technician sees an error with a retry option, and the failure is audited

**M3-AC-F2: Some booking cancellations fail**
- **Given** the block was applied successfully
- **When** one of the listed bookings cannot be cancelled (e.g. the M2 call fails)
- **Then** the block stays, the failed bookings are retried and flagged to the technician and admin, and the audit log shows which ones are still open

**M3-AC-F3: Rejection and reopening**
- **Given** a ticket is PendingAcceptance
- **When** the requester rejects it with a reason
- **Then** the ticket returns to InRepair, the room stays blocked, the technician and dispatcher are notified, and the reopen count increases; on a second rejection, escalation level 2 is triggered (T08, §5)

## 12. Open questions with proposed answers (for team review, not agreed)

| # | Question | Proposed answer |
|---|---|---|
| 1 | Who dispatches, and can technicians self-claim? | Dispatcher/admin dispatches; no self-claim in v1 |
| 2 | Do working hours apply to the dispatch/start SLAs? | Yes for those two, calendar hours for the acceptance deadline |
| 3 | Should an admin be able to block a room at report time for a safety hazard, before repair starts? | Open. It would extend the owner policy that blocking starts at repair start, so the team should decide |
| 4 | Should M2 refuse or queue new approvals for a blocked room? | Refuse, with a message pointing to the repair ticket |
| 5 | Sync API or events between M3 and M1/M2? | Decide with Herman's architecture. The scenarios above need the block and cancellations to be reliable and idempotent either way |
| 6 | Should ratings be visible to technicians per requester? | Technician sees ratings on their own tickets only |
| 7 | What happens to a booking that starts after the expected completion, if repair overruns? | Re-check at overrun and warn again (§8) |

## 13. Ethics notes for the individual paper

- **Safety:** the occupant decision `remain` could put people at risk. The safety-hazard flag removes that option [Proposed].
- **Transparency and fairness to displaced students:** cancelled students are notified, not penalized, and can rebook easily.
- **Accountability:** every cancellation names the technician who confirmed it and the bookings affected, and auto-acceptance is visibly marked as system-driven so it cannot hide an unfixed fault.
- **Open concern to record:** auto-acceptance may close a ticket the requester never saw. The follow-up ticket (T11) mitigates this, but whether 48 hours is fair is still an open question.

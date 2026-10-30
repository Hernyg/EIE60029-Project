# Meeting summary — 25 October 2026

**Purpose:** agree the Campus Resource Service Platform's scope, module responsibilities, booking policies, repair interactions and next planning tasks.

**Status:** AI-generated historical meeting summary, prepared 30 October 2026; pending participant review. This is evidence of the discussion, not signed-off requirements or an implementation approval. The recording contains overlapping voices and transcription errors, so individual statements are not attributed to speakers.

**Sources:** [full timestamped transcript](meeting-2026-10-25-transcript.md); [meeting worksheet](implementation-plan.md); [English assignment translation](../assignment/assignment-brief.en.md). The [original Chinese assignment](../assignment/Pj-%E4%BB%BB%E5%8A%A1%E4%B9%A6.pdf) remains authoritative. Existing requirement documents retain their own draft/review status.

## Main outcomes

- Keep the implementation small while retaining the assignment's required workflows. Prefer a simple usable interface over extra features and elaborate presentation.
- Retain the module split: Javid — M1 seat reservations; Natalia — M2 classroom reservations/approvals; Ayman — M3 repair tickets; Herman — D/shared capabilities and infrastructure. The recording confirms the division of work; named ownership is cross-checked against the project documents rather than inferred from voice labels.
- Favor Python/FastAPI for the backend and a WeChat mini program for the frontend. PostgreSQL, Docker and cloud hosting were discussed. Publishing the mini program needs investigation before it becomes a delivery assumption.
- The later seat-booking discussion converges on **two active bookings**, **up to four hours per booking**, and **eight hours per rolling 24 hours**. This supersedes earlier brainstorming about one booking or four total hours per calendar day within the meeting.
- Use one generic technician role. Technicians may need to override existing bookings, with a warning/confirmation and notifications; do not add trade-specific staffing and scheduling without a requirement.
- Prepare module requirement documents and individual tasks, then reconvene on Thursday. This is the historical target mentioned in the recording, not a newly assigned deadline.

## Discussion and working directions

### Ownership, architecture and interface — approximately 00:00–00:30 and 01:40–01:50

The repository separates application code in `Project/` from requirements and process evidence in `Notes/`. The team reviewed the shared layer, module responsibilities and a role-based flow for students, teachers and technicians.

Python/FastAPI was favored because of existing familiarity and tooling support. A WeChat mini program was preferred over maintaining separate web and mobile applications. Ayman was asked to help with the initial frontend approach because of prior mini-program experience; this did not mean he would do all frontend work alone. Docker and cloud deployment were discussed, and PostgreSQL was mentioned near the end of the requirements discussion. Exact versions, boundaries and deployment arrangements still need a reviewed record.

The proposed login is student number and password, with a verified WeChat account link for easier subsequent login. Teacher and technician identity/provisioning details were not settled. The group raised uncertainty about the account/identity requirements for publishing a WeChat mini program and suggested asking a TA or someone with relevant experience. This was speculation, not a verified platform rule.

Bilingual English/Chinese support was discussed. Following the system's light/dark setting, or providing a toggle, was suggested subject to mini-program support. These are discussed additions, not proof of assignment requirements.

### M1: student seat bookings — approximately 00:25–00:40 and 01:00–01:45

The discussion moved through several alternatives before reaching the later working direction:

- Students may hold at most two active reservations; they may not book overlapping seats/rooms for themselves.
- A booking lasts one, two, three or four whole hours, with starts on quarter-hour boundaries. A three-day advance window was discussed; seven days also appeared during brainstorming and should not silently replace the current three-day draft.
- The allowance is eight hours within a rolling 24-hour window, with no midnight reset. Finishing a booking frees an active-booking slot but does not immediately restore used hours.
- The concrete example was using 08:00–12:00 and 12:00–16:00: there is no new allowance at 16:00, and the first hour becomes available at 09:00 the next day as used time ages out.
- Early checkout releases the seat and returns unused reserved time. Without checkout, a checked-in booking ends at its scheduled expiry. Forgetting checkout alone was not the intended violation.
- Check-in is required within 15 minutes of the booking start. A changing room-associated code/QR code was discussed; location checks were an idea rather than a settled requirement. Booking on behalf of friends was excluded to avoid extra complexity and quota avoidance.
- No-shows release the seat and record violations. The later penalty discussion describes a rolling 30-day violation window, three/six/nine-mark thresholds, seven- and fourteen-day bans, and a maximum thirty-day ban. The current M1 draft formalizes the threshold-to-duration mapping; review it for boundary conditions and appeals.
- Teacher bookings were described as unrestricted compared with student quotas. Precisely which restrictions are waived, and how combined student/teacher/TA roles interact, remains important to clarify.

The no-show treatment of booked hours was discussed as charging unused bookings, but the current M1 draft still lists that allowance treatment as open. Do not implement it solely from this summary.

### M2: whole-classroom reservations — approximately 00:08–00:14 and 01:40–01:45

Teachers apply for whole-room reservations; room occupation must prevent individual seat reservations for the affected period. The reverse conflict—students already holding seats when a teacher wants the room—received particular attention.

A proposal allowed a teacher to book below a configurable occupancy threshold, initially discussed as 50%, and transfer affected students to an equivalent nearby room with notification. Natalia was identified as the M2 owner for this area, with help from the others. The recording does not settle exact threshold boundaries, capacity guarantees, what happens when relocation fails, or transaction/retry behavior. The current M2 draft still treats the conflict policy as unresolved.

No added advance-window or duration quotas were favored for teachers. That does not remove required permissions, room availability, multilevel approval or approval-timeout behavior.

### M3: repair workflow and booking conflicts — approximately 00:14–00:24, 00:39–01:05 and 01:20–01:30

The group explored specialized technician categories and working hours, then simplified to one generic repair role. A simple ticket form with title, description and priority was favored. Teacher-versus-student ticket priority was discussed, including a blanket teacher-first queue; eligibility, priority policy and fairness still need review.

The expected workflow includes reporting, dispatch, repair, completion, requester acceptance/rejection and evaluation. Completion should notify the requester. A seven-day automatic-acceptance period was discussed after an earlier thirty-day example; rejection would return the issue for more work. The current requirement draft leaves the numeric deadline open, so seven days remains a recorded proposal requiring confirmation.

Repair work may conflict with occupied or reserved rooms. The working direction gives technicians the ability to cancel affected bookings after seeing the impact and explicitly confirming. They may decide whether current occupants can remain while the work is performed. Notifications and traceable outcomes are needed.

The later discussion checks the assignment and acknowledges that **a room under repair must make all its seats unavailable**. Earlier suggestions about allowing new bookings during minor repairs should not be treated as the outcome. Completion, acceptance and reopening must follow the assignment and the current M3 draft; allowing existing occupants to remain does not make the room available for new bookings.

### Wrap-up — approximately 01:53–01:55

The group acknowledged that not everything had been decided. Herman would create a task for each person to bring to the next Thursday meeting. Starting development after that meeting was conditional on defining and agreeing the remaining details. The recording also contains unrelated conversation before and after the wrap-up; it is preserved in the full transcript but excluded from these project conclusions.

## Reconcile before implementation

| Topic | Recording versus current baseline | Required follow-up |
| --- | --- | --- |
| Conversational business agent | Called optional in the conversation. Assignment §5 requires the additional task after the main requirements. The conversation also suggests direct database access. | Retain the agent in the plan and use each module's public business interfaces; do not let it access another module's database/internal implementation. |
| Seat allowances | Early suggestions vary; the later discussion reaches two active bookings and eight rolling hours. | Follow the explicit [M1 draft](../requirements/m1-seat-booking.md), subject to review, and finalize cancellation/no-show accounting and exact boundaries. |
| Classroom displacement | Configurable 50% threshold and student relocation were proposed. | Javid/Natalia must resolve the policy and failure behavior before implementing it; the [M2 draft](../requirements/m2-room-booking.md) still marks this open. |
| Repair acceptance | Seven days was discussed; the [M3 draft](../requirements/m3-repairs.md) leaves the deadline undecided. | Ayman and affected owners confirm the deadline, timer start and rejection behavior. |
| Repair availability | Early discussion permits some minor-repair bookings; later discussion recognizes the assignment's room-wide block. | Preserve the block until acceptance and coordinate existing bookings through public interfaces. |
| Platform and deployment | Mini-program publishing requirements and hosting choices were discussed without verification. | Verify account/publishing eligibility, access, environments and the fallback demonstration route before committing to delivery. |

## Follow-up actions for review

These consolidate the work discussed; they do not create new Linear issues, assert completion or assign fresh deadlines.

| Owner | Next reviewable result | Existing reference |
| --- | --- | --- |
| Javid | Finalize seat limits, rolling allowance examples, check-in/out, no-shows and ban behavior; review M2/M3 interactions. | EIE-51 / [M1 requirements](../requirements/m1-seat-booking.md) |
| Natalia, with Javid | Finalize whole-room approval/conflict behavior, including any threshold/relocation proposal and failure handling. | EIE-52 / [M2 requirements](../requirements/m2-room-booking.md) |
| Ayman | Finalize the simple repair workflow, requester acceptance, override confirmation, notifications and room blocking; investigate the mini-program starting point. | EIE-53 / [M3 requirements](../requirements/m3-repairs.md) |
| Herman, with all module owners | Record shared-layer ownership, stack/login choices, public contracts and infrastructure assumptions; keep agent instructions aligned with reviewed requirements. | EIE-44, EIE-45, EIE-46, EIE-47, EIE-48 / [shared decisions](../decisions/shared-decisions.md) |
| All owners | Review these notes, resolve contradictions, agree a small first delivery and retain evidence of human verification of AI-generated work. | EIE-44, EIE-49, EIE-50 / [meeting worksheet](implementation-plan.md) |

## Limits of this summary

This summary uses the complete machine transcript and the existing project documents. It has no verified speaker-level attribution or manually measured transcription accuracy. Names, technical terms and overlapping speech may be wrong in the source transcript. Existing requirements were not edited or marked approved as part of this transcription task.

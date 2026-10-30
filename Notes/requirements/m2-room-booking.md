# M2 whole-room booking requirements

- **Status:** Draft, 25 October 2026; unanswered policies below block the affected features.
- **Task / owner:** [EIE-52](https://linear.app/eie60029-group-7/issue/EIE-52) / Natalia. Review: Javid (M1), Herman (D), Ayman (M3), pending.
- **Sources:** [Assignment §2](../assignment/assignment-brief.en.md), [project plan §2.2](../meetings/implementation-plan.md), user decisions on 25 October 2026. [Chinese brief](../assignment/Pj-%E4%BB%BB%E5%8A%A1%E4%B9%A6.pdf) is authoritative.
- **Scope:** whole-room applications and approvals; individual seat bookings remain in [M1](m1-seat-booking.md). M1 student limits do not automatically apply to M2.

## Requirements and acceptance

- **M2-R01 — Apply:** only teachers may submit room applications, with room, time period and purpose; permissions come from D. No added advance-window, minimum-notice, duration or application-count limits for teachers. Room availability, opening hours, permissions, required multilevel approval and approval timeout still apply. **Check:** eligible teacher requests succeed without student quotas; non-teachers and invalid requests create no application. Required fields need final review.
- **M2-R02 — Multilevel approval:** applications pass an ordered chain of authorized approvers, who approve or reject. **Check:** final approval requires every required stage; users cannot skip stages or approve without permission. Roles/order remain open.
- **M2-R03 — Timeout:** automatically cancel applications when approval times out. **Check:** expiry prevents later approval and releases any associated occupation; retries do not duplicate cancellation. Timeout per stage and exact boundary remain open.
- **M2-R04 — Occupy/release:** final approval blocks every seat in the room for the reserved period through M1; rejection/timeout releases only this application's occupation. **Check:** real network calls enforce the block; other reservations/restrictions survive release; conflicts/failures cannot be reported as successful approval.
- **M2-R05 — Status/withdrawal:** applicants query their own application and withdraw it; transition/withdrawal limits need agreement. **Check:** unauthorized access fails; allowed withdrawal releases its occupation; rejected withdrawal leaves state unchanged. Source: assignment §5's agent-operation examples.
- **M2-R06 — Repair intervention:** no booking of rooms under repair until repair acceptance. Technicians may cancel affected room bookings after a conflict warning and explicit confirmation, per [M3](m3-repairs.md). **Check:** repair blocks cannot be bypassed; confirmed cancellation is traceable and communicated; failed cancellations remain visible.

## Crucial questions

- **Natalia/Herman:** which rooms may each teacher request, and do violation bans also block room applications?
- **Natalia/Herman:** who approves at each level, in what order, and who substitutes for an unavailable approver? May anyone approve their own application?
- **Natalia/Javid:** if seats are already booked, reject the room approval or cancel seat bookings with notice? Do pending applications hold availability?
- **Natalia:** timeout per approval stage? The assignment requires automatic timeout cancellation but gives no numeric duration; it specifies no numeric M2 advance-window or duration limits.
- **Natalia:** when may applicants edit/withdraw, and does an edit restart approval? What happens if withdrawal races with approval?
- **All affected owners:** notification recipients, retry/recovery rules and handling of existing approvals after room closure or repair cancellation?

## Verification and review

- All requirements: draft/unimplemented; code, test and review evidence pending under EIE-52. Planned: permission/workflow tests, controllable-clock expiry tests, interface checks and real M1/D/M3 network tests for conflicts, concurrency and retries. None run.
- Review fair room access, displaced seat users and applicant privacy with Natalia/Javid/Herman; responses pending. Cross-module changes need two approvals and consumer review; human acceptance before committing.

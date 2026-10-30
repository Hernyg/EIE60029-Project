# M1 seat booking requirements

- **Status:** Draft, 25 October 2026; implementation and verification evidence pending.
- **Task / owner:** [EIE-51](https://linear.app/eie60029-group-7/issue/EIE-51) / Javid.
- **Sources:** [Project plan §2.1](../meetings/implementation-plan.md), latest user policy (two active bookings and eight hours per rolling 24 hours), [assignment Appendix 1 and §2](../assignment/assignment-brief.en.md). [Chinese brief](../assignment/Pj-%E4%BB%BB%E5%8A%A1%E4%B9%A6.pdf) is authoritative.
- **Reviewers:** Herman (D), Natalia (M2), Ayman (M3); review pending.

## Booking rules

- **M1-R01 — Search and eligibility** *(assignment)*
  - Search available rooms/seats by time and fixed-outlet or power-track availability.
  - Department-owned rooms admit only that department's students; respect opening hours, permissions and active restrictions.
  - **Acceptance:** matching eligible seats appear; conflicting, closed or unauthorized bookings are rejected, including direct API attempts.
- **M1-R02 — Duration, start times and booking window** *(requested policy + assignment maximum)*
  - Students book for 1, 2, 3 or 4 whole hours, starting at :00, :15, :30 or :45; for example, 14:45–15:45 or 10:15–12:15.
  - Students book up to three days ahead. Maximum four hours per student booking; retain the assignment's configurable per-reservation maximum. Teacher seat-booking exemptions are unresolved under M1-R04; whole-room teacher bookings follow M2.
  - **Acceptance:** otherwise eligible examples above succeed; reject fractional-hour durations, starts outside quarter-hour boundaries, or requests exceeding the advance window or duration maximum without creating a reservation.
- **M1-R03 — Student reservation limit** *(requested policy)*
  - A student can hold at most two active bookings (upcoming or checked-in), each lasting up to four hours, with no overlap across seats or rooms.
  - Maximum eight hours per rolling 24 hours; booked time reserves allowance, and early checkout returns unused time. This replaces the previous reservation-count-per-24-hours rule.
  - Completing a booking frees an active-booking slot but does not refund used hours. Used time in completed bookings remains counted until each portion is more than 24 hours old; early checkout immediately refunds only the unused portion.
  - Charged time stops counting as it falls outside the rolling window; there is no midnight reset. Forty-five minutes remaining cannot fund a booking, but if another 15 minutes ages out, a one-hour booking becomes possible, subject to other rules.
  - **Acceptance:** two otherwise eligible four-hour bookings succeed; a third active booking or a request exceeding remaining hours fails. Concurrent requests cannot bypass either limit; allowances remain separate by student.
  - **Acceptance example:** after fully using 08:00–12:00 and 12:00–16:00 bookings, no allowance is restored at 16:00. At 09:00 the next day, the first hour has left the rolling window, allowing a new one-hour booking, subject to other reservations and rules.
- **M1-R04 — Teachers** *(requested policy)*
  - Teachers have no booking limit; exactly which student limits are waived remains open.
  - **Acceptance:** agreed exemptions apply only to verified teachers; occupied seats, room restrictions and M2 approvals still apply.

## Attendance and other functions

- **M1-R05 — Check-in** *(assignment)*
  - Use a daily changing, room-specific code: enter it on web or scan the QR code in WeChat if supported.
  - **Acceptance:** valid code and reservation permit check-in; wrong/expired codes, unauthorized users and cancelled bookings fail; retries do not duplicate attendance.
- **M1-R06 — Checkout** *(requested policy)*
  - Early checkout releases remaining seat time, frees an active-booking slot and returns unused reserved time; elapsed booking time remains charged.
  - Without manual checkout, automatically end a checked-in booking at expiry and charge its full booked duration. Unchecked-in bookings follow M1-R07 no-show cancellation instead; their allowance treatment remains open.
  - Manual or automatic completion cannot reset the rolling allowance; retain the charged-time history after the booking ends.
  - **Acceptance:** checking out two hours into one of two four-hour bookings returns two hours and permits a replacement booking within that allowance. Repeated checkout cannot refund twice; independent restrictions remain effective.
- **M1-R07 — Reminders and no-shows** *(assignment)*
  - Remind at T−15 minutes and, if unchecked-in, T+10.
  - After T+15 without check-in: cancel, release the seat, notify and record one violation.
  - **Acceptance:** checked-in users avoid no-show actions; retries/restarts create no duplicate violations or releases; notification failures remain recoverable.
- **M1-R08 — History** *(assignment)*
  - View personal history and rebook a previous seat under current booking rules.
  - **Acceptance:** unavailable seats cannot be rebooked; other users' private history is inaccessible.
- **M1-R09 — Administration** *(assignment)*
  - D manages rooms, seats, hours, configuration and role permissions; authorized operations users view scoped reservations.
  - **Acceptance:** permitted actions/views succeed; unauthorized access fails; configuration changes follow agreed effective-time rules.
- **M1-R10 — Integration** *(assignment)*
  - M2 classroom approvals block seats for their period; rejection/timeout releases the associated block. M3 repairs block seats until acceptance under the assignment flow.
  - Technicians may cancel affected room/seat bookings to proceed with repair after seeing a conflict warning and explicitly confirming. The room and all seats remain unavailable for new bookings until repair acceptance.
  - Use public interfaces; record source module and record ID; releasing one restriction preserves others.
  - **Acceptance:** real network flows enforce blocks; concurrent calls/retries cause no duplicate or unrelated releases; failures are visible.
- **M1-R11 — Escalating booking bans** *(requested policy; additional to assignment violation recording)*
  - Count a user's violation marks within a rolling 30-day window. Each no-show under M1-R07 records one mark.
  - Reaching three marks triggers a seven-day ban on creating new bookings; three more (six total in the window) triggers 14 days; three more (nine total) triggers 30 days.
  - Evaluate thresholds when a new mark is recorded; marks outside the rolling window do not count. Expiring marks do not by themselves cancel an already imposed ban.
  - Notify the user of the reason and ban expiry. Enforce the ban through the interface and direct booking requests, including rebooking.
  - **Acceptance:** marks 1–2 trigger no ban; marks 3, 6 and 9 trigger their respective durations when all required marks are within 30 days. Retried recording cannot duplicate a mark or restart a ban; new bookings are denied during the ban and become eligible after expiry, subject to other rules.

## Decisions still open

- **Assignment interpretation:** whole-hour units apply to duration; quarter-hour start times are the requested team policy. The assignment does not explicitly restrict start times to :00.

- **Javid/Herman:** three-day advance window (calendar days versus rolling 72 hours), time zone, cross-midnight and back-to-back bookings. Define exact rolling-window boundaries, how future bookings reserve allowance across windows, and time-accounting precision/rounding.
- **Javid/Natalia/Herman:** exact teacher exemptions and seat versus classroom eligibility.
- **Javid:** cancellation rules and allowance treatment for voluntary cancellation, no-shows and technician cancellations; ended/cancelled bookings no longer occupy an active-booking slot.
- **Javid/Herman:** check-in window, code rotation/display, cutoff races/restart handling, late-created reminders and missing department data.
- **Javid/Herman:** configuration effects on existing bookings, statistics, history/violation visibility and retention, appeals and notification recovery.
- **Javid/Herman:** ban start/expiry boundaries, replacement versus extension of an active ban, existing-booking treatment, corrected/appealed marks, repeated threshold crossings as marks expire, and escalation beyond nine marks. Confirm role coverage with the teacher-exemption policy; do not assume teachers are exempt from bans.
- **All owners:** public contracts, existing-booking treatment for classroom interventions, and notification/recovery details for technician-confirmed repair cancellations; see [M3 requirements](m3-repairs.md).

## Verification and review

- Planned: behaviour/permission/API tests; controllable-clock boundary tests; real database concurrency tests; real D/M2/M3 network tests; interface checks. No application tests run.
- Review fair access, unlimited teacher usage, attendance privacy and mistaken no-show records with Javid/Herman and affected owners; responses pending.
- Cross-module/shared changes require at least two approvals and consumer review. Human acceptance is required before committing.

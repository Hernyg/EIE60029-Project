# M1 seat booking requirements

- **Status:** Draft, 25 October 2026; updated 29 October 2026 with M1-R12 allowance accounting, allowance examples A1–A6 and proposed answers P-01–P-14 for the 29 October meeting. Proposals are **not agreed**; implementation and verification evidence pending.
- **Task / owner:** [EIE-51](https://linear.app/eie60029-group-7/issue/EIE-51) / Javid. M2/M3 availability contract: [M1 availability contract proposal](../decisions/m1-availability-contract-proposal.md) ([EIE-48](https://linear.app/eie60029-group-7/issue/EIE-48)).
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
  - **Acceptance example:** after fully using 08:00–12:00 and 12:00–16:00 bookings, no allowance is restored at 16:00. At 09:00 the next day, the first hour has left the rolling window, allowing a new one-hour booking, subject to other reservations and rules. Under the proposed M1-R12 rule this remains true, and example A4 below states the exact boundary (the next day's 08:00 start is the earliest permitted).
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
  - **Proposed contract:** [M1 availability contract proposal](../decisions/m1-availability-contract-proposal.md), examples C1–C12; pending Natalia/Ayman/Herman review.
- **M1-R11 — Escalating booking bans** *(requested policy; additional to assignment violation recording)*
  - Count a user's violation marks within a rolling 30-day window. Each no-show under M1-R07 records one mark.
  - Reaching three marks triggers a seven-day ban on creating new bookings; three more (six total in the window) triggers 14 days; three more (nine total) triggers 30 days.
  - Evaluate thresholds when a new mark is recorded; marks outside the rolling window do not count. Expiring marks do not by themselves cancel an already imposed ban.
  - Notify the user of the reason and ban expiry. Enforce the ban through the interface and direct booking requests, including rebooking.
  - **Acceptance:** marks 1–2 trigger no ban; marks 3, 6 and 9 trigger their respective durations when all required marks are within 30 days. Retried recording cannot duplicate a mark or restart a ban; new bookings are denied during the ban and become eligible after expiry, subject to other rules.

## Allowance accounting — proposed 29 October 2026, pending review

### M1-R12 — Allowance accounting

*(Requested policy, refining M1-R03 and M1-R06; proposal by Javid, pending Herman and team review.)*

- **Charged time.** Each booking contributes a charged interval:

  | Booking state | Charged interval |
  | --- | --- |
  | Upcoming or checked-in | Whole booked interval (reserved) |
  | Completed at its end | Whole booked interval |
  | Early checkout at time *t* | Start to *t*, rounded **up** to the next whole minute |
  | Cancelled by the student before start | Nothing |
  | Cancelled by the student after start, not checked in, before T+15 | Start to cancellation time, rounded up to the minute; no violation |
  | No-show cancelled at T+15 (M1-R07) | Start to T+15 (15 minutes), plus one violation mark |
  | Cancelled by M2/M3 restriction or D administration, not checked in | Nothing; no violation |
  | Checked-in booking ended by a restriction (`checked_in_occupants: end`) | Start to end time, as early checkout; no violation |

- **Rule.** A new booking `[s, e)` is accepted only if **every** 24-hour window `[x, x + 24h)` contains at most **480 charged minutes** of that student's bookings, counting the new booking. Intervals are half-open, so a booking ending 12:00 and one starting 12:00 do not overlap.
- **Consequences.** The result does not depend on when the request is made: a booking two days ahead is checked against the windows around it, not against "now". There is no midnight reset; each charged minute stops counting exactly 24 hours after it occurred.
- **Implementation note (not a contract):** the maximum over all windows occurs at a breakpoint, so it is sufficient to check windows starting at each charged interval's start or end, or 24 hours before one of them, within `[s − 24h, e)`.
- **Error:** `409 ALLOWANCE_EXCEEDED`, with `details` = the earliest 24-hour window (minute precision) that has the highest total (`window_starts_at`, `minutes_in_window`, `limit_minutes: 480`).
- **Concurrency:** booking creation for one student is serialised (e.g. a row lock on that student's allowance record in the same transaction as the insert), so simultaneous requests cannot together exceed the two-active or 480-minute limits.
- **Check order** (first failure returned): ban (`BOOKING_BANNED`) → validation (`INVALID_DURATION`, `INVALID_START_TIME`, `OUTSIDE_BOOKING_WINDOW`, `OUTSIDE_OPENING_HOURS`) → eligibility (`DEPARTMENT_NOT_ALLOWED`, `DEPARTMENT_UNKNOWN`) → `BOOKING_OVERLAP` (own bookings) → `ACTIVE_BOOKING_LIMIT` → `ALLOWANCE_EXCEEDED` → seat (`SEAT_RESTRICTED`, `SEAT_UNAVAILABLE`).
- **Retries:** `POST /api/v1/bookings` accepts an `Idempotency-Key` header (frontend and conversational agent). The same key and body return the original `201` result as `200`; the same key with a different body returns `409 IDEMPOTENCY_MISMATCH`.
- **Acceptance:** examples A1–A6 below.

Alternative considered: measure allowance only in the 24 hours before the request time. It is simpler to explain but lets future bookings escape the limit, and the same booking could succeed or fail depending on when it is requested. Not proposed.

### Allowance examples A1–A6

Common assumptions: student S (synthetic); D = Tuesday 3 November 2026; Asia/Shanghai; the room is open 07:00–23:00 every day; seats are free and unrestricted, and S is eligible, not banned and within the three-day window unless stated. "201" means the booking is created; every "409" creates nothing and changes no allowance.

| # | Given | When | Then |
| --- | --- | --- | --- |
| **A1** — future bookings and active slots | Now D 07:00. S holds no bookings | S books D 08:00–12:00, then D 13:00–17:00 | Both `201`; 480 minutes reserved |
| | A1 bookings upcoming | S requests D+1 09:00–10:00 | `409 ACTIVE_BOOKING_LIMIT` |
| **A2** — future windows, boundaries | S completed D 10:00–14:00 and D 15:00–19:00 (480 min). Now D 20:00 | S requests D+1 09:00–10:00 | `409 ALLOWANCE_EXCEEDED`, window D 10:00–D+1 10:00 holds 540 min |
| | Same | S requests D+1 09:45–10:45 | `409 ALLOWANCE_EXCEEDED`, window D 10:00–D+1 10:00 holds 495 min |
| | Same | S requests D+1 10:00–11:00 | `201`; the highest window holds exactly 480 min |
| | D+1 10:00–11:00 booked | S requests D+2 09:00–13:00 | `201`; every window touching it starts after D+1 09:00, so D's hours no longer count (highest 300 min). S now has two active bookings |
| **A3** — early checkout | Now D 07:00. S holds D 08:00–12:00 and D 13:00–17:00 | S requests D 18:00–19:00 | `409 ACTIVE_BOOKING_LIMIT` |
| | S checked in to the first booking | S checks out at D 10:00:00 | `200`; charged 08:00–10:00; 120 min returned; one active slot freed |
| | After that checkout | S requests D 18:00–20:00 | `201`; window D 08:00–D+1 08:00 holds 480 min |
| | After that checkout (instead of the previous row) | S requests D 18:00–21:00 | `409 ALLOWANCE_EXCEEDED`, 540 min |
| | Checkout already done | S repeats the checkout | `200` with the same result; no further time returned; charged time unchanged |
| | Variant: checkout at D 10:07:20 | S requests D 18:00–20:00 | `409 ALLOWANCE_EXCEEDED`, 488 min (charged 08:00–10:08); D 18:00–19:00 → `201` |
| **A4** — completed hours ageing | S completed D 08:00–12:00 and D 12:00–16:00 (back-to-back, P-04) | At D 16:00 S requests D 16:00–17:00 | `409 ALLOWANCE_EXCEEDED`, window D−1 17:00–D 17:00 holds 540 min |
| | Same | S requests D+1 07:45–08:45 | `409 ALLOWANCE_EXCEEDED`, 495 min |
| | Same | S requests D+1 08:00–09:00, or D+1 08:00–12:00 | `201` for either; each 24-hour window holds at most 480 min. D+1 09:00–10:00 (existing M1-R03 example) also `201` |
| **A5** — concurrent requests | S completed D 08:00–12:00. Now D 12:30 | S sends D 13:00–17:00 (seat A) and D 18:00–22:00 (seat B) simultaneously | Exactly one `201`; the other `409 ALLOWANCE_EXCEEDED` (720 min). Either alone would succeed |
| | Students S and T free | Both request seat A, D 14:00–15:00 simultaneously | Exactly one `201`; the other `409 SEAT_UNAVAILABLE` |
| | S's request timed out client-side | Agent retries with the same `Idempotency-Key` | `200` with the original booking; one booking exists |
| **A6** — cancellations and no-shows | S holds D 14:00–16:00 | S cancels at D 12:00 | `200`; 0 min charged; slot freed |
| | Same, not checked in | S cancels at D 14:05 | `200`; charged 14:00–14:05; no violation |
| | Same, not checked in | No check-in by D 14:15 | Booking cancelled at 14:15; charged 14:00–14:15; one violation; notification sent (M1-R07) |
| | Same, upcoming | M3 restriction cancels it at D 13:00 (contract C6) | Cancelled with cause `M3_REPAIR`; 0 min charged; no violation |

## Proposed answers for remaining M1 rules — 29 October 2026, pending review

Proposed by Javid for discussion. A proposal becomes a requirement only after the reviewers named below agree; record outcomes here.

| ID | Question | Proposed answer | Reason | Review |
| --- | --- | --- | --- | --- |
| P-01 | Advance window | Start must be at or after now and no more than 72 hours after the request (rolling), not a calendar-day count | Slots open gradually, avoiding a rush at midnight for popular seats | Javid/Herman |
| P-02 | Time zone and precision | Schedules in `Asia/Shanghai`; store UTC; RFC 3339 with offset in APIs; allowance measured in whole minutes | Matches the D catalogue proposal; one rule for all modules (SH-05) | Herman + consumers |
| P-03 | Cross-midnight | A booking must fit in one opening interval of one day; no booking crosses closing time or midnight | D proposes one interval per weekday, with overnight hours deferred | Javid/Herman |
| P-04 | Back-to-back bookings | Allowed, as separate bookings (each ≤ 4 h) subject to the two-active and 480-minute limits; e.g. 08:00–12:00 then 12:00–16:00 | Already assumed by the M1-R03 example; the 480-minute cap limits continuous use. Fatigue/fairness to be noted in the ethics evidence | Team |
| P-05 | Teacher exemptions | Teachers are exempt from the two-active-booking and 480-minute limits only. They keep the 4-hour per-booking maximum, the 72-hour window, no overlapping bookings, opening hours, restrictions, department rules for department rooms, and bans | Answers "no booking limit" without letting one account hold seats indefinitely | Javid/Natalia/Herman |
| P-06 | Check-in window | Check-in from T−10 minutes until T+15 (exclusive). The check-in endpoint enforces the cutoff itself; the no-show job uses a conditional update (`upcoming` → `no_show`) so check-in and no-show produce exactly one outcome | Avoids depending on job timing; restart-safe | Javid/Herman |
| P-07 | Room code | One code per room per day, rotating at 00:00 Asia/Shanghai; previous day's code rejected. Shown on a room display page with a display-only credential (QR for WeChat). Code format and display owner open | No grace period needed because bookings do not cross midnight (P-03) | Herman/frontend owner |
| P-08 | Reminders after restart or late booking | Jobs work from stored state and are idempotent per booking and reminder type. No T−15 reminder if the booking is created after T−15 (the confirmation replaces it). T+10 reminder only if sent before T+15. A missed no-show is processed late with the original T+15 as its time | Restarts cannot duplicate or lose actions | Javid/Herman |
| P-09 | Voluntary cancellation | Allowed until T+15 if not checked in; charged per M1-R12. After check-in, use checkout | Releasing seats early is the aim; no penalty for informing early | Javid |
| P-10 | Missing department data | Department-owned rooms deny students with no recorded department (`DEPARTMENT_UNKNOWN`); university-wide rooms unaffected | Fail closed; never trust a client-supplied department | Herman |
| P-11 | Configuration changes | Changes to duration limit, opening hours or allowance apply to new bookings only. Existing bookings that no longer fit are listed to the administrator; cancelling them uses the D deactivation flow (no violation) | Students keep what they were granted | Herman |
| P-12 | Ban details (M1-R11) | Ban starts when the threshold mark is recorded. A new ban while banned extends the end to the later of the two ends (no stacking). Existing bookings are kept. Beyond nine marks, every further three marks in the window give 30 days. If marks expire and the count reaches a threshold again, the ban applies again. An operations administrator may void a mark with a reason (audited); a ban is lifted if its triggering threshold is no longer met | Clear, predictable boundaries; a correction route for mistaken no-shows | Javid/Herman |
| P-13 | Visibility and retention | Students see their own history, marks and bans; operations administrators see per-room statistics and individual records only within their scope. Violation marks retained until the end of the semester, then anonymised. Retention to be confirmed in SH-06 | Data minimisation; appeals need records for a period | Herman |
| P-14 | Rebooking when the seat is taken; statistics | Rebooking shows the reason the seat is unavailable and suggests free seats in the same room with the same outlet type. Statistics per room and seat per day: utilisation = checked-in minutes ÷ open minutes, no-show rate, cancellation rate | Covers Appendix 1 items 5 and 6 with observable outputs | Javid; Herman for admin scope |

## Decisions still open

- **Assignment interpretation:** whole-hour units apply to duration; quarter-hour start times are the requested team policy. The assignment does not explicitly restrict start times to :00.
- **Javid/Herman:** agreement on M1-R12 and P-01–P-14; rounding direction for early checkout (proposed: up).
- **Javid/Natalia/Herman:** teacher exemptions (P-05) and seat versus classroom eligibility.
- **Javid/Natalia/Ayman:** contract questions in [§5 of the contract proposal](../decisions/m1-availability-contract-proposal.md), including reject versus cancel for M2 approvals and whether M3 needs `keep`.
- **Javid/Herman:** room-code format and display ownership (P-07); notification recovery and retention (SH-06).
- **All owners:** existing-booking treatment for classroom interventions and notification/recovery details for technician-confirmed repair cancellations; see [M3 requirements](m3-repairs.md).

## Verification and review

- **EIE-66 MVP implementation (9 November 2026, candidate, not reviewed):** [`Project/m1-reservations`](../../Project/m1-reservations/README.md) implements M1-R01 search with outlet filter and department eligibility, M1-R02 validation, the M1-R03 two-active-booking and overlap limits, P-09 cancellation, own history (M1-R08 partial) and M1-R10 restrictions per the contract proposal (C1–C12). Not yet implemented: M1-R12 allowance, M1-R04 exemptions, M1-R05–R07, M1-R09, M1-R11, rebooking. Seats are a temporary M1 table until D publishes a seat API. Test evidence: [EIE-66 evidence](../evidence/eie-66-m1-mvp.md).
- **M1-R08 rebooking API draft:** [M1 API contract](../../Project/contracts/m1-api.md) and [HTTP API tests](../../Project/m1-reservations/tests/test_rebooking.py). The tests cover same-seat booking at new times, replay and changed-request rejection, ownership, and unavailable seats. All three tests failed before the route was added and passed with it against real PostgreSQL. Removing the ownership check let another student rebook and failed the privacy test. The check was restored and all 73 M1 tests passed. The browser action on D's `/bookings` page was verified in Chromium through the real D relay and M1 over HTTP, including an overlapping period denial and successful same-seat booking at a new time. The P-14 alternative-seat behavior remains a proposal.
- **M1-R07 reminder draft.** [Reminder timing and forwarding tests](../../Project/m1-reservations/tests/test_notifications.py) cover T−15 and T+10 boundaries, deduplication, suppression and reply loss. A deliberate T+11 change failed the boundary test and was restored. The [opt-in HTTP test](../../Project/m1-reservations/tests/test_notifications_live.py) confirmed a durable D capture acknowledgement and a replay with the identical receipt on an isolated Compose stack. Real push delivery remains open. T+15 cancellation, the no-show violation and its event are in [PR #19](https://github.com/Hernyg/EIE60029-Project/pull/19), which has merge conflicts in `Project/.env.example` and `Project/d-shared/scripts/init_local.py` at the time of review. The dedicated daily classroom display and display-only identity remain open under P-07.
- **M1-R09 operations draft.** [Authorization and privacy tests](../../Project/m1-reservations/tests/test_operations.py) cover the explicit D permission, date, room, pagination and denial of malformed identity data. Bypassing the permission check let an unauthorized student read the endpoint and failed the test. The check was restored. The [browser test](../../Project/tests/test_operations_ui.py) verified D authentication, the M1 relay and the seeded operations role, with no personal identifiers in the response. The operator reads all seat rooms exposed by D's current catalogue permission. Live permission grants and narrower room assignments require team configuration and agreement. P-14 utilization and rate formulas remain proposals.
- **D seat and room deactivation.** The agreed policy blocks fresh bookings and rebooking for inactive seats and rooms while preserving existing bookings. M1 search uses D's current seat status, label and outlet data for existing seat IDs, and M1 checks the seat reference again under its booking locks before writing. An idempotent replay still returns the original booking. A seat or room deactivation does not change history or cancel an existing reservation. [M1 API cases](../../Project/m1-reservations/tests/test_catalogue_policy.py) and the [D–M1 Compose check](../../Project/tests/test_catalogue_deactivation.py) cover the policy. New D-created seat IDs still need a coordinated M1 migration before they can be booked, because M1's booking foreign key retains the current local seat ID set.
- Planned: additional real D/M2/M3 network tests and interface checks.
- Planned for M1-R12: each A1–A6 row becomes an automated test with a controllable clock and real PostgreSQL; A5 runs truly concurrent requests. Deliberate-defect checks to record: closed instead of half-open windows (A4 08:00 row must fail), checking only the window before the request time (A2 rows must fail), removing the per-student lock (A5 must fail).
- **EIE-75 implementation (16 December 2026, candidate, not reviewed):** M1-R12 as proposed, with A1–A6 as automated tests and the three deliberate-defect checks above recorded in [EIE-75 evidence](../evidence/eie-75-m1-allowance.md).
- Review fair access, unlimited teacher usage, attendance privacy and mistaken no-show records with Javid/Herman and affected owners; responses pending.
- Cross-module/shared changes require at least two approvals and consumer review. Human acceptance is required before committing.

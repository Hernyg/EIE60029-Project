# M2 classroom approval write-back

Assignment §§2 and 7, EIE-71, M2-R02, M2-R04 and M2-R05.

On baseline `8836620`, the [live acceptance test](../../Project/tests/test_m2_m1.py)
passed against real D, M1 and M2 HTTP services and newly migrated PostgreSQL
databases. The setup and invocation are in the
[integration runbook](../../Project/tests/README.md#m2-classroom-approval-write-back).

The test rejects one application without occupying any seat, advances a second
application through two D-scoped approval stages, and shows that only final
approval makes M1 reject an individual booking. Every seat reports the same
`M2_APPROVAL` source and approval-attempt ID. Withdrawal releases exactly that
source. An independent M3-owned restriction keeps the room unavailable until it
is separately released.

Temporarily bypassing M2's M1 restriction write while still reporting successful
approval made the test fail at the M1 seat-state assertion. The application
code was restored and the test rerun.

The overlap fixture uses M1's authenticated restriction API. Full M2–M3 repair
coordination and production working-day approval expiry require separate
acceptance evidence.

## Repair cancellation producer and approval expiry

With the M2 repair capability explicitly enabled in the disposable stack, both
live HTTP tests passed. A D technician session and the dedicated service token
could preview conflicts. A missing session, absent M1 repair protection and a
stale confirmation were each refused. Once the protected, confirmed command
completed, M2 released its approval source with `M2_REPAIR_CANCELLED`, M1
retained the repair source, and repeat POST and service-only GET returned the
same confirmed result.

Twelve focused M2 calendar, deadline and expiry tests passed with PostgreSQL
and controlled clocks. These exercise the configurable calculator, expiry
workflow and missing-calendar refusal. The authoritative calendar endpoint and
its coverage and correction policy are pending. The M3 runtime still uses its
existing protective guard while the owners settle the final M2 response
contract and what to do on abort after an ambiguous cancellation request.

## Applicant edit and withdrawal controls

The M2 teacher interface uses the existing versioned edit and withdrawal routes.
A classroom or time change restarts approval. A purpose-only edit preserves the
current stage. An applicant can withdraw a pending request or a future approved
booking and refresh a stale or pending result. The M2 backend still enforces
eligibility and version checks.

All 19 M2 JavaScript tests passed. A Chromium smoke test on the synthetic teacher
page, with New York as the browser time zone, verified prefilled edit fields,
purpose-only save, a room change restarting approval, cancelling a withdrawal
prompt, confirming a withdrawal, and the actions shown for approved applications.
The preview smoke test used the synthetic adapter. Two [live Chromium
tests](../../Project/tests/test_classroom_applicant_ui.py) passed with D, M1 and
M2 containers and newly migrated PostgreSQL databases. They verified the
authenticated `/classrooms` and `/classrooms/approvals` routes, packaged M2
assets, same-origin applicant and approver actions, logout, both approval and
rejection, and denial for a generic administrator outside the room-approval
scope. The two D route tests failed with 404s before implementation. Twenty D
classroom relay and browser tests passed after the pages were added, and D's
generated public OpenAPI matched.

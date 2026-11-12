# EIE-48 / EIE-53 — D and M3 local integration

- The new D identity tests returned 401 with the previous seed implementation and passed with the new synthetic accounts. Temporarily granting the technician catalogue access caused the technician test to fail. The final D suite passed 42 tests, including the browser checks.
- The M3 suite passed 35 tests against PostgreSQL. Its D and M1 interactions use test doubles. The separate live suite passed all three checks against Compose, including D login, dispatcher ticket creation and assignment, student dispatch denial, assigned technician visibility, and database isolation in both directions.
- On an isolated PostgreSQL volume, D and M3 reached readiness after provisioning, migration and seeding. A temporary `CONNECT` grant let `d_app` connect to `campus_m3`. Revoking it restored the expected denial.
- The existing local PostgreSQL volume also reached readiness. Rerunning provisioning and both migration/seed jobs preserved the observed D user IDs and active flags and M3 ticket IDs, statuses and assignees.
- Repair start and room release require the M1 availability service. The live checks stop at assignment.

The browser bridge check initially received 404 for the missing route. It now covers the blank authenticated page, cookie-only login, ticket reads and writes through D, and denial after logout. A separate D process with the repair CSRF check removed returned 201 for an unprotected ticket submission, which failed the test as intended. With the guard enabled, all four live checks passed against Compose.

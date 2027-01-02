# January 2 demo rehearsal · EIE-71 / assignment §§2, 5, 7

**Hold recording.** Base 378b151 plus this branch. All new writes were synthetic and local. The public test site still needs deployment and signed-in acceptance. No production release, email delivery or video was attempted.

## Acceptance matrix

| Area | Public test site | Disposable Windows / Docker Desktop run |
|---|---|---|
| D and SH-04/06 | Earlier student, teacher, dispatcher and technician logins only | 11 enabled logins succeeded, disabled returned 401. Technician and denied identity got rooms 403. Only system-admin got roles and audit 200, the other ten got 403. D suite covers expiry, login limits, CSRF, password change, administration, audit and notification replay. |
| M2-R01–05 | Earlier signed-in list and Retry failed. Fresh public asset inspection and anonymous GETs confirmed the path error. | Original Chromium regression returned 404. Fixed browser flow covers list, transient failure and Retry, create, edit, withdraw and logout. Room approver decisions and generic admin denial exercised at root. M2 tests cover validation, stale versions, applicant-only old values, expiry and rollback of failed edits. |
| M1 and M2 | Earlier narrow booking, conflict, cancellation and rebooking only | Real network checks in Project/tests/test_m2_m1.py. Room 101 starts 3/4 with 04 inactive, room 201 starts 4/4. Rejection and 201 stage one preserve the baseline. Final approval blocks every seat with the matching M2_APPROVAL attempt ID. Booking returns 409. Withdrawal removes that source while an independent M3_REPAIR still blocks. Removing the repair restores the exact baseline. M1 tests cover the 72-hour window, two-active limit, rolling allowance, attendance, no-shows, ban and operations. |
| M3-R01–08 | Earlier assignment, location and cancellation only. Technician landed on denied catalogue. | Login now lands on assigned repairs, without a rooms request. Direct rooms GET remains 403. Browser report, dispatch, start, completion rejection, recompletion, acceptance, rating and follow-up cancellation passed. Real overlapping repairs displaced a booking, remained blocked on completion and first acceptance, reopened on last acceptance. Separate coordinated start required explicit confirmation before cancelling an approved classroom. |
| Agent | Unverified | 12 tests, stdio discovery and synthetic host against local D/M2. Missing fields requested, decline and replay refused, approved 101 application for Jan 4 08–09 Shanghai read back then withdrawn. A conversational host still needs per-user session injection, reachable module origins and mandatory confirmation. No end-user natural-language session verified. |

### Cause and coverage

Public classroom-applications.js emitted /campus/api/v1/applications while static/classrooms.js matched only a leading /api/v1/applications. Its replacement string had itself acquired /campus. On the same host GET /campus/api/v1/applications?limit=20&offset=0 gave 404 and the corresponding classrooms/applications path gave 401 without a session. The fix retains the existing prefix and inserts classrooms once. D still has only its explicit relay routes. The Chromium fixture emulates the observed API literal rewriting and prefix stripping, not the full public proxy. No server log access was required to reproduce it.

Run the verify steps of .github/workflows/campus-delivery.yml on a fresh disposable volume. Use identical port overrides in Compose and tests. Keep high login limits and notification capture on the services only. Run destructive owner fixtures separately from browser checks. Red runs exposed the original 404, technician landing, obsolete catalogue navigation in tests and an incorrect four-free-seat assumption. Running checks during a D restart or another test's active repair also invalidated results. Rerun in sequence.

## Section 7 rehearsal

Local bare Git post-receive hook, isolated Compose project local71gate, loopback 18080, production Compose overlay with local calendar, no public ingress. The hook archived the received commit, built all four images, ran 32 JS tests, gated Compose startup, then checked each running image, health and exact served bookings.js bytes. A negative push required the newer confirm-dialog on acab2e2 and failed before deployment. This exercised a local pipeline. The hosted approval gate, Linux release script and production remain separate.

| UTC on 2027-01-02 | Action in user-approved rehearsal | Healthy D/M1/M2/M3 | bookings.js SHA-256 prefix |
|---|---|---|---|
| 07:51:40 | Fresh volume, local tag v0.1.0-local71a-deploy, acab2e2 | 4/4 | b2bb240ef81b738b |
| 07:52:19 | Local tag v0.1.0-local71b-deploy, 378b151 | 4/4 | 1c0faa38921ddcc7 |
| 07:52:50 | Restore retained acab2e2 images with no dependencies or migrations | 4/4 | b2bb240ef81b738b |

No migration files differ between these two reviewed main snapshots. Separately, Alembic upgraded a disposable M2 database from 0001_classroom_applications with a withdrawn synthetic row demo7102 to 0002_application_versions. The database default populated version 1, preserving ID and state. At 0006_edit_field_changes the same row still read withdrawn, version 1. Do not reverse schemas to roll back applications.

## After independent approval and merge

1. Record the merge SHA. Watch Campus delivery on the main push. Confirm verify passes, CAMPUS_TEST_ENABLED is true, and deploy-test finishes on the test runner. If skipped, resolve runner/configuration with the owner. If a rerun is needed, first check that this is still main HEAD. The job runs bash Project/deploy/campus-release.sh test deploy "$GITHUB_SHA" from the verified checkout. Never dispatch production for this check.
2. Check the test deployment root's test/current SHA against main again after other deployments finish. Verify all four Compose health checks and compare served scripts after cache bypass. Confirm the calendar mode and snapshot with the operator, plus M2 repair cancellation support and M3's M2 address. Never print the environment. Test defaults alone do not establish deployed configuration.
3. Use separate synthetic sessions on https://hnysted.com/campus/. Teacher list and Retry must issue GET /campus/api/v1/classrooms/applications?limit=20&offset=0 and return 200. Simulate a client-only interruption for Retry. Confirm no duplicated prefix, no failed assets, keyboard focus and dialogs at 1920×1080. Technician should land at /campus/repairs, see assigned location and retain rooms API 403. Check logout and role switching.
4. Reserve exclusive synthetic rooms and future open intervals within 72 hours. Record seat IDs and restrictions first. Abort if unrelated users or bookings could be affected. Recheck submit, edit, previous-value privacy, rejection, both approval paths, M1 source IDs and withdrawal. Keep 101 Seat 04 untouched. Cancel only the rehearsal's own records and verify baseline. Use a disposable stack for repair displacement, overlapping restrictions, bans, time changes and rollback.
5. Record in order after sign-off: role login and catalogue, M1 booking and cancellation, M2 rejection then 101 and 201 approvals and release, M3 repair and independent blocks, audit and queue status, then fresh pipeline, push and gate, schema data comparison, approved rehearsal release and rollback. Show conversation only after testing clarification, refusal and explicit consent in the actual host. Assign operators and capture actual run links and timestamps.

## Verification totals and boundaries

- D 135, M1 144 and M3 57 passed. D and M3 contract checks matched. D and integration Ruff lint and formatting passed.
- M2 114 passed including runtime grants on the deployed local database. The owner suite used a separate migrated database. The HTTP owner-fixture case passed separately against local D/M1. Four preview cases skipped at collection without Playwright were run via D's browser environment and passed. All 32 JS tests passed.
- Coordinated integration 26 passed, one mode-specific skip. With M3 coordination disabled the skipped classroom conflict case passed separately. Chromium exercised the technician landing at 1920×1080. Other pages still need a presentation and accessibility pass.
- With the Fudan snapshot mounted in D and M2 working_hours enabled, a Jan 2 submission for Jan 6 returned stage deadline Jan 5 at 00:00 Shanghai after the weekend. Withdrawal succeeded. Public mode unknown.
- D capture and normal intake were tested separately. Normal intake returned 201 queued then 200 queued on retry. Database totals were one queued, six captured and zero delivered. External SMTP receipt remains unverified.

# M3 core completion — 17 November 2026

Owner: Ayman. Issues: EIE-19, EIE-30, EIE-31, EIE-32, EIE-33, EIE-67.

## Scope and plan

Continue `feature/m3-repair-screens`, whose existing UI commit is not yet on upstream main.
Complete browser actions for repair start and refreshed conflict confirmation, completion,
requester acceptance/rejection, cancellation, rating and follow-up; show repair timing,
escalation and history. Extend D's existing authenticated, CSRF-protected M3 bridge with an
explicit route allowlist. Enable M3's existing periodic sweep in Compose, with observable
worker failures and clean shutdown. Publish the M3 API contract and run M3 checks in CI.

Areas: `Project/d-shared/app/{main.py,repairs.html,static/repairs.js,static/style.css}` (Herman review),
`Project/m3-repairs`, `Project/compose.yaml` (Herman review), `Project/contracts`,
`Project/tests`, `.github/workflows`, and relevant Notes.

Verification: first observe failing API/browser checks; run real PostgreSQL business-rule
and migration tests; run D regression checks and real D→M3→M1 network/browser workflows;
deliberately break a critical guard and confirm the relevant test detects it; restore and
rerun. No direct database access across modules. Human acceptance precedes commit/push;
an affected teammate reviews the PR before merge.

## Owner policy decision

Ayman selected the existing draft defaults in this chat on 17 November 2026:
48 elapsed hours from completion to automatic acceptance, dispatch escalation after
4 calendar hours, start escalation after 24 calendar hours, requester rejection returning
to `in_repair`, and requester-only ratings within seven days. This records Ayman's decision,
not all-team or affected-owner approval. Preserve configurable values and record the
exact boundary behavior in the contract.

## Dependencies and limits

- D has no technician lookup, notification delivery or shared audit ingestion API yet.
  Local M3 events and the durable notification outbox do not establish D delivery.
- M2 has no classroom booking query/cancellation interface yet. M2 coordination cannot
  be called complete using mocks or by editing another owner's module.
- Optional EIE-43 agent integration remains gated by team core integration readiness.
- Deployment and independent review remain separate team responsibilities.

## Verification results

Baseline M3 suite: 35 tests passed on real PostgreSQL before changes.
M3 backend after changes: **39 passed** against PostgreSQL. Includes migration replay,
runtime role restrictions, allowed/denied transitions, clock boundaries, concurrent sweep
acceptance, recovery after a worker exception, and worker shutdown.

D regression suite: **42 passed**, including real PostgreSQL and browser checks.
Live D/M3/M1 and browser suite: **8 passed**, including the complete repair lifecycle,
fresh confirmation after a second booking changes the conflict list, cookie/CSRF bridge,
database isolation, and preservation of a second active repair when accepting the first.

New tests first failed on missing routes/controls, silently swallowed worker errors,
second-stage escalation suppression, and blank-input 503. Those behaviors were corrected.
The first conflict test attempted overlapping bookings by the same student, which M1
correctly refused; it was corrected to use adjacent slots. Extra login calls hit D's real
rate limit; the browser test now reuses its authenticated requester session. No throttle
or booking rule was weakened. Synthetic failed-test booking `bk-0002` was cancelled through
M1's public API. Future conflict tests register booking cleanup through the public API.

Deliberate-defect check: temporarily replaced the conflict-confirmation predicate with
`True`. The stale-token denial test failed with **200 instead of 409**. Restored the exact
original file in a `finally` block, then reran the full M3 suite: **39 passed**.

Code style, format, JavaScript syntax and D/M3 contract checks pass. All configured local
services were rebuilt and reached readiness; M3 Compose sweep is enabled at 60 seconds.
Host tests use Python 3.13.9; the applications run in the repository's pinned Python
3.13.18 containers. The old local uv cannot install 3.13.18 for Windows; no global Python,
lockfile or pinned image was changed. Remote CI has not run on these uncommitted changes.

After the mobile layout correction, the eight live checks passed again. Inspected actual
browser renders at 1280px and 390px; no page-level horizontal overflow remains. The ticket
table scrolls within its own container. Desktop/mobile review captures are saved outside
the repository in this chat's visualization folder.

## Requirement traceability and remaining scope

| Requirement | Implementation / verification | Remaining |
| --- | --- | --- |
| M3-R01 technician boundaries | Workflow guards; rejected API scenarios; technician-only browser actions | D technician lookup and team permission review |
| M3-R02 requester acceptance/rejection | Requester guards; rejection/rework browser flow; competing-decision tests | Affected-owner review |
| M3-R03 automatic acceptance | Sweep, 60-second Compose worker; cutoff, retries and concurrent-sweep tests | Team review of owner-selected values |
| M3-R04 overrides/occupants | Confirmed M1 cancellations; recorded occupant choice; safety-hazard guard | M2 classroom overrides and D notification delivery |
| M3-R05 whole-room restriction | Real M3→M1 booking denial; completion remains blocked; acceptance preserves overlapping repair | Team integration review |
| M3-R06 refreshed conflict warning | Browser/API stale-token and confirmation tests; deliberate-defect check | M2 booking visibility |
| M3-R07 complete workflow | Full browser lifecycle/rating; clock-driven escalation; UI history | External escalation delivery through D |
| M3-R08 integration/audit | M1 HTTP calls; database isolation; local events/outbox; failure recovery | D shared audit ingestion, notifications and M2 coordination |

EIE-19/30/31/32/33 have core implementation/evidence but should not be blindly marked Done
while their full acceptance criteria have dependencies above. Optional seat references cannot
be verified against D yet; room-level reporting is verified. EIE-58/59 contribution notes
are prepared in `Notes/decisions/m3-owner-contributions-2026-11-17.md`; personal experience
and whole-team review are not fabricated. EIE-43 remains gated and unimplemented.

## Human handoff

## Follow-up: technician login-number assignment bug

Ayman reported tickets missing after entering `DEMO-TECHNICIAN-001` in the assignment
field. Public API inspection confirmed rp-0028 and rp-0029 contained that login number
instead of D's canonical `user-technician`. Corrected both through the existing dispatcher
API (normal reassignment, with its audit event); no database edits or ticket deletions.

Plan: add a narrowly scoped dispatcher/admin-only D technician directory, use it to select
active technicians by login number in the browser, and make M3 resolve/validate both login
numbers and internal IDs over D's public API. This includes shared D code/contracts and
therefore requires Herman's PR review. No cross-module database access or seed-ID mapping.

New tests first failed because the directory route was missing (404) and nonexistent
technicians were silently accepted (200 instead of 422). After implementation, M3 has
40 passing tests and D has 43. The directory excludes inactive/non-technician accounts,
denies ordinary students/technicians and exposes only ID/login number to dispatchers/admins.
The browser test selects the displayed login number; live API regression assigns by login
number and verifies the canonical ID and technician visibility.

The earlier D technician-lookup dependency is addressed by this change, pending owner review.
Other D notification/audit, M2, and optional-agent dependencies remain unchanged.

Changes remain uncommitted for Ayman's acceptance. After acceptance, commit and push the
existing task branch; open/update its PR and request an affected teammate's review. No
direct push to main, merge, deployment or Linear completion update has been performed.

Follow-up verification: **40 M3 + 43 D + 8 live/browser tests passed (91 total)**.
Verified both rp-0028 and rp-0029 return 200 with the technician's actual session.
An initial live rerun encountered the user's active repair on the shared demo room;
that repair was left untouched. Final live verification used a separate Compose project
`campus-verification`, independent PostgreSQL volume, and ports 18000/18001/18002/15432.
Tests now accept port overrides so verification does not need the user's active demo data.
The separate verification stack was stopped afterwards; the user's local app stays running.

## Acceptance and delivery — 17 November 2026

After reviewing the completed work and the technician-assignment fix, Ayman explicitly
requested pushing the changes and submitting a pull request. This is human acceptance
for committing this reviewed increment. Continue the existing task branch and update
upstream PR #11, targeting main per the current project policy. Teammate review and
remote checks remain required before any merge; no merge is authorized by this delivery.

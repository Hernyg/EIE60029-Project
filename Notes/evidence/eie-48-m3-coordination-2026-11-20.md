# EIE-48 / EIE-31: M3 response to the 20 November integration review

**Evidence timing:** the test/implementation sections below record the local, pre-PR
verification snapshot. Subsequent delivery is recorded separately at the end. Statements
about uncommitted changes or unrun remote CI describe that snapshot, not today's PR state.
Current PR/check results must be read from [PR #16](https://github.com/Hernyg/EIE60029-Project/pull/16).

Owner: Ayman. Baseline: upstream/main `8cfb77c`, including merged repair PR #11 and
temporary-password PR #12. Branch: `feature/EIE-48-m3-classroom-coordination`.

## Scope and acceptance plan

Natalia asks M3 to identify approved classroom conflicts, require confirmed cancellation,
preserve independent restrictions, and agree ownership, concurrency, retries and notifications.
Her M2 workflow is still a draft and there is no running M2 query/cancellation API.

Implement M3 safety against the existing M1 API: retain classroom restrictions from preview
and refuse to claim repair start while classroom coordination is unresolved. Recheck after
M1 applies the repair restriction to catch concurrent approval. Keep M3 protection if that
race occurs; record pending coordination and require retry after M2 resolves its reservation.
Never release or modify an M2-owned restriction. Recover original M1 start/occupant data
after lost responses. Cancellation must release protection left by an uncertain start or
fail visibly. Enforce D's password-change-required gate following PR #12.

Prepare a concrete proposed M2↔M3 contract for consumer review. Do not call invented
endpoints or treat whole-team approval as already given. Full cross-service cancellation,
D notification/audit delivery, seat catalogue and the gated agent remain dependencies.
Changes touch M3, its contracts/tests, and the D-served repair UI (Herman review required).

Verification: failing real-PostgreSQL/API tests first, then pre-existing/raced classroom
blocks, retries, release failure and password gates. Verify real M1 source preservation
and browser regression in a separate Compose project/database/ports. Deliberately remove
a critical guard, confirm test failure and restore it. Preserve the user's demo data.
New changes remain uncommitted until human acceptance.

(At the original pre-PR verification snapshot; see the later delivery record.)

## Verification results

- New PostgreSQL/API tests first failed on the missing classroom guard, premature start
  during an approval race, leaked restriction after uncertain-start cancellation, overwritten
  occupant instruction during recovery, and temporary-password sessions being accepted.
- An incomplete M1 preview was incorrectly processed as a normal booking-conflict response;
  it now fails unavailable without writing protection or claiming empty classroom conflicts.
- **47 M3 tests passed** after changes and after restoring the deliberate defect.
- **46 D tests passed**. One existing unauthenticated-read test depended on the default
  demo database/port and returned 503 when that demo was stopped. It now uses the existing
  isolated PostgreSQL client fixture; the business expectation remains 401.
- **9 live integration/browser tests passed** on separately rebuilt D/M1/M3 services,
  independent database volume and ports 18000/18001/18002/15432. No user demo data changed.
  New real-M1 test covers the visible classroom warning, no start/cancellation before owner
  resolution, denied foreign-source release, safe retry and refusal of a new approval after
  repair protection. This creates an M2 source through M1's API, not a fake M2 implementation.
- Ruff/style, JavaScript syntax, D/M3 OpenAPI checks and Compose readiness pass. No migration
  is needed for this increment: coordination events use the existing local event schema.
- Deliberately bypassed the classroom guard; the pre-existing classroom test failed with
  `CONFLICTS_REQUIRE_CONFIRMATION` instead of `CLASSROOM_COORDINATION_REQUIRED`. The guard
  was restored in a `finally` block and the full 47-test M3 suite passed again.

**102 tests total** (47 M3 + 46 D + 9 live). Remote CI has not run for these uncommitted changes.
Tests use Python 3.13.9 locally; application containers retain the pinned Python 3.13.18.

## Ayman issue-by-issue review

| Issue | Available implementation/evidence | Remaining acceptance work |
| --- | --- | --- |
| EIE-9 M3 baseline | Existing state diagram, M3-R01–R08, owner-selected timing and acceptance examples | Consumer/team policy review |
| EIE-19 reporting/query | Real shared-login browser/API reporting, permitted visibility and validation | D seat-reference validation; external notification/audit hooks |
| EIE-30 dispatch/transitions | Active technician lookup, canonical assignment, protected transitions and permission tests | Review of new follow-up behavior and shared delivery dependencies |
| EIE-31 M1 outages/restoration | Real room blocking, acceptance release, overlapping-source preservation and classroom guards | Approved M2 query/cancellation interfaces and real full M2 integration |
| EIE-32 acceptance/reopening/rating | Owner/default policy, clock boundaries, actor denial, concurrent decisions and complete browser lifecycle | External delivery/audit; team policy sign-off |
| EIE-33 escalation | Four/24-hour stages, repair overrun, repeated-rejection escalation and durable outbox tests | D's actual recipient delivery/retry contract |
| EIE-58 stack contribution | Existing owner contribution document explains the actual stack, environment and tradeoffs | Ayman's personal experience/constraints and recorded team review |
| EIE-59 TDD contribution | Behavior-first failures, real DB/network checks and deliberate defects recorded | Team review/agreement; do not fabricate sign-off |
| EIE-43 optional agent | Public repair API exists | Still gated by team core integration; agent/plugin contract and implementation absent |
| EIE-53/63/67 | Already marked Done in Linear; earlier repair increment merged in PR #11 | This EIE-48 follow-up needs new human/consumer review |

## Proposed response prepared for Natalia

M3 can initiate an explicitly confirmed cancellation request; M2 must own application
cancellation and release only its own approval attempt. M3 should establish protection
first and wait for M2's durable confirmation before reporting repair start. Proposed query,
operation/status, versioning, recovery, authorization and notification rules are in
`Project/contracts/m2-m3-repair-coordination-proposal.md`. Current M3 protects the boundary
without calling unagreed endpoints. Natalia/Javid/Herman's confirmation remains required.

At the pre-PR verification snapshot, no issue had been marked complete and no team message,
commit, push, PR or merge had been performed for this increment. See subsequent delivery below.

## Human acceptance — 20 November 2026

After reviewing the scope, test results and outstanding dependencies, Ayman explicitly
accepted this increment and requested pushing it and updating teammates in Linear.
Commit/push and PR creation are authorized; merge remains subject to affected-owner review
and passing remote checks. The integration proposal does not record team agreement.

## Subsequent delivery and review

On 20 November, accepted changes were pushed as `a122e6a` and submitted in PR #16 against
main. A project update and EIE-48 reply were posted in Linear. The 102-test result above
is local evidence; it is not a claim that remote CI passed. Natalia reviewed all 18 files
and left 11 comments, including the three non-blocking documentation/UI improvements
addressed in this follow-up. Her review state was Comment, not formal approval.

## 24 November follow-up scope

Reuse the existing PR #16 branch. Clarify historical evidence wording, add bash/zsh
verification instructions, and make the interim classroom warning accurately describe
administrator coordination without implying an automated M2 cancellation UI exists.
Review Javid's isolated commit `8211747` with its real PostgreSQL suite before recording
consumer feedback. Update the proposal with his confirmed M1 rules, keeping unmerged
branch behavior distinct from main and final M2/D agreement distinct from a proposal.
No new runtime business policy or endpoint is introduced by this follow-up.

Review verification: checked out Javid's exact `8211747` in a separate detached worktree
and ran its complete M1 suite against disposable PostgreSQL databases on the isolated
verification server: **70 passed**. Ruff and format checks also passed. The test verifies
M2 repair cancellation while M3 protection remains active, permanent release of the old
attempt ID, and successful approval under a new attempt ID. No blocking consumer concern
was identified in this scoped change. No branch was merged and no foreign module was edited.

Both new bash/zsh example blocks passed Git Bash `bash -n`; native macOS/Linux execution
was not performed. Relative document links resolve and the diff whitespace check passes.
The UI change alters explanatory text only; no meaningless implementation-mirroring test
was added and no new 102-test execution is claimed for these documentation/copy changes.

On 24 November the GitHub API reported PR #16 open/unmerged, no check runs, and an aggregate
pending status with no individual statuses. This is not a remote CI success. No PR was yet
listed for Javid's release-reason branch. The new follow-up edits remain uncommitted for
Ayman's acceptance; the already-pushed 20 November increment is separate.

## Follow-up acceptance — 24 November 2026

Ayman accepted the prepared review follow-up and explicitly requested committing/pushing
it and posting a Linear update. The preceding uncommitted wording describes the state
before that acceptance. This delivery updates the existing PR #16; it does not merge it
or imply that the remaining M2/D contracts have been agreed.

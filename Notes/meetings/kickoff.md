# PJ Kickoff Plan

Oct 22, 2026 · Team: Javid, Natalia, Ayman, Herman. Updated 25 October 2026 from current user decisions; owner/team sign-off remains pending. Current policies: [M1](../requirements/m1-seat-booking.md), [M2](../requirements/m2-room-booking.md), [M3](../requirements/m3-repairs.md), [shared decisions](../decisions/shared-decisions.md).

## Team and module ownership

Each of the four members owns one module; together they cover all four modules in section 2 of the brief. This is the final delegation agreed by the team.

| Member  | Module                                                                       | Also owns                                                | Required agent part                               |
| ------- | ---------------------------------------------------------------------------- | -------------------------------------------------------- | ---------------------------------------------- |
| Javid   | M1 Study seat reservation                                                    | Reminder and no-show rules; the seat-status source field | M1 agent tools (find seats, book, history)     |
| Natalia | M2 Whole-classroom booking & approval                                        | M2 → M1 seat-blocking integration                        | M2 agent tools (apply, check status, withdraw) |
| Ayman   | M3 Facilities repair tickets + Miniprogram frontend, check language.         | M3 → M1 seat take-down integration                       | M3 agent tools (report, check status, cancel)  |
| Herman  | D Shared layer (RBAC, rooms and seats master data, notifications, audit log) | CI/CD pipeline, Docker, migration tooling                | DSH plugin shell and its pipeline step         |

Everyone reviews merge requests outside their own module. All changes to main require approval from at least one other team member.

## Shared-layer decision record (draft)

Selected: Herman primarily owns D and coordinates infrastructure. Supporting owners/fallback and the rationale/team sign-off remain pending in [shared decisions, SH-01](../decisions/shared-decisions.md). Keep the final decision record under `Notes/`.

**Options considered**

1. Herman primarily owns D (selected; supporting ownership pending).
2. D split by subdomain: Javid takes notifications (M1 uses them most), Herman takes RBAC, master data and audit.
3. D folded into M1, since M1 is the hub every integration writes into.

**Factors weighed**

- **Workload balance:** with 4 people and 4 modules, a dedicated D owner keeps loads even. Option 3 would overload M1, already the largest module.
- **Contract governance:** one owner for login, roles and room/seat data means one person approves changes to the contracts all modules depend on.
- **Fault ownership:** when login or master data breaks, it is clear whose module it is.
- **Schedule risk:** everyone needs D in week 1, so its owner must deliver login and seat data first. Option 2 is a possible fallback, not yet selected.

**How we agreed:** discussion on Oct 23, 2026; record the vote or consensus and any objections here.

- [ ] Record rationale and supporting/fallback ownership for the selected primary D owner
- [ ] All four members sign off

## Kickoff agenda for tomorrow

Goal for the session: leave with confirmed owners, a signed-off decision record, and a todo list per module.

1. Confirm module owners (5 min)
2. Agree the shared-layer decision and sign off (10 min)
3. Each owner walks through their module's open questions; team decides answers (40 min, about 10 each)
4. Decide the cross-module integration rules (15 min)
5. Pick tech stack and repo host; agree branch and review rules (10 min)
6. Schedule the required conversational agent after core integrations (5 min)
7. Assign first-week tasks with owners and dates (5 min)

Whoever takes notes updates this doc live; decisions get written next to each question in the module todo lists.

## Module todo lists

Each list is the decisions to make tomorrow, then the build work. Write the agreed answer beside each question; every requirement needs an ID (e.g., M1-R03) and an acceptance criterion before it counts.

### M1 Study seat reservation — Javid

**Decide**

- Student access follows permissions and opening hours; department-owned rooms admit only their department's students.
- Rolling 30-day violation marks: 3 → 7-day new-booking ban; 6 → 14 days; 9 → 30 days. Detailed ban boundaries/appeals remain open.
- Students book up to three days ahead; exact advance-window boundary remains open.
- Students: 1–4 whole-hour durations, starts at :00/:15/:30/:45; two active bookings, eight hours per rolling 24 hours, no overlap. Used time stays charged after completion until it ages out; teacher seat exemptions remain open.
- [ ] Can a student book back-to-back slots to exceed 4 hours?
- [ ] Check-in: when does the room code refresh; can students check in early (e.g., from 10 min before)?
- Early checkout releases remaining seat time, frees a slot and refunds unused time only. Checked-in bookings automatically end at expiry and charge full duration; no-shows follow T+15 cancellation.
- [ ] Reminder channel: email first, WeChat later?
- [ ] Rebook from history when the seat is taken: suggest a nearby seat?

**Build**

- [ ] Seat search: building, room, time slot, near power outlet
- [ ] Booking create / cancel with conflict checks
- [ ] Check-in by dynamic room code
- [ ] Scheduled jobs: T−15 reminder, T+10 reminder, T+15 auto-cancel + no-show record
- [ ] Booking history and rebook
- [ ] Seat status with source field (M1 booking / M2 approval / M3 repair)
- [ ] Operations stats for admins (utilization per room and seat)

### M2 Whole-classroom booking & approval — Natalia

**Decide**

- Only teachers may apply for whole rooms; no added advance-window, minimum-notice, duration or application-count limits. Availability, hours, permissions, multilevel approval and timeout cancellation still apply.
- [ ] Approval chain: how many levels, which roles (e.g., department admin → building admin)?
- [ ] Timeout: how long each level has before auto-cancel (e.g., 48 hours)?
- No added minimum lead time for teachers.
- [ ] Conflict with existing seat bookings: cancel students with notice, or block approval?
- [ ] Can applicants edit or withdraw after submitting? After approval?

**Build**

- [ ] Application form and submission
- [ ] Multi-level approval: approve / reject with reason
- [ ] Timeout auto-cancel job
- [ ] Call M1 to block seats on approval; release on reject, timeout or withdrawal
- [ ] Status queries and notifications to applicant and approvers

### M3 Facilities repair tickets — Ayman

**Decide**

- One generic repair technician role; reporting/dispatch actors and technician scope remain open.
- [ ] Ticket states: reported → dispatched → under repair → completed → accepted / reopened?
- Starting repair always makes the room and all seats unbookable until requester or automatic acceptance. Technicians may cancel affected room/seat bookings after a conflict warning and explicit confirmation; occupants may be told to leave or remain.
- [ ] Escalation: after how long, and to whom?
- Original requester accepts/rejects completion; nonresponse triggers automatic acceptance after a deadline whose duration remains open.
- [ ] Rating: stars plus comment? Visible to whom?

**Build**

- [ ] Fault report with room and optional seat
- [ ] Dispatch to repair staff
- [ ] State machine with timeout escalation job
- [ ] Call M1 to take seats offline on "under repair"; restore on acceptance
- [ ] Completion acceptance and rating

### D Shared layer — Herman

**Decide**

- [ ] Role list: student, teacher, room admin, operations admin, repair staff, system admin — anything else?
- [ ] Admin-defined custom roles (Appendix 1 asks for this): permission-level granularity?
- Login with student number/password; future verified WeChat linking for quick login. Teacher/staff identifiers and account/session details remain open.
- [ ] Room/seat data model: department ownership, opening hours, power-outlet flag
- [ ] Notification channels and message templates
- [ ] What every module must write to the audit log

**Build**

- [ ] Auth service and RBAC checks usable by all modules (week 1)
- [ ] Room and seat master data API + seed data (week 1)
- [ ] Notification service (channel remains open)
- [ ] Audit log API
- [ ] Pipeline: build → test → deploy to test env; manual-approval production deploy with rollback

## Cross-module integration decisions

M1 is the hub: M2 and M3 change seat status only by calling M1's public API, and every module calls D for login, roles, room data, notifications and audit. No module reads another module's database.

**Decide together**

- [ ] API contracts: one OpenAPI file per module in the repo; changes need the consuming owner's approval
- [ ] Seat status source field: values `M1_BOOKING`, `M2_APPROVAL`, `M3_REPAIR`, with the ID of the booking, application or ticket that caused it
- [ ] Overlap rule: if a seat is both blocked by M2 and taken down by M3, it stays unavailable until both are released
- [ ] Affected students: bookings cancelled by M2 or M3 are notified and never counted as no-shows
- [ ] Failure handling: if M1 is down when M2 approves or M3 takes a room offline, retry or roll back?
- [ ] Extra integration points (the brief asks us to discuss): e.g., M3 warns M2 approvers when a room with a pending event goes under repair; M1 no-show count used by M2's permission threshold
- [ ] Deployment window: how we avoid one module's deploy breaking another's integration tests

## Technical setup and working rules

One repository; Python/FastAPI selected. Four services, PostgreSQL and Docker Compose remain proposals. The demo requires a real module-to-module network call, not four separate services.

| Area | Proposal | Decide |
| --- | --- | --- |
| Backend | Python/FastAPI selected | Versions remain open |
| Frontend | Web app (simpler than a WeChat Mini Program) | Confirm |
| Database | PostgreSQL, one schema per module | Confirm |
| Migrations | Tool remains open; replay from empty DB in CI | Evaluate Python-compatible tooling |
| CI/CD | GitHub Actions or GitLab CI | Pick host |
| Deploy | Docker Compose on a test server and a production server | Who provides servers? |
| AI agent | Codex, Qoder or similar | Each member's choice, shared AGENTS.md |

**Git rules**

- Keep one shared `main` with the latest reviewed code and documents. Do not push code or documentation changes directly to main, including as an administrator. Changes reach main by merging a reviewed pull request (PR, also called a merge request).
- Use short-lived task branches named `feature/<issue>-<short-name>`, `fix/<issue>-<short-name>`, `docs/<issue>-<short-name>` or `chore/<issue>-<short-name>`, whether created by a human or an agent. Use actual task/requirement IDs, not invented ones; if none exists, reference the assignment section in the plan and use `<type>/<short-name>` until an ID is assigned. Do not use agent-name prefixes. Follow explicitly requested branch names.
- Reuse the same branch when continuing a task across chats or editing sessions. Batch related documentation edits into one small PR. Read-only work needs no branch. Avoid permanent personal/module branches or a `develop` branch unless the team decides otherwise.
- Human acceptance is required before committing AI-generated changes. This inspection before committing does not replace teammate review of the PR.
- Before merging any PR, obtain a recorded approval from at least one other team member. This includes D/shared-layer, schema and cross-module changes; no second approval is required. Choose an affected owner or API consumer as reviewer where relevant. Authors cannot provide their own required approval. Obtain approval of the updated diff after further changes, and resolve feedback before merging.
- Required checks must pass before merging. Use appropriate inspection for documentation; do not invent tests or claim checks that were not run. While GitHub's protection/rulesets are unavailable or disabled on the private repository, everyone, including admins, follows these rules manually. Missing enforcement does not waive review.
- Commit messages start with the requirement ID: `M1-R03: add T+15 auto-cancel job`
- Humans resolve merge conflicts; never let the AI merge
- Keep AI-generated changes small enough to review; split large ones
- Tag every production release (`v0.1.0`) and keep a CHANGELOG

**From a task branch to main**

1. Define the task's scope, constraints and acceptance criteria, referencing its task/requirement ID or assignment section. For a new task, start from the latest main; for ongoing work, reuse its branch and preserve unrelated changes.
2. Make a small change and run appropriate checks. Inspect and accept AI-generated edits before committing.
3. Commit and publish/push the task branch. Open a PR targeting main, explaining what changed, why, the relevant task/requirement, checks actually run and remaining limitations.
4. Request another team member's review, choosing an affected owner or API consumer where relevant. The reviewer reads the description and changed files, checks verification evidence and records approval or requests changes. One other team member's approval is sufficient for every change type.
5. Once approvals, feedback resolution and required checks are complete, the author or an administrator may merge the PR into main. Use GitHub's merge action rather than pushing the task changes directly to main.
6. Delete the merged task branch, switch locally to main and pull the merged changes before starting another task.

**Repository layout and project rules**

- `Project/`: application modules, migrations, tests and deployment implementation; detailed structure remains open.
- `Notes/`: requirements, decisions and process/ethics evidence.
- Root: `AGENTS.md` and repository-wide CI configuration.
- Follow the maintained [AGENTS.md](../../AGENTS.md); the former illustrative starter is superseded. Module-to-module integration must use public interfaces and demonstrate real network calls.

## Timeline, milestones and agent plan

Kickoff now; the required conversational agent waits until integrations work. The brief sets no deadlines, so we set our own; ask the professor which review lines up with the midterm presentation.

| Phase | Work | Ends with |
| --- | --- | --- |
| Kickoff (now) | Owners + ADR-001; repo + AGENTS.md; requirement baseline | Kickoff review: roles + ADR-001 |
| Iteration 1 | D: login, seat data; pipeline to test env; first feature in each module | Review 1: baseline + iteration 1 |
| Iteration 2 | Main features done; M2→M1 and M3→M1 live; migrations in CI | Review 2: integration live |
| Final | Production release + rollback; required conversational agent demo; slides + video | Final presentation: live demo + video |

Required conversational agent (Iteration 2 → Final): owners add their module's tools; Herman builds the DSH plugin.

**Required conversational agent plan**

- Commit to it at kickoff, but start only after M2→M1 and M3→M1 work end to end
- Each owner writes agent tools that call their module's public API, never its database
- The agent asks follow-up questions when time, place or target is missing, and confirms before booking or cancelling
- Plugin install and config run in the pipeline

**First-week tasks**

- [ ] Herman: repo, branch protection, pipeline skeleton, Docker Compose
- [ ] Herman: login and room/seat master data API with seed data
- [ ] Javid: M1 requirement baseline with IDs and acceptance criteria
- [ ] Natalia: M2 requirement baseline and approval-flow sketch
- [ ] Ayman: M3 requirement baseline and ticket state machine
- [ ] All: review project rules and decision/ethics evidence under Notes; obtain human acceptance before commits
- [ ] All: first OpenAPI draft for each module

## Ethics log and risks

Keep ethics evidence under `Notes/` and add an entry whenever an issue comes up; each of us needs real material for the individual paper.

**Ethics issues to watch**

- No-show records: who can see them, how long they are kept, can students appeal?
- Fairness of bans: does a penalty hit students with unpredictable schedules harder?
- Priority conflicts: whether M2 approvals reject conflicts or cancel seat bookings remains open; repair cancellations require technician warning/confirmation.
- Data minimization: collect only what booking needs; no real student data in test or seed data.
- Trusting AI code: who is accountable for a bug the AI wrote and a human approved?
- Agent safety (required agent): the agent must confirm before acting and never act on a guessed intent.

**Project risks**

| Risk | Effect | Mitigation |
| --- | --- | --- |
| D is late | All modules blocked in week 1 | Herman delivers login and seat data first; others mock D's API from its OpenAPI file meanwhile |
| M1 API changes break M2/M3 | Integration fails late | Contract files reviewed by consumers; integration tests in CI |
| AI writes hollow tests | Bugs reach demo | Break-the-code check on key rules; record it as evidence |
| Big last-minute commits | Weak process evidence | Small merge requests weekly from day one |
| No servers for test/prod | Pipeline demo impossible | Ask the TA which servers are provided; fallback cloud VM |
| Agent work crowds out core work | Core incomplete | Start the agent only after both integrations work |

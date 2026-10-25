# PJ Kickoff Plan

Oct 22, 2026 · Team: Javid, Natalia, Ayman, Herman

## Team and module ownership

Each of the four members owns one module; together they cover all four modules in section 2 of the brief. This is the final delegation agreed by the team.

| Member  | Module                                                                       | Also owns                                                | Bonus agent part                               |
| ------- | ---------------------------------------------------------------------------- | -------------------------------------------------------- | ---------------------------------------------- |
| Javid   | M1 Study seat reservation                                                    | Reminder and no-show rules; the seat-status source field | M1 agent tools (find seats, book, history)     |
| Natalia | M2 Whole-classroom booking & approval                                        | M2 → M1 seat-blocking integration                        | M2 agent tools (apply, check status, withdraw) |
| Ayman   | M3 Facilities repair tickets                                                 | M3 → M1 seat take-down integration                       | M3 agent tools (report, check status, cancel)  |
| Herman  | D Shared layer (RBAC, rooms and seats master data, notifications, audit log) | CI/CD pipeline, Docker, migration tooling                | DSH plugin shell and its pipeline step         |

Everyone reviews merge requests outside their own module. Cross-module, shared-layer and schema changes need at least two approvals.

## Shared-layer decision record (draft)

Proposed decision: Herman owns the whole shared layer D as a dedicated module, plus the pipeline and infrastructure. This is a required Kickoff deliverable; finalize it in class and commit it as `docs/decisions/ADR-001-shared-layer.md`.

**Options considered**

1. D owned by one dedicated member (proposed).
2. D split by subdomain: Javid takes notifications (M1 uses them most), Herman takes RBAC, master data and audit.
3. D folded into M1, since M1 is the hub every integration writes into.

**Factors weighed**

- **Workload balance:** with 4 people and 4 modules, a dedicated D owner keeps loads even. Option 3 would overload M1, already the largest module.
- **Contract governance:** one owner for login, roles and room/seat data means one person approves changes to the contracts all modules depend on.
- **Fault ownership:** when login or master data breaks, it is clear whose module it is.
- **Schedule risk:** everyone needs D in week 1, so its owner must deliver login and seat data first. Option 2 is the fallback if Herman is overloaded.

**How we agreed:** discussion on Oct 23, 2026; record the vote or consensus and any objections here.

- [ ] Pick option and record the reasoning
- [ ] All four members sign off

## Kickoff agenda for tomorrow

Goal for the session: leave with confirmed owners, a signed-off decision record, and a todo list per module.

1. Confirm module owners (5 min)
2. Agree the shared-layer decision and sign off (10 min)
3. Each owner walks through their module's open questions; team decides answers (40 min, about 10 each)
4. Decide the cross-module integration rules (15 min)
5. Pick tech stack and repo host; agree branch and review rules (10 min)
6. Agree whether we commit to the bonus agent, and when we start it (5 min)
7. Assign first-week tasks with owners and dates (5 min)

Whoever takes notes updates this doc live; decisions get written next to each question in the module todo lists.

## Module todo lists

Each list is the decisions to make tomorrow, then the build work. Write the agreed answer beside each question; every requirement needs an ID (e.g., M1-R03) and an acceptance criterion before it counts.

### M1 Study seat reservation — Javid

**Decide**

- [ ] Who can book: all students? Department-owned rooms only for that department's students?
- [ ] No-show penalty: e.g., 3 no-shows in 30 days → 7-day booking ban?
- [ ] Booking window: how far ahead can students book (same day, 3 days, 7 days)?
- [ ] Limits: max 4 hours per booking (configurable); how many active bookings per student at once?
- [ ] Can a student book back-to-back slots to exceed 4 hours?
- [ ] Check-in: when does the room code refresh; can students check in early (e.g., from 10 min before)?
- [ ] Early leave: can students end a booking early and release the seat?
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

- [ ] Permission threshold: who may apply (teachers, student organizations, students with zero no-shows)?
- [ ] Approval chain: how many levels, which roles (e.g., department admin → building admin)?
- [ ] Timeout: how long each level has before auto-cancel (e.g., 48 hours)?
- [ ] Minimum lead time: how far ahead must a request be submitted?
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

- [ ] Who can report (anyone signed in?) and who gets dispatched (repair staff role)?
- [ ] Ticket states: reported → dispatched → under repair → completed → accepted / reopened?
- [ ] Which faults take a room offline (flooding, power) vs. not (one broken lamp)?
- [ ] Escalation: after how long, and to whom?
- [ ] Who accepts completion: the reporter or an admin? What if the reporter never responds?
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
- [ ] Login: simple username/password for the project, or school SSO mock?
- [ ] Room/seat data model: department ownership, opening hours, power-outlet flag
- [ ] Notification channels and message templates
- [ ] What every module must write to the audit log

**Build**

- [ ] Auth service and RBAC checks usable by all modules (week 1)
- [ ] Room and seat master data API + seed data (week 1)
- [ ] Notification service (email first)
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

One Git repository, one service per module, all started by Docker Compose. Separate services are needed because the final demo must show one module calling another over the network.

| Area | Proposal | Decide |
| --- | --- | --- |
| Backend | Spring Boot or FastAPI, whichever most of us know | Pick one |
| Frontend | Web app (simpler than a WeChat Mini Program) | Confirm |
| Database | PostgreSQL, one schema per module | Confirm |
| Migrations | Flyway (Java) or Alembic (Python); replay from empty DB in CI | Follows backend |
| CI/CD | GitHub Actions or GitLab CI | Pick host |
| Deploy | Docker Compose on a test server and a production server | Who provides servers? |
| AI agent | Codex, Qoder or similar | Each member's choice, shared AGENTS.md |

**Git rules**

- `main` is protected; work on `feature/<module>-<short-name>` branches
- Every change goes through a merge request with passing tests and one reviewer (two for D, schema or cross-module changes)
- Commit messages start with the requirement ID: `M1-R03: add T+15 auto-cancel job`
- Humans resolve merge conflicts; never let the AI merge
- Keep AI-generated changes small enough to review; split large ones
- Tag every production release (`v0.1.0`) and keep a CHANGELOG

**Repo layout**

```
/AGENTS.md            project rules for AI agents
/docs/requirements/   requirement baseline with IDs and acceptance criteria
/docs/decisions/      decision records (ADR-001 ...)
/docs/ethics-log.md   ethics issues as we meet them
/services/m1 m2 m3 d  one folder per module, each with migrations and tests
/agent/               DSH plugin (bonus)
/deploy/              Docker Compose and environment config
/.github/workflows/   pipeline
```

## AGENTS.md starter

Commit this in the first week so the AI never needs the same instruction twice. Fill the bracketed parts once the stack is chosen.

```markdown
# AGENTS.md — Campus Resource Service Platform

## Project
Four services: m1 (seat reservation), m2 (room booking & approval),
m3 (repair tickets), d (auth/RBAC, rooms & seats, notifications, audit).
Stack: [backend], [database], [migration tool], Docker Compose.

## Boundaries
- Work only inside the service folder named in the task.
- Never read or write another service's database. Call its public API
  as defined in services/<name>/openapi.yaml.
- Never change an openapi.yaml, a migration, or anything in services/d
  unless the task says so explicitly.

## How to work
1. Before writing code, reply with a plan: files to change, approach,
   tests to add. Wait for approval.
2. Keep each change small enough for one human review.
3. Reference the requirement ID (e.g., M1-R03) in code comments for
   business rules and in the commit message.

## Database
- Schema changes only as a new versioned migration file. Never edit
  an applied migration. Never change the database by hand.
- Seed data scripts must be idempotent and separate from migrations.

## Tests
- Every business rule gets a test that fails if the rule is broken.
- Do not assert constants, do not mock the code under test, do not
  add tests for empty branches.
- Run all tests before saying a task is done.

## Never
- Resolve merge conflicts.
- Commit secrets or real personal data.
- Silently drop a requirement; mark it unfinished instead.
```

## Timeline, milestones and bonus plan

Kickoff now; the bonus agent waits until integrations work. The brief sets no deadlines, so we set our own; ask the professor which review lines up with the midterm presentation.

| Phase | Work | Ends with |
| --- | --- | --- |
| Kickoff (now) | Owners + ADR-001; repo + AGENTS.md; requirement baseline | Kickoff review: roles + ADR-001 |
| Iteration 1 | D: login, seat data; pipeline to test env; first feature in each module | Review 1: baseline + iteration 1 |
| Iteration 2 | Main features done; M2→M1 and M3→M1 live; migrations in CI | Review 2: integration live |
| Final | Production release + rollback; bonus agent demo; slides + video | Final presentation: live demo + video |

Bonus agent (optional, Iteration 2 → Final): owners add their module's tools; Herman builds the DSH plugin.

**Bonus agent plan**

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
- [ ] All: commit AGENTS.md, ADR-001 and ethics-log.md
- [ ] All: first OpenAPI draft for each module

## Ethics log and risks

Start `docs/ethics-log.md` this week and add an entry whenever an issue comes up; each of us needs real material for the individual paper.

**Ethics issues to watch**

- No-show records: who can see them, how long they are kept, can students appeal?
- Fairness of bans: does a penalty hit students with unpredictable schedules harder?
- Priority conflicts: an approved M2 event can cancel students' seat bookings.
- Data minimization: collect only what booking needs; no real student data in test or seed data.
- Trusting AI code: who is accountable for a bug the AI wrote and a human approved?
- Agent safety (bonus): the agent must confirm before acting and never act on a guessed intent.

**Project risks**

| Risk | Effect | Mitigation |
| --- | --- | --- |
| D is late | All modules blocked in week 1 | Herman delivers login and seat data first; others mock D's API from its OpenAPI file meanwhile |
| M1 API changes break M2/M3 | Integration fails late | Contract files reviewed by consumers; integration tests in CI |
| AI writes hollow tests | Bugs reach demo | Break-the-code check on key rules; record it as evidence |
| Big last-minute commits | Weak process evidence | Small merge requests weekly from day one |
| No servers for test/prod | Pipeline demo impossible | Ask the TA which servers are provided; fallback cloud VM |
| Bonus eats core time | Core incomplete | Start the agent only after both integrations work |

# Requirements template

Use one entry per independently verifiable behavior. Module owners draft their entries; affected consumers review shared behavior. Requirement IDs remain stable even when Linear tasks change. Keep unfinished requirements visible. A requirement without acceptance criteria is not ready for implementation.

Distinguish assignment requirements from team-selected policies. Cite the relevant section of the [assignment](../assignment/assignment-brief.en.md) and record unanswered questions rather than inventing a decision. Store completed requirement documents under `Notes/`; link them from the relevant Linear tasks.

## Copyable entry

| Field | Value to fill |
| --- | --- |
| Requirement ID | Unique stable ID, e.g. `M1-Rxx`, `M2-Rxx`, `M3-Rxx`, `D-Rxx` or `ENG-Rxx` |
| Title | Short behavior description |
| Module / owner | Responsible module and person |
| Source | Assignment section, or team decision link and rationale |
| Classification | Assignment requirement / team policy / additional scope |
| Behavior | Actor, action, conditions and observable outcome |
| Dependencies | Required data, contracts, other requirement IDs and owners |
| Verification method | Unit / database integration / API / network integration / browser / manual review, with intended assertion |
| Implementation link | Pending, then actual code and PR links |
| Verification evidence | Pending, then test locations and review/CI evidence |
| Linear task | Tracking issue link |
| Status | Draft / agreed / in progress / verified / unfinished |

### Acceptance examples

- Given [initial state], when [action], then [observable result].
- Given [relevant denial, boundary or failure condition], when [action], then [expected result and absence of prohibited side effects].

### Open questions and agreement

- Unresolved policy or dependency: [question, responsible person, resolution needed].
- Review: [actual reviewers, date, decision and objections; leave pending until reviewed].

Before marking verified, link the implementation and successful verification for all acceptance examples. For critical automated tests, record a deliberate-defect check showing the test detects broken behavior. Do not use a passing mock-only test as evidence of a working cross-module flow.

## Illustrative example — not an agreed baseline entry

The ID below is an example only; confirm uniqueness before adopting it.

| Field | Example |
| --- | --- |
| Requirement ID | `M1-R01` (illustrative) |
| Title | Restrict department-owned rooms to that department's students |
| Module / owner | M1 / Javid; D / Herman supplies identity and room data |
| Source | Assignment Appendix 1, Basic concepts: Study room |
| Classification | Assignment requirement |
| Behavior | A student's reservation for a department-owned room is permitted only when the student's department matches the room's department; all other booking rules still apply. |
| Dependencies | Trusted student department and room ownership from D; M1 reservation creation |
| Verification method | Unit tests for eligibility; API/database integration tests proving denied requests create no reservation |
| Implementation link | Pending — not implemented |
| Verification evidence | Pending — tests not implemented or run |
| Linear task | [EIE-51](https://linear.app/eie60029-group-7/issue/EIE-51) |
| Status | Draft example |

### Acceptance examples

- Given an authenticated student from department A, an available seat in department A's room and an otherwise valid booking, when the student reserves it, then the reservation is created.
- Given an authenticated student from department B and a room owned by department A, when the student attempts a reservation, then access is denied and no reservation is created, even if the request submits department A as a client-supplied field.

### Open questions and agreement

- Herman and Javid must agree the trusted identity/room contract and handling of missing department data before implementation.
- No team review or approval has been recorded for this example.

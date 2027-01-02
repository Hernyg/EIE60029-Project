# Final demonstration and evidence plan

The [assignment §§3–7](../assignment/assignment-brief.en.md) require a live demonstration and a traceable record of how the team developed and verified the system. Record evidence from the deployed revision once demonstrated.

| Required demonstration | Acceptance evidence |
| --- | --- |
| Deploy to a fresh environment | Start with a disposable team target and empty PostgreSQL volume. Record the commit, pipeline run, migrations and readiness for all four services. |
| Trigger build and tests from a change | Show a reviewed pull request or push starting CI, a behavior test, and the gate that blocks delivery after a failed check. |
| Deploy a schema change | Pick a versioned migration. Show the before and after revision and confirm representative synthetic data evolved correctly. |
| Release and roll back | Show two reviewed tags with compatible schemas. Record the production approval, running version and health before and after rollback. |
| Show cross-module write-back | Approve a classroom application and show its source and attempt ID on M1 seats. Withdraw it and show release. Demonstrate repair start and acceptance, including independent overlapping restrictions. |
| Demonstrate natural language | Start with an ambiguous booking request, show clarification and approve the prepared operation. Verify the resulting record in the public API or interface. |

For each demonstration, link the requirement to code, a test, the pull request approval and the deployed revision. The team still needs to assign demo operators and record deployment windows, approval and rollback ownership. See the [shared decisions](../decisions/shared-decisions.md).

For coursework, record the D ownership decision and actual team rationale, outcomes of human review, meaningful AI test failures and ethics decisions. Participants can use incidents such as private booking-history access, booking displacement, scoped approvals and mistaken no-show correction. Each author should explain their personal contribution and cite evidence using synthetic identifiers where possible. See the [project rules](../../AGENTS.md).

## 2 January rehearsal checklist

See [the acceptance matrix, rehearsal evidence and post-merge runbook](january-demo-rehearsal.md). Checks below apply only to the stated environment.

- [x] Disposable deployment, local push gate and negative gate, populated schema upgrade, approved local release and rollback
- [x] Local teacher queue and Retry under simulated API rewriting, technician landing and catalogue denial
- [x] Isolated 101 and 201 decisions, source-specific release, coordinated repairs and independent blocks
- [x] Synthetic MCP stdio confirmation and withdrawal, queue replay and local calendar deadline
- [ ] Review and merge, verify the deployed test SHA, retest both roles and approved synthetic flows behind the public proxy
- [ ] Verify the real conversational host, presentation layout, keyboard and network preflight, operators and live section 7 run

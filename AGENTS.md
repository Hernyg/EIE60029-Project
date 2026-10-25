# Project instructions

## Context and scope

- Read the task's acceptance criteria and relevant requirements before editing. Each task needs a clear scope, constraints and a Linear issue or requirement ID.
- The authoritative assignment is `Notes/Pj-任务书.pdf`; `Notes/assignment-brief.en.md` is its English translation. Kickoff notes and architecture proposals are not proof of team agreement.
- Keep application implementation in `Project/` and requirements, decisions and process evidence in `Notes/`. Repository-wide rules and CI configuration may live at the root.
- Work within the assigned module and task. Include shared code, API or schema changes explicitly in the plan and obtain the affected owners' review.
- Module ownership: Javid owns M1 reservations; Natalia owns M2 classroom approvals; Ayman owns M3 repairs; Herman owns D shared capabilities and infrastructure. The architecture proposal remains pending team review.

## Plan and implement

1. Before implementation, state the intended behavior, files/areas to change, approach and verification. An already approved task plan is sufficient; do not repeat approval requests for work within that scope.
2. Keep changes small enough for human review. Identify unresolved requirements rather than inventing policy or silently removing unfinished work.
3. Use behavior-first TDD for business rules, permissions, bug fixes and integrations: write a meaningful test, observe it fail for the intended reason, implement the smallest change, then refactor with tests passing.
4. Documentation, layout and configuration changes use appropriate inspection or checks; do not invent meaningless tests to satisfy the process.
5. Report what changed, checks actually run, results and remaining limitations. Never claim an unrun test passed.

## Test quality

- Test observable behavior. Do not assert constants, cover empty branches or mock away the logic under test.
- Use isolated synthetic data. Exercise database constraints and migrations against real PostgreSQL when that stack is adopted; use real network calls for cross-module acceptance tests.
- Test doubles may isolate external dependencies during unit tests, but do not count as proof of working integration.
- Cover relevant denial paths, conflicts, retries and failures as well as success. Use a controllable clock for time-dependent rules instead of waiting in tests.
- For critical rules, temporarily introduce a deliberate defect, confirm the intended test fails, restore the code and rerun. Record the result in the PR; never leave deliberate defects in a commit.
- Record concise red/green evidence in PRs. Run relevant tests after changes and all required CI checks before merge; keep main passing.
- No application or test tooling exists yet. Do not invent executable setup/test commands. Add verified commands here or link to their maintained instructions when the starter is implemented.

## Boundaries and data

- D owns identity/permissions, room and seat master data, notifications and audit. M1 owns time-dependent seat availability. M2 and M3 request availability changes through M1's public interface.
- Do not read or write another module's database or import its business implementation. Coordinate public contracts with consumers.
- Submit schema changes as new versioned migrations; never edit applied migrations or change the database manually. Verify replay from an empty database.
- Keep seed scripts idempotent and separate from business data. Never commit secrets or real personal/student data.
- Record privacy, fairness and AI-verification issues when encountered, with the participating owner and response, for later individual reflection.

## Review and version control

- Use a task branch and a pull request; no direct work on main. Follow an explicitly requested branch name, otherwise use `codex/<short-task-name>` for agent-created branches.
- Human acceptance of AI-generated changes is required before committing. Leave changes uncommitted until that acceptance is given; do not interpret implementation authorization as acceptance of unseen results.
- Reference the relevant requirement or task ID in commit messages and explain what changed and why. Link implementation and verification evidence back to requirements.
- Follow the kickoff review policy: one reviewer for ordinary changes and at least two approvals for D/shared-layer, schema or cross-module changes. Consumers review API changes.
- Failed required checks block merging and later delivery stages. Humans resolve merge conflicts; agents must not resolve them independently.
- When delivery is implemented, use traceable release tags, automatic test-environment deployment, manually approved production releases and a verified rollback procedure.

# Project instructions

## Context and scope

- Read the task's acceptance criteria and relevant requirements before editing. Each task needs a clear scope, constraints and a Linear issue or requirement ID.
- The authoritative assignment is `Notes/assignment/Pj-任务书.pdf`; `Notes/assignment/assignment-brief.en.md` is its English translation. Kickoff notes and architecture proposals are not proof of team agreement.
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
- D's first slice has verified local setup and test commands in `Project/d-shared/README.md`. Use those maintained instructions; other modules remain unimplemented. Never claim an unexecuted command or remote CI run passed.

## Boundaries and data

- D owns identity/permissions, room and seat master data, notifications and audit. M1 owns time-dependent seat availability. M2 and M3 request availability changes through M1's public interface.
- Do not read or write another module's database or import its business implementation. Coordinate public contracts with consumers.
- Submit schema changes as new versioned migrations; never edit applied migrations or change the database manually. Verify replay from an empty database.
- Keep seed scripts idempotent and separate from business data. Never commit secrets or real personal/student data.
- Record privacy, fairness and AI-verification issues when encountered, with the participating owner and response, for later individual reflection.

## Review and version control

- Keep one shared `main` branch containing the latest reviewed code and canonical documents. Use short-lived task branches and pull requests for both code and documentation; do not push changes directly to main. Do not introduce permanent personal/module branches or a `develop` branch without a team decision.
- Before editing, check the current branch and working tree. Start a new task from the latest main, but reuse an existing branch when continuing the same coherent task, including across chats and editing sessions. Do not create a branch per message or session. Read-only questions and reviews require no branch. Preserve unrelated local changes.
- Name branches by purpose: `feature/<issue>-<short-name>` for functionality, `fix/<issue>-<short-name>` for bug fixes, `docs/<issue>-<short-name>` for documentation and `chore/<issue>-<short-name>` for tooling/infrastructure. Use the actual task or requirement ID; do not invent IDs. If none exists, reference the relevant assignment section in the task plan and use `<type>/<short-name>` until an ID is assigned. Follow an explicitly requested branch name. These conventions apply equally to humans and agents; do not use agent-name prefixes such as `codex/` or `claude/`.
- Define the task's scope, constraints and acceptance criteria before making a small, coherent change. Update relevant requirements and verification evidence alongside implementation, and run the appropriate checks before review.
- Human acceptance of AI-generated changes is required before committing. Leave changes uncommitted until that acceptance is given; do not interpret implementation authorization as acceptance of unseen results.
- Reference the relevant requirement or task ID in commit messages and explain what changed and why. Link implementation and verification evidence back to requirements.
- After human acceptance, commit and push the task branch and open a pull request describing the task/requirement, what changed and why, checks actually run and remaining limitations. After review and passing required checks, merge and delete the task branch. Update from main before starting the next task. Do not treat acceptance before committing as a substitute for pull-request review.
- Keep shared requirements, decisions and process evidence in `Notes/` on main through promptly reviewed documentation pull requests. Batch related notes into one coherent update. Clearly label proposals as draft or pending team agreement; merging a proposal does not by itself record team agreement.
- Every change to main, including documentation and administrator-authored changes, must arrive through a pull request approved by at least one other team member before merging. The same minimum applies to D/shared-layer, schema and cross-module changes; no second approval is required. Authors cannot supply their own required approval. Choose an affected owner or API consumer as reviewer where relevant. The author or an administrator may merge after approval and required checks pass. If review feedback leads to further changes, obtain approval of the updated diff before merging.
- Enforce this review policy manually while GitHub branch protection/rulesets are unavailable or disabled on the private repository. Record approvals in the pull request; lack of automated enforcement is not permission to push directly to main or merge without review. Agents must not bypass this policy.
- Failed required checks block merging and later delivery stages. Humans resolve merge conflicts; agents must not resolve them independently.
- When delivery is implemented, use traceable release tags, automatic test-environment deployment, manually approved production releases and a verified rollback procedure.

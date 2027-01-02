# Combined assignment verification

The combined review checkout starts from main at 8836620. Its source drafts remain available in their individual worktrees. Review coherent changes before committing.

| Check | Result |
| --- | --- |
| Four-service image build and fresh PostgreSQL startup | All four applications healthy. All four migrations and all three provisioning jobs exited successfully. |
| Python test suites | D 113, M1 80, M2 96, M3 56, business tools 11. D and M3 OpenAPI checks passed. |
| Cross-module HTTP and Chromium tests | 16 passed against the combined stack, including classroom approvals, seat write-back, repair coordination producer behavior, rebooking and operations. |
| M2 browser JavaScript tests | 19 passed. |
| Live MCP smoke | Passed calls through M1, M2 and M3 on the combined stack. |
| Workflow and Compose configuration | Actionlint and both standard and production Compose configuration checks passed locally. |

The combined build required an explicit classroom asset build context and inclusion of both stylesheets. The browser suite also needed a higher login rate limit for the disposable account fixtures. M2 test fixture setup uses the owner of its disposable database so it can truncate test rows. Application containers continue to use the restricted runtime account.

The follow-up run against the restored four-service stack passed the D→M1 deactivation and M3→M2 repair-start tests. Five SMTP tests passed with synthetic delivery. Production still needs the approved Fudan calendar file, real SMTP configuration and verification, and approved deployment targets. Follow the [delivery runbook](../../Project/deploy/README.md) and [demonstration plan](final-demonstration-plan.md).

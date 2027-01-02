# SH-09 delivery verification

Assignment [§§3 and 7](../assignment/assignment-brief.en.md) require automatic verification, fresh database migration, test deployment, and an approved production release with rollback. See the [delivery guide](../../Project/deploy/README.md) for the configuration and demonstration steps.

- Local Docker Compose built all four runtime images once, started a fresh synthetic PostgreSQL volume and ran all four migrations before D, M1, M2 and M3 became healthy.
- Module checks passed for D (98), M1 (70), M2 (91) and M3 (56). M2's opt-in test ran separately and passed against live D and M1 using the restricted runtime database role. The M2 test uses a synthetic approval policy. All 10 existing cross-module tests passed, including the M3 to M1 state write-back. Both public contract exports matched.
- The first restricted-role M2 write failed because PostgreSQL rejected access to the audit-event sequence. After granting sequence usage to the runtime role, the live test passed on a fresh replay.
- Actionlint, Bash syntax, Ruff check and format across all modules, and Compose validation for test and production passed. The release shell script was also exercised with a stubbed Docker runtime. A failed deploy preserved the last healthy release and recorded the pending target. Rollback restored the recorded release without invoking migrations, and a never-deployed target was rejected.

The GitHub workflow, actual environment approvals, and live production deployment and rollback still require deployment infrastructure and a rehearsal on the team's environments. The local release-state tests used a stub and provide no evidence of a live rollout.

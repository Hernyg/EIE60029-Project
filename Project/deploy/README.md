# Delivery pipeline

> **Current hosting (EIE-77):** the team runs a single public site, `https://hnysted.com/campus/`, backed by the `test` stack (synthetic demo data). Pushes to `main` deploy it automatically. Approved `deploy`/`rollback` dispatches of a release tag still pass the `production` reviewer gate, but act on that same stack. The separate production stack below is not used.

The [Campus delivery workflow](../../.github/workflows/campus-delivery.yml) covers assignment §§3 and 7 and the [SH-09 release decisions](../../Notes/decisions/shared-foundation-proposals.md). Every push and pull request builds D, M1, M2 and M3 on a disposable runner, provisions a fresh PostgreSQL volume, runs the four migration chains and verifies the module and cross-module tests. A failed verification job blocks the deployment jobs.

## Set up the team environments

- Provision dedicated Linux runners for test and production. Assign the respective `campus-test` and `campus-production` labels and configure Docker Engine, Docker Compose 2.24.4 or newer, Git, Bash and `flock`. Deployment jobs run for verified `main` pushes and approved production dispatches. Pull requests run on disposable GitHub-hosted runners.
- Set `CAMPUS_DEPLOY_ROOT` in each runner service's environment. Create its `test` or `production` subdirectory with a private `campus.env` file readable by the runner account. Run `python d-shared/scripts/init_local.py` from a disposable copy of `Project/` to generate the expected variable names and URL-safe random values. Install separate fresh values on each target. Preserve database passwords and service tokens across deployments. Use an independent persistent database volume per environment and keep backups with a tested restore procedure.
- Create the GitHub `test` environment, restrict it to `main`, then set repository variable `CAMPUS_TEST_ENABLED=true`. A successful `main` build then deploys automatically with synthetic fixtures. Use the `Campus delivery / verify` job as a required check where branch rules are available. Record the required affected-owner review in the pull request.
- Protect the GitHub `production` environment with required reviewers, disable self-review, and restrict it to `main`. Supply the repository secret `CAMPUS_ENV_CONFIG_TOKEN` with read access to production environment configuration. The workflow checks for a required-reviewer rule before dispatching the production job. Use a repository plan that supports the reviewer rule on this repository.
- Set the production environment variable `CAMPUS_PUBLIC_ORIGIN` to the public HTTPS origin. Route it through a host-managed TLS reverse proxy to D's loopback port (default 8000). Production keeps the database and other application ports on the Compose network, sets secure session cookies, and runs migrations without synthetic seeds. Production user and catalogue provisioning are separate prerequisites.

Set CAMPUS_WORKING_CALENDAR_PATH in the production host environment file to the absolute path of the approved Fudan working calendar snapshot. Production mounts the snapshot read-only in D and uses working hours for M2 approval deadlines. See the [working calendar contract](../contracts/d-approval-calendar.md).

Each environment has one Compose project and one deployment lock. The script builds before taking apps offline, then applies migrations and waits for the applications to reach readiness. Use the same host lock for scheduled tests against that environment to avoid running during the deployment window. CI tests use their own database and network.

## Release and recover

1. Tag a reviewed commit reachable from `main` with a new annotated version tag such as `v0.1.0`. Publish the tag and describe changes since the prior tag. Keep the tag at the reviewed commit.
2. From the Campus delivery workflow on `main`, select **Run workflow**, choose `deploy`, and enter the tag. Wait for verification and for an environment reviewer to approve the deployment.
3. As part of release acceptance, verify the app over its public origin. The deployment directory's `current` file records the tag (or test revision), commit and timestamp last reported healthy. `history` records successful deployments. A remaining `pending` file records an interrupted or failed operation. Use its release commit directory and inspect Compose service status and migration logs before retrying. Keep the previous successful release directory and images.
4. For an application rollback, choose `rollback` and enter the previously successful tag. The same CI and approval gates apply. The script restores those application images on the existing database and waits for readiness. Test compatibility of the older application against the new schema before a production migration. For incompatible data changes, follow the separately rehearsed backup/restore or forward-fix procedure.

For the final demo, provision a fresh test target, show a change triggering the pipeline, record the migration revision and data before and after a schema change, and demonstrate an approved release and compatible rollback on the team's demo infrastructure. Use the live [cross-module tests](../tests/README.md) to show state write-back across services.

Host, reviewer, TLS, and demo rollout configuration remains pending team confirmation. The workflow includes a local stack build and tests; remote deployment evidence must come from an actual environment run.

## Production email delivery

**Single-site demo (EIE-77, SH-06).** Both automatic and approved releases use the
`test` launcher. It does not load the SMTP overlay, even when `smtp.json` exists.
Trigger a synthetic reminder and verify the queued event in D. Record queue acceptance
separately from email delivery. External delivery remains unverified until a controlled
SMTP test confirms receipt with a synthetic account.

The production launcher enables the SMTP worker when a private **smtp.json** is present in the production environment directory beside **campus.env**. Give the D service read access to the file and keep it outside the repository. The JSON fields are **host**, **port**, **tls** (starttls or implicit), **sender**, optional **username** and **password** together, and **recipients** (a mapping from D user IDs to verified mailboxes). Absence of this file leaves events queued. Changing it requires restarting D.

D uses the host trust store to verify the SMTP relay certificate. It retries failed mail and unmapped recipients after a delay, suppresses expired reminders, and leaves a recorded outcome in the queue. SMTP acceptance can be uncertain if a worker stops between server acceptance and local recording. A retried message uses the same Message-ID. Verify the relay, sender and recipient directory with synthetic addresses before using the production transport.

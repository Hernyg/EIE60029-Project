# EIE-65 implementation and verification

Date: 3 November 2026. Owner: Herman. Branch: `development`. [Task](https://linear.app/eie60029-group-7/issue/EIE-65), planned under EIE-50. Requirements: [D first slice](../requirements/d-login-room-listing.md). Commands: [D guide](../../Project/d-shared/README.md).

## Implemented

FastAPI + PostgreSQL identity, configurable room-read permissions, opaque sessions, cookie/CSRF and bearer transports, active-room pagination, denial auditing, plain HTML client, versioned migrations and preserving synthetic seeds. Runtime database credentials have only the required read/session/audit grants; the separate one-shot migration/seed job has schema-owner credentials. No other module database is accessed.

## Red/green and test effectiveness

- Initial room-denial test failed with 404 instead of required 401 before implementation.
- Before auth/room routes were added, all 23 identity/catalogue cases failed on missing endpoints (404 rather than the expected behavior). Real PostgreSQL was already providing their isolated fixtures.
- Before HTML was written, the live browser test failed because the login form did not exist. A later run exposed a bootstrap race that cleared typed passwords. Disabling form inputs until initialization completed fixed the test and behavior.
- After implementation: 40 tests passed, including real PostgreSQL constraints, runtime denial of schema/master-data writes, migration downgrade/replay, non-destructive seed reruns, concurrent throttling and live-HTTP Chromium flows. Expiry uses a controllable clock; no seven-day waits.
- Deliberate defect: bypassed the room-read permission check. The intended denial test failed with 200 instead of 403. Restored original code and reran: one test passed. No deliberate defect remains.
- Lint/format, lockfile compatibility, installed dependency checks and generated contract comparison passed locally. Docker Compose built/started D and PostgreSQL, with readiness returning OK. The final rebuilt container passed browser login/list/logout, rejection of the logged-out credential, OpenAPI comparison against the committed candidate export, and mobile login layout checks. The runtime container exposes neither migration URL nor seed password. The final suite passed all 40 tests without warnings; 142 local Markdown links resolve.

## Windows startup follow-up

On 4 November, a Windows PowerShell setup reached Docker Compose but failed because an existing local PostgreSQL volume did not match the generated `.env` credentials; after resetting that disposable project volume, the mounted `bootstrap.sh` failed because Windows Git had checked it out with CRLF. Added a repository `.gitattributes` rule to preserve LF for shell scripts and documented the Windows startup and recovery steps in the D guide. After the fix, PostgreSQL and D were healthy, the migration job exited 0, and `GET /health/ready` returned HTTP 200. This was a local startup check, not a GitHub Actions run or teammate setup trial.

## Workstation setup

Default Python 3.12.10 and its Whisper/PyTorch packages were preserved. Updated uv 0.8.12 to 0.13.7; the earlier Python 3.14.10 download error came from the old uv catalogue, not proof of dependency incompatibility. Installed Python 3.13.18 side by side and verified the project's locked dependencies/imports on it, rather than replacing the user's existing environments. FastAPI 0.162.0, SQLAlchemy 2.1.6, Alembic 1.20.1 and Psycopg 3.3.7 were installed; PostgreSQL is 17.11. Test tooling includes httpx2 to match the current Starlette TestClient.

Docker Desktop 4.54.0 failed before engine startup on stale Windows AF_UNIX sockets (`Docker/run/dockerInference`, then `docker-secrets-engine/engine.sock`). Stopped its failed processes, preserved the runtime directories with timestamped backup names under LOCALAPPDATA, and let Docker recreate them. No container volumes, settings or credentials were reset. The engine then pulled and ran hello-world successfully. This is a local repair, not an assertion that the upstream Windows socket issue cannot recur. See [Docker's issue](https://github.com/docker/desktop-feedback/issues/527).

## Limits and review handoff

No GitHub Actions run, production deployment, teammate setup trial or consumer approval is claimed. Workflow publication requires GitHub workflow write permission. Javid should review the catalogue contract; a teammate should follow the startup guide independently. Cross-module HTTP integration waits for M1/M2/M3; these tests prove this D slice only.

Seats, administration, password reset/temporary-password recovery UI, WeChat, notification delivery and full audit/session/attempt cleanup/retention remain later work. Later admin disabling/reset must revoke sessions transactionally. Local fixtures are synthetic; generated credentials live only in ignored Project/.env. Cookie security follows the local/HTTPS configuration; the Compose setup is not a production recipe.

Security references: [password storage](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html), [session management](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html), [CSRF prevention](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html).

## Engineering ethics / AI verification

Herman's user-selected first slice lists active catalogue entries across departments while preserving the distinction from booking eligibility. Response privacy excludes credentials and other users' account data. No new fairness/booking policy is implemented in D. AI-generated behavior was checked with real database/browser tests and the deliberate permission defect above; human review remains pending.

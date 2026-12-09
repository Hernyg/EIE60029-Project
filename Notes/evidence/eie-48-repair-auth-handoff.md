# EIE-48 repair authentication: handoff to PR #17

9 December 2026. Prepared for Natália, who carries this work through PR #17 (Herman's decision). The changes are uncommitted in worktree `EIE60029-EIE-48-m2-m3-repair` (branch `work/EIE-48-m2-m3-repair`, base `5f522e7`, the head of PR #17). The cross-module terms and Herman's decisions are in the [draft agreement](../../Project/contracts/m2-repair-coordination-api.md). Natália and Ayman have not yet accepted that draft.

## Files to merge

M2 code:

- `Project/m2-classrooms/app/repair_auth.py` (new). The M3 service token and technician-session verifier.
- `Project/m2-classrooms/app/main.py`. Uses the verifier by default, requires `ticket_id` on the conflict query, and returns `403` for the M3 token outside `/api/v1/repair-coordination`.
- `Project/m2-classrooms/app/repair_coordination.py`. The conflict token is bound to the ticket. Status reads need only the service token. The result gains five fields.
- `Project/m2-classrooms/app/settings.py`. Adds `M2_M3_SERVICE_TOKEN`.

M2 tests:

- `Project/m2-classrooms/tests/test_repair_authorization.py` (new).
- `Project/m2-classrooms/tests/test_backend.py`. The test authorizer gains `authorize_service`, and the coordination requests gain `ticket_id`.
- `Project/m2-classrooms/tests/test_live_services.py`. A second live check that uses the real verifier.

Deployment files:

- `Project/m2-classrooms/Dockerfile` (new).
- `Project/m2-classrooms/uv.lock` (new).
- `Project/m2-classrooms/scripts/provision.sql` (new).
- `Project/compose.yaml`. Adds `provision-m2`, `migrate-m2` and `m2`, plus empty-default M2 settings for M3.
- `Project/.env.example`.
- `Project/d-shared/scripts/init_local.py`. A separate `M2_KEYS` tuple.

Documentation:

- `Project/m2-classrooms/README.md`.
- `Project/m2-classrooms/tests/README.md`.
- `Project/contracts/m2-repair-coordination-api.md` (new).

No migration was added.

## Expected overlap

The EIE-71 fixes patch edits `app/main.py`, `README.md` and `tests/test_backend.py` in hunks that differ from these. A merge should be clean, but a person must resolve any conflict.

| File | This work changes | The EIE-71 patch changes |
| --- | --- | --- |
| `app/main.py` | imports, verifier wiring, middleware, `ticket_id` query parameter | the `Submission` model and application routes |
| `README.md` | the repair coordination section and a Compose note | the API and D sections |
| `tests/test_backend.py` | `TestRepairAuthorizer`, `approved_repair_request` and the pagination test parameters | the `Scenario` double and new tests at the end of the file |

The EIE-71 tests do not call the repair coordination routes.

The EIE-69 worktree edits `compose.yaml` (the `d` service), `.env.example` and `init_local.py` around `M2_D_SERVICE_TOKEN`. This work leaves that key to EIE-69 and only reads it as `${M2_D_SERVICE_TOKEN:-}` in the `m2` service.

## Checks to rerun after merging

From `Project/m2-classrooms`:

```sh
uv sync --python 3.13
export M2_TEST_DATABASE_URL='postgresql+psycopg://m2:m2-local@127.0.0.1:55433/m2'   # disposable
M2_DATABASE_URL="$M2_TEST_DATABASE_URL" uv run alembic upgrade head
M2_DATABASE_URL="$M2_TEST_DATABASE_URL" uv run alembic check
uv run ruff check .
uv run pytest -q
node --test tests/*.test.mjs
```

Pre-merge results on 9 December:

- pytest: 52 passed and 2 skipped without the live services. With live D and M1 from Compose, 54 passed.
- Node: 13 passed.
- `alembic check`: clean.
- `ruff check`: clean.

For the live checks, also set `M2_TEST_D_URL`, `M2_TEST_M1_URL`, `M2_TEST_D_SEED_PASSWORD`, `M2_TEST_M1_TOKEN` and `M2_TEST_M3_TOKEN` against an isolated stack, then run `uv run pytest -q tests/test_live_services.py`.

From `Project`:

- Run `docker compose config` with a `.env` file that lacks the M2 keys. It should pass.
- Run `docker compose -p <unique> up -d --build` after `init_local.py`. Override the `campus-local-*` image names so the shared tags are left alone.
- Over real HTTP, check that:
  - `/health/ready` on M2 returns `200`;
  - a missing or wrong `X-Service-Token` returns `401`;
  - a teacher gets `403`;
  - the M3 token on `/api/v1/applications` returns `403`;
  - a technician can query and send an empty `POST` once M3 protection exists;
  - a status read with only the service token returns the same result.

All six passed before the merge.

## Still open

- M2 does not yet call D's approval-policy endpoints (`M2_D_SERVICE_TOKEN`). This is Natália's EIE-71 item, so submissions return `503` in Compose until it is done.
- M3 has no M2 client. Ayman must agree to the ticket binding.
- Natália and Ayman still decide the field contract, abort behaviour, retention and escalation listed in the draft agreement.

# M3 repairs

Owner: Ayman. Task: EIE-53 (workflow), with integration rules in EIE-48. Candidate for review on a task branch; **nothing here is accepted, committed or approved by the team.**

Implements the repair ticket workflow from [Notes/meetings/m3-repair-workflow-draft.md](../../Notes/meetings/m3-repair-workflow-draft.md) (transitions `M3-W-T01`..`T11`) and the owner policies in [Notes/requirements/m3-repairs.md](../../Notes/requirements/m3-repairs.md). Policy values marked **[Proposed]** in the draft are settings (`M3_*`), not agreed policy.

## Layout

| Path | Purpose |
| --- | --- |
| `app/workflow.py` | Transitions, guards, audit events, notification outbox, sweep |
| `app/clients.py` | HTTP clients for D (identity, rooms) and M1 (restrictions). No other module's database or code is used |
| `app/main.py` | FastAPI routes under `/api/v1`. Start with `uvicorn app.main:create_app --factory` |
| `migrations/` | Alembic, schema `m3` (tickets, ticket_events, notification_outbox) |
| `seeds/demo.py` | Idempotent synthetic tickets (submitted, assigned, closed only) |
| `tests/` | Real PostgreSQL; D and M1 replaced at the HTTP transport only |

## API summary

All endpoints need `Authorization: Bearer <D session token>`; M3 asks D `GET /api/v1/auth/me` for identity and roles. Errors use `{"error": {"code", "message", "details"}}`.

| Endpoint | Transition | Who |
| --- | --- | --- |
| `POST /tickets` | T01 report | student, teacher, dispatcher, administrator (dispatcher/admin may set `requester_id`) |
| `GET /tickets`, `GET /tickets/{id}`, `GET /tickets/{id}/events` | read | requester sees own, technician sees assigned, dispatcher/admin see all |
| `POST /tickets/{id}/dispatch` | T02 / T03 | dispatcher, administrator |
| `POST /tickets/{id}/start` | T04 | assigned technician. Without `confirm_cancellations` + matching `conflict_token` it returns `409 CONFLICTS_REQUIRE_CONFIRMATION` listing affected bookings |
| `POST /tickets/{id}/complete` | T05 | assigned technician |
| `POST /tickets/{id}/accept`, `/reject` | T06, T08 | original requester only, before the deadline |
| `POST /tickets/{id}/cancel` | T09 / T10 | requester before repair starts; administrator any time (reason required) |
| `POST /tickets/{id}/rating`, `/followup` | rating, T11 | original requester |
| `POST /maintenance/sweep` | T07 auto-accept, escalation, overrun | administrator (or `M3_SWEEP_SECONDS` background loop) |

## Behaviour to know

- **State changes follow M1.** `start` does not mark `in_repair` until M1 confirms the restriction; `accept`/auto-accept/admin cancel do not close the ticket until M1 confirms the release. If M1 is down the room stays blocked and the call can be retried (M1 keys restrictions by ticket ID). A lost response is recovered by reading M1's status before sending again.
- **Locking.** Every action locks the ticket row, so simultaneous accept/auto-accept produce one outcome and one release.
- **Denials are audited** in `m3.ticket_events` (actor, transition, code). Notifications are written to `m3.notification_outbox`; delivery through D does not exist yet.
- **Time rules use `M3_*` settings**: `ACCEPTANCE_HOURS=48`, `DISPATCH_SLA_HOURS=4`, `START_SLA_HOURS=24`, `FOLLOWUP_DAYS=7`, `RATING_DAYS=7`. SLAs use calendar hours; service hours/holidays are not modelled.

## Run the checks

Needs PostgreSQL reachable at `127.0.0.1:55432` (from `docker compose up -d db` in `Project/`), a generated `Project/.env` with `POSTGRES_PASSWORD`, and Python 3.13 with uv:

```powershell
cd Project\m3-repairs
uv sync --locked
uv run ruff check .
uv run ruff format --check .
uv run pytest -q
```

The suite creates a disposable database and creates the `m3_owner`/`m3_app` roles if they do not exist. It never touches the `campus` database. If these roles already exist from a shared bootstrap, set `M3_OWNER_PASSWORD` and `M3_APP_PASSWORD` in `Project/.env`.

## Not done / needs other owners

- **Compose, bootstrap and `.env` integration.** `compose.yaml`, `d-shared/scripts/bootstrap.sh` and `init_local.py` (Herman's files) do not yet create the `m3_owner`/`m3_app` roles or an `m3` service, so M3 does not start with `docker compose up` yet.
- **D roles.** D seeds only `student`, `teacher`, `administrator`. M3 needs `technician` and `dispatcher` roles (with demo users `user-technician`, `user-dispatcher`); until then technician/dispatcher flows run only in tests.
- **M1 contract is a proposal.** Wire format follows `Notes/decisions/m1-availability-contract-proposal.md`. The M1 service credential, the shape of `CONFLICTS_CHANGED` and `GET` status bodies, and `ends_at: null` are assumptions. No test has run against a real M1.
- **M2 coordination is not implemented** (approved whole-room bookings are not listed or cancelled; no M2 interface exists).
- **Technician existence is not verified** at dispatch (D has no user lookup API).
- No HTML screens, no `contracts/m3-api.md`/OpenAPI export, no real-network cross-module tests, no CI workflow.

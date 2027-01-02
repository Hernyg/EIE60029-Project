# M3 repairs

Owner: Ayman. Task: EIE-53 (workflow), with integration rules in EIE-48.

Implements the repair ticket workflow from [Notes/meetings/m3-repair-workflow-draft.md](../../Notes/meetings/m3-repair-workflow-draft.md) (transitions `M3-W-T01`..`T11`) and the owner policies in [Notes/requirements/m3-repairs.md](../../Notes/requirements/m3-repairs.md). Policy values marked **[Proposed]** in the draft are settings (`M3_*`), not agreed policy.

## Layout

| Path | Purpose |
| --- | --- |
| `app/workflow.py` | Transitions, guards, audit events, notification outbox, sweep |
| `app/clients.py` | HTTP clients for D (identity, rooms) and M1 (restrictions). No other module's database or code is used |
| `app/classroom_client.py` | Optional authenticated M2 classroom coordination over HTTP |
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
| `POST /tickets/{id}/cancel` | T09 / T10 | requester before repair starts; administrator with a reason, subject to the ticket state and confirmed M2 outcome |
| `POST /tickets/{id}/rating`, `/followup` | rating, T11 | original requester |
| `POST /maintenance/sweep` | T07 auto-accept, escalation, overrun | administrator (or `M3_SWEEP_SECONDS` background loop) |

## Behaviour to know

- **State changes follow M1.** `start` does not mark `in_repair` until M1 confirms the restriction; `accept`/auto-accept/admin cancel do not close the ticket until M1 confirms the release. If M1 is down the room stays blocked and the call can be retried (M1 keys restrictions by ticket ID). A lost response is recovered by reading M1's status before sending again.
- **Locking.** Every action locks the ticket row, so simultaneous accept/auto-accept produce one outcome and one release.
- **Denials are audited** in `m3.ticket_events` (actor, transition, code). Notifications are written to `m3.notification_outbox`; delivery through D does not exist yet.
- **Time rules use `M3_*` settings**: `ACCEPTANCE_HOURS=48`, `DISPATCH_SLA_HOURS=4`, `START_SLA_HOURS=24`, `FOLLOWUP_DAYS=7`, `RATING_DAYS=7`. Ayman selected these draft defaults on 17 November 2026; all-team agreement is not claimed. SLAs use calendar hours; service hours/holidays are not modelled. Compose enables the sweep every 60 seconds, with failure logging and graceful worker shutdown. Direct service startup keeps it disabled unless `M3_SWEEP_SECONDS` is configured.

## Local Compose

Use the [shared setup](../README.md) from `Project/`. Rerun the initializer when upgrading an existing checkout. It adds missing M3 credentials without replacing D settings or resetting the PostgreSQL volume.

`provision-m3` creates the `campus_m3` database and configures the two M3 roles. `migrate-m3` applies migrations and seeds demo tickets as `m3_owner`. The API runs as `m3_app` on `127.0.0.1:8002` and calls D over the Compose network. The two module databases accept connections only from their respective module roles and the PostgreSQL administrator. The M3 port can be changed via `M3_PORT`.

Authenticate via [D's login API](../contracts/d-api.md) with the generated `D_SEED_PASSWORD`. `DEMO-DISPATCHER-001` can report and assign tickets. `DEMO-TECHNICIAN-001` can view tickets assigned to `user-technician`. The seeded assigned ticket is `rp-demo-2`. See the [cross-module smoke checks](../tests/README.md) for the D-to-M3 flow. Workflows that require room restrictions still need a running M1 service implementing the availability contract.

## Run the checks

The live classroom cancellation path requires `M3_M2_BASE_URL` and
`M3_M2_SERVICE_TOKEN`. Configure M2 with the same value as
`M2_M3_SERVICE_TOKEN`, a separate `M2_COORDINATION_SECRET`, and
`M2_M1_REPAIR_CANCEL_SUPPORTED=true` for the compatible M1 deployment.
Omit the M3 settings to use manual classroom coordination. See the
[M3 contract](../contracts/m3-api.md#classroom-conflicts-and-uncertain-starts)
for recovery and abort behavior.

Needs PostgreSQL reachable at `127.0.0.1:55432` (from `docker compose up -d db` in `Project/`, or the full stack), a generated `Project/.env` with `POSTGRES_PASSWORD`, and Python 3.13 with uv:

```powershell
cd Project\m3-repairs
uv sync --locked
uv run ruff check .
uv run ruff format --check .
uv run pytest -q
uv run python -m scripts.export_contract --check
```

The suite creates a disposable database and creates the `m3_owner`/`m3_app` roles if they do not exist. It never touches the `campus` database. Generate the M3 credentials in `Project/.env` before running the tests so the suite and Compose use matching credentials.

## Browser, contracts and integration

- Following the 20 November Linear review, M3 surfaces existing classroom restrictions and
  pauses repair start until their owner resolves them. It checks before and after applying
  its own protection, preserving protection during an approval race. The proposed M2
  cancellation contract is in `Project/contracts/m2-m3-repair-coordination-proposal.md`;
  no unapproved M2 endpoint is called. A password-change-required D session cannot use M3.
- Lost start recovery preserves the original start time/occupant instruction. Withdrawing
  an assigned ticket releases/fences only its own M3 restriction, including uncertain starts.
  Failure to release prevents a falsely successful cancellation.

- `/repairs` on D provides reporting/dispatch, assigned-technician start with explicit refreshed conflict confirmation, completion, requester acceptance/rejection, cancellation, rating, follow-up and ticket history. D forwards only allowed ticket routes using the session and CSRF guards. No browser bearer storage is used.
- [M3 contract](../contracts/m3-api.md) and [generated OpenAPI](../contracts/m3-openapi.json) document request/response shapes, timing, authorization and remaining dependencies.
- Real D→M3→M1 network and browser checks live in `Project/tests/`. The M3 GitHub Actions workflow runs real PostgreSQL business-rule/migration tests, contract checks and the live flows. Remote CI success requires a pushed commit; no remote pass is claimed for uncommitted work.

## Not done / needs other owners

- M1 integration is now exercised against the real service. Consumer approval and complete team integration acceptance remain review work.
- **Live M2 coordination is pending.** The draft EIE-48 HTTP client handles ticket-bound
  conflict pages, technician-authorized commands and service-only recovery reads. Its
  transport tests use HTTP doubles. Repair start and cancellation do not call it yet.
  Before wiring it in, agree the final contract and abort policy, persist the operation
  ID and confirmed scope before POST, and verify recovery against the live services.
- Dispatch resolves login numbers or internal IDs through D's protected technician directory; inactive/non-technician accounts are rejected. The browser lists technicians by login number. This shared API addition requires Herman's review.
- Notifications remain in the durable outbox and audit events remain local to M3; D delivery/ingestion interfaces are not available.
- Optional agent integration is gated on the team's core integration completion; cloud deployment is separate team work.

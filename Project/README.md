# Project

Application implementation belongs here. [D's login and HTML room catalogue](d-shared/README.md) now has a local PostgreSQL environment, migrations and automated tests. M3 implements the repair-ticket workflow. M1 implements an MVP of seat booking and the room-restriction interface M2/M3 call. M2 implements classroom applications and staged approvals; final cross-module acceptance and relevant owner reviews are pending. The release workflow and host configuration are described in the deployment runbook.

| Folder | Owner / purpose |
| --- | --- |
| [d-shared](d-shared/README.md) | Herman |
| [m1-reservations](m1-reservations/README.md) | Javid |
| [m2-classrooms](m2-classrooms/README.md) | Natalia |
| [m3-repairs](m3-repairs/README.md) | Ayman |
| [mini-program](mini-program/README.md) | Proposed shared frontend; platform and ownership need team review. No client implemented. |
| [business-agent](business-agent/README.md) | MCP tools for the conversational agent in assignment section 5. Calls public module APIs. Conversational-host and deployment acceptance are pending. |
| [contracts](contracts/README.md) | Canonical public API definitions, organized by producer when agreed. Producers and affected consumers review changes. No finalized contracts yet. |
| [tests](tests/README.md) | Cross-module integration and end-to-end tests use real network calls and synthetic data. Module-specific tests live inside D, M1, M2 and M3. |
| [deploy](deploy/README.md) | Delivery workflow, environment setup, and release and rollback procedures. |

Each backend contains `app/`, `migrations/`, `seeds/` and `tests/`. Keep tests with their module; split application files as implementation grows.

Start Docker Desktop, then run these commands from this directory:

```powershell
python .\d-shared\scripts\init_local.py
docker compose -f compose.yaml -f deploy/compose.m2.yaml build d m1 m2 m3
docker compose -f compose.yaml -f deploy/compose.m2.yaml up --no-build -d --wait d m1 m2 m3
docker compose -f compose.yaml -f deploy/compose.m2.yaml ps -a
```

The initializer creates private credentials in Project/.env. Compose runs all four modules and their migrations against separate PostgreSQL databases. Open D at [the local app](http://127.0.0.1:8000) for the browser experience. M1 listens on port 8001, M2 on 8003, and M3 on 8002. The test runbook describes the isolated stack and optional test capabilities.

See [D setup and checks](d-shared/README.md#quick-start), [M1 checks](m1-reservations/README.md#run-the-checks) and [M3 local setup](m3-repairs/README.md#local-compose). Each service owns its dependencies, migrations and tests.

See [Notes](../Notes/README.md) and [project rules](../AGENTS.md).

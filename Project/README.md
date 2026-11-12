# Project

Application implementation belongs here. [D's login and HTML room catalogue](d-shared/README.md) now has a local PostgreSQL environment, migrations and automated tests. M3 implements the repair-ticket workflow. M1 implements an MVP of seat booking and the room-restriction interface M2/M3 call. M2 remains a scaffold; architecture and public contracts still require the relevant owner reviews. Cloud deployment is not implemented.

| Folder | Owner / purpose |
| --- | --- |
| [d-shared](d-shared/README.md) | Herman |
| [m1-reservations](m1-reservations/README.md) | Javid |
| [m2-classrooms](m2-classrooms/README.md) | Natalia |
| [m3-repairs](m3-repairs/README.md) | Ayman |
| [mini-program](mini-program/README.md) | Proposed shared frontend; platform and ownership need team review. No client implemented. |
| [business-agent](business-agent/README.md) | Conversational agent required by assignment section 5 after core requirements. Use public module APIs; do not duplicate business rules or access module databases. Not implemented. |
| [contracts](contracts/README.md) | Canonical public API definitions, organized by producer when agreed. Producers and affected consumers review changes. No finalized contracts yet. |
| [tests](tests/README.md) | Cross-module integration and end-to-end tests use real network calls and synthetic data. Module-specific tests live inside D, M1, M2 and M3. No tests or runner exist yet. |
| [deploy](deploy/README.md) | Deployment configuration and rollback scripts. Future requirements: automatic test deployment, approved production releases, traceable tags and verified rollback. No deployment implemented. |

Each backend contains `app/`, `migrations/`, `seeds/` and `tests/`. Keep tests with their module; split application files as implementation grows.

Start Docker Desktop, then run these commands from this directory:

```powershell
python .\d-shared\scripts\init_local.py
docker compose up --build -d --wait
docker compose ps -a
```

The initializer generates local credentials or appends missing M1/M3 keys to an existing `.env`. Keep that file private. Compose runs one PostgreSQL server with separate D, M1 and M3 databases and credentials. D is available at [the local app](http://127.0.0.1:8000), M1 serves its API on [port 8001](http://127.0.0.1:8001/health/ready) and M3 on [port 8002](http://127.0.0.1:8002/health/ready). M3 calls M1 over the Compose network to block and release rooms. For D alone, append `d` to the Compose startup command.

See [D setup and checks](d-shared/README.md#quick-start), [M1 checks](m1-reservations/README.md#run-the-checks) and [M3 local setup](m3-repairs/README.md#local-compose). Each service owns its dependencies, migrations and tests.

See [Notes](../Notes/README.md) and [project rules](../AGENTS.md).

# Project

Application implementation belongs here. [D's login and HTML room catalogue](d-shared/README.md) now has a local PostgreSQL environment, migrations and automated tests. Other modules remain scaffolds; architecture and public contracts still require the relevant owner reviews. Cloud deployment is not implemented.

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

Start with the [verified D setup and checks](d-shared/README.md#quick-start). `compose.yaml` starts D, its migration/seed job and PostgreSQL. See `.env.example`; generate ignored local credentials with the documented script. Each future service owns its dependencies, migrations and tests.

See [Notes](../Notes/README.md) and [project rules](../AGENTS.md).

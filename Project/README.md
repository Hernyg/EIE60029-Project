# Project

Application implementation belongs here. The folder layout is implemented; architecture and tooling remain subject to team review. No runnable application, test runner or deployment exists yet.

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

Add `pyproject.toml`, `Dockerfile`, `compose.yaml` and `.env.example` with the runnable starter after versions and runtime choices are reviewed. Document verified setup/test commands here then.

See [Notes](../Notes/README.md) and [project rules](../AGENTS.md).

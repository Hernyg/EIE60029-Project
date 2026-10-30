# M2 classrooms

Owner: Natalia.

Classroom applications, approvals and timeouts; request availability changes through M1.

Structure only; architecture and tooling remain subject to team review. No application or test runner is implemented. Access other modules through public APIs only.

- `app/`: application code.
- `migrations/`: module-owned versioned schema changes.
- `seeds/`: idempotent synthetic/reference data, separate from migrations.
- `tests/`: module behavior and database/API tests.

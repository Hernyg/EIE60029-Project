# M2 verification

From `Project/m2-classrooms` with Python 3.13 and uv:

```sh
uv sync --python 3.13
uv run ruff check .
uv run pytest -q
node --test tests/room-picker.test.mjs
```

The default Python run includes the existing application-service tests. To include the
FastAPI and PostgreSQL workflow checks, use a disposable M2 database. Those tests truncate
the M2 tables during setup, so point them at a separate test database before running:

```sh
export M2_TEST_DATABASE_URL='postgresql+psycopg://m2:m2-local@127.0.0.1:55433/m2'
M2_DATABASE_URL="$M2_TEST_DATABASE_URL" uv run alembic upgrade head
M2_DATABASE_URL="$M2_TEST_DATABASE_URL" uv run alembic check
uv run pytest -q
```

The workflow tests use real PostgreSQL with HTTP test doubles for D and M1, including
lost responses and retries, expiry, rejection, two-stage approval and authorization failures.
The repair coordination checks also require revision 0003 and use an injected test-only
authorization verifier. They verify durable pending recovery and source-specific release;
they do not establish the unresolved D/M3 service authentication contract.

The optional live contract check sends real HTTP requests to seeded D and M1 instances.
Use isolated instances containing only synthetic data. The test creates a real seat booking,
M2 application, and temporary repair restriction in those instances. Alongside
`M2_TEST_DATABASE_URL`, export:

- `M2_TEST_D_URL` and `M2_TEST_M1_URL` with the producer base URLs.
- `M2_TEST_D_SEED_PASSWORD` with the disposable D seed password.
- `M2_TEST_M1_TOKEN` with M1's M2 service token and `M2_TEST_M3_TOKEN` with M1's
  M3 service token. The latter simulates a repair restriction through M1's public API.

Then run `uv run pytest -q tests/test_live_services.py`. This verifies actual D session and
catalogue responses, M1 conflicts with an existing seat booking, final room restriction,
and release while M3 protection remains active. The second live check uses the real repair
verifier: a test-only M3 service secret plus the seeded technician's live D session. Without `M3_REPAIR`
protection, M2 refuses the cancellation and its M1 record stays active. Afterwards, it releases only the
M2 record with `M2_REPAIR_CANCELLED` while the M3 record stays active. It needs M1 at or after
`f59fbb4`. The test-only policy grants access to
specific synthetic D user and room IDs. D policy publication and M3's classroom
cancellation workflow require their own acceptance checks once those contracts exist.

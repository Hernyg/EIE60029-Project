# tests

Cross-module integration tests use real network calls and synthetic data. Module-specific tests live inside D, M1, M2 and M3.

Start the local stack from `Project/` with `docker compose up --build -d --wait`, then run from `Project/d-shared/`. The following command works in PowerShell, bash and zsh:

```powershell
uv run --locked pytest -q ../tests/test_d_m3.py ../tests/test_repairs_ui.py ../tests/test_m3_m1.py ../tests/test_m3_classroom_coordination.py
uv run --locked pytest -q ../tests/test_d_m1.py ../tests/test_d_m3.py ../tests/test_m3_m1.py
```

The checks use the ports and synthetic credentials from `Project/.env`. They create a synthetic ticket and verify dispatcher and technician access over HTTP and database isolation for the runtime roles. `test_m3_m1.py` books a seat in M1, starts a repair in M3 (M3 calls M1 over the network, cancelling the booking and blocking the room), then accepts the repair and checks that M1 reopens the room.

## Verify without changing an active demo

From `Project/`, use a separate Compose project and ports. This creates an independent
database volume; never reset or migrate a teammate's live demo for test convenience.

```powershell
$env:D_PORT='18000'; $env:M1_PORT='18001'; $env:M3_PORT='18002'; $env:POSTGRES_PORT='15432'
docker compose -p campus-verification up --build -d --wait
```

On macOS/Linux, use bash/zsh exports instead (also from `Project/`):

```bash
export D_PORT=18000
export M1_PORT=18001
export M3_PORT=18002
export POSTGRES_PORT=15432
docker compose -p campus-verification up --build -d --wait
```

Run the commands above from `Project/d-shared/` with the same port variables. The integration
tests honor those port overrides. For module-local database tests also set
`$env:TEST_DB_PORT='15432'`; those tests create disposable databases of their own.
Afterwards stop only the verification stack with `docker compose -p campus-verification down`.

In bash/zsh, the equivalent integration test and module-test port setup is:

```bash
# From Project/d-shared/, in the same shell as the exports above:
uv run --locked pytest -q \
  ../tests/test_d_m3.py \
  ../tests/test_repairs_ui.py \
  ../tests/test_m3_m1.py \
  ../tests/test_m3_classroom_coordination.py

# Before running a module's database tests from its own directory:
export TEST_DB_PORT=15432

# From Project/, when finished:
docker compose -p campus-verification down
```

Follow [D's setup guide](../d-shared/README.md) for dependencies and browser installation.
The syntax above is provided for cross-platform reproducibility; the recorded runtime
verification was performed on Windows, not on a native macOS/Linux host.

The classroom test creates an `M2_APPROVAL` source through M1's authenticated public API,
verifies M3's browser warning and source-ownership denial, and resolves that source using
its own credential before retrying repair start. It proves real M1/M3 behavior, not M2's
still-unimplemented application/cancellation workflow. It registers cleanup for its sources.
`test_d_m1.py` logs in through the HTML cookie flow and books, retries (same `Idempotency-Key`) and cancels a seat via D's `/api/v1/reservations` relay, checking that M1 is reached only through D.

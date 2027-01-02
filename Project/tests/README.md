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
its own credential before retrying repair start. It registers cleanup for its sources.
`test_d_m1.py` logs in through the HTML cookie flow and books, retries (same `Idempotency-Key`) and cancels a seat via D's `/api/v1/reservations` relay, checking that M1 is reached only through D.

## M2 classroom approval write-back

`test_m2_m1.py` uses real D, M1 and M2 HTTP services with a fresh synthetic
database. It exercises both D-scoped approval stages for room 201. It checks
that rejection and first-stage approval leave the seats available, final
approval blocks every seat with the M2 approval-attempt ID, and withdrawal
removes only that restriction when a repair source overlaps.

Start D and M1 from `Project/` in an isolated project. The example uses
PowerShell and runs M2 as a local process, with a dedicated database in the
disposable Compose PostgreSQL instance.

```powershell
$env:D_PORT='18400'; $env:M1_PORT='18401'; $env:M2_PORT='18403'; $env:POSTGRES_PORT='15484'
python d-shared/scripts/init_local.py
docker compose -p eie-m2-writeback up --build -d --wait d m1
docker compose -p eie-m2-writeback exec -T db createdb -U postgres campus_m2

$settings = Get-Content .env | ConvertFrom-StringData
$env:M2_DATABASE_URL = "postgresql+psycopg://postgres:$($settings.POSTGRES_PASSWORD)@127.0.0.1:15484/campus_m2"
$env:M2_D_BASE_URL='http://127.0.0.1:18400'
$env:M2_M1_BASE_URL='http://127.0.0.1:18401'
$env:M2_D_SERVICE_TOKEN=$settings.M2_D_SERVICE_TOKEN
$env:M2_M1_SERVICE_TOKEN=$settings.M2_M1_SERVICE_TOKEN
Set-Location m2-classrooms
uv run --python 3.13 alembic upgrade head
uv run --python 3.13 uvicorn app.main:create_app --factory --host 127.0.0.1 --port 18403
```

Run the test from `Project/d-shared/` in a second terminal.

```powershell
$env:D_PORT='18400'; $env:M1_PORT='18401'; $env:M2_PORT='18403'
uv run --locked pytest -q ../tests/test_m2_m1.py
```

Stop M2 with Ctrl+C. From `Project/`, stop and remove the disposable verification
stack and database volume with `docker compose -p eie-m2-writeback down --volumes`.
Use that command only for the verification project named above with the same
port settings used at startup.

The overlap case writes a synthetic repair restriction through M1's authenticated
interface. M3's actual repair lifecycle is covered separately by `test_m3_m1.py`.

For the additional M2 repair-cancellation producer check, add distinct generated
verification-only values before starting M2. The test reads the service token from
`Project/.env`; add the same value as `M2_M3_SERVICE_TOKEN` there. Keep it private.

```powershell
$env:M2_M3_SERVICE_TOKEN = [Guid]::NewGuid().ToString('N') + [Guid]::NewGuid().ToString('N')
$env:M2_COORDINATION_SECRET = [Guid]::NewGuid().ToString('N') + [Guid]::NewGuid().ToString('N')
$env:M2_M1_REPAIR_CANCEL_SUPPORTED = 'true'
Add-Content .env "M2_M3_SERVICE_TOKEN=$env:M2_M3_SERVICE_TOKEN"
```

Run this once from the dedicated verification checkout's `Project/` directory,
before changing to `m2-classrooms/`. The flag enables the cancellation contract
for the disposable M1 deployment that supports `M2_REPAIR_CANCELLED`.

To verify the classroom applicant and approver pages, run D and M2 on the same
isolated network and set D's `D_M2_BASE_URL` to that M2 service. Once both health checks
pass, run `uv run --locked pytest -q ../tests/test_classroom_applicant_ui.py`
from `Project/d-shared/` with the D port override used by the test stack.

# tests

Cross-module integration tests use real network calls and synthetic data. Module-specific tests live inside D, M1, M2 and M3.

Start the local stack from `Project/` with `docker compose up --build -d --wait`, then run from `Project/d-shared/`:

```powershell
uv run --locked pytest -q ../tests/test_d_m1.py ../tests/test_d_m3.py ../tests/test_m3_m1.py
```

The checks use the ports and synthetic credentials from `Project/.env`. They create a synthetic ticket and verify dispatcher and technician access over HTTP and database isolation for the runtime roles. `test_m3_m1.py` books a seat in M1, starts a repair in M3 (M3 calls M1 over the network, cancelling the booking and blocking the room), then accepts the repair and checks that M1 reopens the room.

`test_d_m1.py` logs in through the HTML cookie flow and books, retries (same `Idempotency-Key`) and cancels a seat via D's `/api/v1/reservations` relay, checking that M1 is reached only through D.

# tests

Cross-module integration tests use real network calls and synthetic data. Module-specific tests live inside D, M1, M2 and M3.

Start the local stack from `Project/` with `docker compose up --build -d --wait`, then run from `Project/d-shared/`:

```powershell
uv run --locked pytest -q ../tests/test_d_m3.py
```

The checks use the ports and synthetic credentials from `Project/.env`. They create a synthetic ticket and verify dispatcher and technician access over HTTP and database isolation for both runtime roles.

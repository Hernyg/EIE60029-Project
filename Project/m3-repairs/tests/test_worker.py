"""Exercise scheduled processing through application lifespan and the real database."""

import threading
from concurrent.futures import ThreadPoolExecutor

import httpx
from fakes import router
from fastapi.testclient import TestClient

from app.main import create_app


def test_worker_retries_after_failure_and_stops_before_engine_disposal(
    flow, clock, settings, d, m1, caplog
):
    ticket = flow.pending()
    clock.advance(hours=48)
    settings.sweep_seconds = 1
    http = httpx.Client(transport=router(d, m1))
    app = create_app(settings=settings, clock=clock, http=http)
    sweep = app.state.repairs.sweep
    processed = threading.Event()
    calls = []

    def interrupted_sweep():
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("synthetic worker failure")
        result = sweep()
        if result["auto_accepted"]:
            processed.set()

    app.state.repairs.sweep = interrupted_sweep
    before = set(threading.enumerate())
    with TestClient(app):
        assert processed.wait(8), "worker never accepted the overdue repair"
        assert flow.get(ticket)["closure_reason"] == "auto_accepted"
        workers = set(threading.enumerate()) - before
    assert "M3 maintenance sweep failed" in caplog.text
    assert not any(worker.is_alive() for worker in workers)
    http.close()


def test_concurrent_sweeps_auto_accept_once(flow, clock, repairs, m1):
    ticket = flow.pending()
    clock.advance(hours=48)
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lambda _: repairs.sweep(), range(2)))
    assert sum(result["auto_accepted"] for result in results) == 1
    assert flow.get(ticket)["status"] == "closed"
    assert len([call for call in m1.calls if call[0] == "DELETE"]) == 1

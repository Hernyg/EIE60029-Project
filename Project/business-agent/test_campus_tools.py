import json
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from mcp.server.fastmcp.exceptions import ToolError

from campus_tools import create_server

SHANGHAI = timezone(timedelta(hours=8))
START = datetime(2030, 1, 2, 10, tzinfo=SHANGHAI)
END = datetime(2030, 1, 2, 11, tzinfo=SHANGHAI)
ORIGINS = {"M1": "http://m1.test", "M2": "http://m2.test", "M3": "http://m3.test"}


@pytest.fixture
def rig():
    requests = []
    clock = [0.0]

    def respond(request):
        requests.append(request)
        if request.url.path.endswith("/unavailable"):
            return httpx.Response(503, json={"error": {"code": "UNAVAILABLE"}})
        return httpx.Response(200, json={"status": "ok"})

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        yield (
            create_server(ORIGINS, "synthetic-token", client, lambda: clock[0]),
            requests,
            clock,
        )


@pytest.mark.parametrize(
    ("name", "params", "url"),
    [
        (
            "find_seats",
            {"starts_at": START, "ends_at": END, "outlet_type": "fixed"},
            "m1.test/api/v1/availability",
        ),
        ("booking_history", {}, "m1.test/api/v1/bookings"),
        (
            "classroom_status",
            {"application_id": "a-1"},
            "m2.test/api/v1/applications/a-1",
        ),
        ("repair_status", {"ticket_id": "t-1"}, "m3.test/api/v1/tickets/t-1"),
    ],
)
def test_read_tools_call_public_apis(rig, name, params, url):
    server, requests, _ = rig
    tool = server._tool_manager.get_tool(name)
    assert tool.fn(**params) == {"status": "ok"}
    [request] = requests
    assert request.method == "GET"
    assert str(request.url).split("?")[0] == f"http://{url}"
    assert request.headers["Authorization"] == "Bearer synthetic-token"
    if name == "find_seats":
        assert request.url.params["outlet_type"] == "fixed"
        assert request.url.params["starts_at"] == START.isoformat()


@pytest.mark.parametrize(
    ("name", "params", "url", "expected"),
    [
        (
            "prepare_booking",
            {"seat_id": "s-1", "starts_at": START, "ends_at": END},
            "m1.test/api/v1/bookings",
            {"seat_id": "s-1"},
        ),
        (
            "prepare_classroom_application",
            {
                "room_id": "r-1",
                "starts_at": START,
                "ends_at": END,
                "purpose": "Seminar",
            },
            "m2.test/api/v1/applications",
            {"purpose": "Seminar"},
        ),
        (
            "prepare_classroom_withdrawal",
            {"application_id": "a-1", "expected_version": 2},
            "m2.test/api/v1/applications/a-1/withdraw",
            {"expected_version": 2},
        ),
        (
            "prepare_repair_report",
            {"room_id": "r-1", "description": "Broken desk"},
            "m3.test/api/v1/tickets",
            {"description": "Broken desk"},
        ),
        (
            "prepare_repair_cancellation",
            {"ticket_id": "t-1", "reason": "Already repaired"},
            "m3.test/api/v1/tickets/t-1/cancel",
            {"reason": "Already repaired"},
        ),
    ],
)
def test_writes_need_confirmation_and_are_bound_to_prepared_action(
    rig, name, params, url, expected
):
    server, requests, _ = rig
    prepare = server._tool_manager.get_tool(name).fn
    confirm = server._tool_manager.get_tool("confirm_action").fn
    pending = prepare(**params)
    assert requests == []
    token = pending["confirmation_id"]
    assert confirm(token) == {"status": "ok"}
    [request] = requests
    assert request.method == "POST"
    assert str(request.url) == f"http://{url}"
    assert expected.items() <= json.loads(request.content).items()
    if name == "prepare_booking":
        assert request.headers["Idempotency-Key"] == token
    with pytest.raises(ToolError, match="expired or unknown"):
        confirm(token)
    assert len(requests) == 1


def test_clarification_and_expiry_never_send_a_write(rig):
    server, requests, clock = rig
    prepare = server._tool_manager.get_tool("prepare_classroom_application").fn
    confirm = server._tool_manager.get_tool("confirm_action").fn
    result = prepare()
    assert result["missing"] == ["room_id", "starts_at", "ends_at", "purpose"]
    assert "ask" in result["instruction"].lower()
    pending = prepare("r-1", START, END, "Seminar")
    clock[0] = 301
    with pytest.raises(ToolError, match="expired or unknown"):
        confirm(pending["confirmation_id"])
    assert requests == []


def test_rejects_naive_times_and_does_not_expose_upstream_body(rig):
    server, requests, _ = rig
    find = server._tool_manager.get_tool("find_seats").fn
    status = server._tool_manager.get_tool("repair_status").fn
    with pytest.raises(ToolError, match="time zone"):
        find(START.replace(tzinfo=None), END)
    assert requests == []
    with pytest.raises(ToolError, match="M3 returned HTTP 503"):
        status("unavailable")


def test_declined_action_cannot_be_confirmed_later(rig):
    server, requests, _ = rig
    tool = server._tool_manager.get_tool
    pending = tool("prepare_classroom_application").fn("r-1", START, END, "Seminar")
    key = pending["confirmation_id"]
    assert tool("decline_action").fn(key) == {"discarded": True}
    assert tool("decline_action").fn(key) == {"discarded": False}
    with pytest.raises(ToolError, match="expired or unknown"):
        tool("confirm_action").fn(key)
    assert requests == []

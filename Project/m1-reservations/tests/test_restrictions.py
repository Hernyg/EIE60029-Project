"""Availability contract examples C1-C12 (Notes/decisions/m1-availability-contract-proposal.md).

C11 (simultaneous booking and restriction) is in test_concurrency.py. Request bodies match what
M3's AvailabilityClient sends (Project/m3-repairs/app/clients.py).
"""

from conftest import at, error_code, service
from sqlalchemy import text

ROOM = "room-demo-101"
SEATS = ["seat-demo-101-01", "seat-demo-101-02", "seat-demo-101-03"]


def m2_body(starts, ends, mode="reject"):
    return {
        "room_id": ROOM,
        "starts_at": starts.isoformat(),
        "ends_at": ends.isoformat(),
        "on_booking_conflict": mode,
    }


def m3_body(starts, token, occupants="remain", reason="Ticket rp-0007: ceiling leak"):
    return {
        "room_id": ROOM,
        "starts_at": starts.isoformat(),
        "ends_at": None,
        "on_booking_conflict": "cancel",
        "checked_in_occupants": occupants,
        "conflict_token": token,
        "reason": reason,
    }


def restrictions(owner):
    with owner.connect() as conn:
        rows = conn.execute(text("SELECT * FROM m1.restrictions ORDER BY 1, 2")).mappings()
        return [dict(r) for r in rows]


def booking(owner, booking_id):
    with owner.connect() as conn:
        return dict(
            conn.execute(text("SELECT * FROM m1.bookings WHERE id = :id"), {"id": booking_id})
            .mappings()
            .one()
        )


def check_in(owner, booking_id):
    """Test setup only: check-in (M1-R05) has no endpoint yet, so set the state directly."""
    with owner.begin() as conn:
        conn.execute(
            text("UPDATE m1.bookings SET status = 'checked_in' WHERE id = :id"), {"id": booking_id}
        )


def test_c1_approval_blocks_all_seats(api):
    body = api.restrict("M2_APPROVAL", "app-0042", m2_body(at(3, 18), at(3, 20)), 201).json()
    assert body["status"] == "active" and body["cancelled_bookings"] == []
    seats = api.availability("student", ROOM, at(3, 18, 30), at(3, 19, 30))
    reason = {"source": "M2_APPROVAL", "record_id": "app-0042"}
    assert all(not s["reservable"] and reason in s["reasons"] for s in seats.values())
    response = api.book("student", SEATS[0], at(3, 18), at(3, 19), 409)
    assert error_code(response) == "SEAT_RESTRICTED"
    assert response.json()["error"]["details"]["reasons"] == [reason]


def test_c2_identical_retry_is_safe(api, owner):
    first = api.restrict("M2_APPROVAL", "app-0042", m2_body(at(3, 18), at(3, 20)), 201).json()
    again = api.restrict("M2_APPROVAL", "app-0042", m2_body(at(3, 18), at(3, 20)), 200).json()
    assert again["created_at"] == first["created_at"]
    assert len(restrictions(owner)) == 1
    # Same instant written in UTC is the same request.
    utc = m2_body(at(3, 18).astimezone(tz=None), at(3, 20))
    api.restrict("M2_APPROVAL", "app-0042", utc, 200)
    changed = api.restrict("M2_APPROVAL", "app-0042", m2_body(at(3, 18), at(3, 21)), 409)
    assert error_code(changed) == "IDEMPOTENCY_MISMATCH"


def test_c3_reject_leaves_everything_unchanged(api, client, owner):
    held = api.book("student", SEATS[0], at(3, 18), at(3, 19), 201).json()
    response = api.restrict("M2_APPROVAL", "app-0043", m2_body(at(3, 18), at(3, 20)), 409)
    assert error_code(response) == "BOOKING_CONFLICT"
    listed = response.json()["error"]["details"]["bookings"]
    assert [b["booking_id"] for b in listed] == [held["id"]]
    assert "user_id" not in listed[0] and listed[0]["holder_role"] == "student"
    assert restrictions(owner) == []
    assert booking(owner, held["id"])["status"] == "upcoming"
    status = client.get("/api/v1/restrictions/M2_APPROVAL/app-0043", headers=service("M2_APPROVAL"))
    assert status.status_code == 404 and error_code(status) == "RESTRICTION_NOT_FOUND"


def test_c4_release_is_idempotent_and_reopens(api):
    api.restrict("M2_APPROVAL", "app-0042", m2_body(at(3, 18), at(3, 20)), 201)
    api.release("M2_APPROVAL", "app-0042", "M2_TIMEOUT")
    api.release("M2_APPROVAL", "app-0042", "M2_TIMEOUT")
    seats = api.availability("student", ROOM, at(3, 18), at(3, 20))
    assert all(seats[s]["reservable"] for s in SEATS)
    api.book("student", SEATS[0], at(3, 18), at(3, 19), 201)


def test_c5_release_before_create_wins(api, owner):
    api.release("M2_APPROVAL", "app-0044", "M2_TIMEOUT")
    response = api.restrict("M2_APPROVAL", "app-0044", m2_body(at(3, 18), at(3, 20)), 409)
    assert error_code(response) == "ALREADY_RELEASED"
    assert [r["status"] for r in restrictions(owner)] == ["released"]
    api.book("student", SEATS[0], at(3, 18), at(3, 19), 201)


def test_c6_repair_cancels_upcoming_and_keeps_checked_in(api, owner, clock):
    running = api.book("student", SEATS[0], at(3, 9), at(3, 11), 201).json()["id"]
    later = api.book("student2", SEATS[1], at(3, 14), at(3, 15), 201).json()["id"]
    check_in(owner, running)
    clock.set(at(3, 10))

    preview = api.preview(ROOM, at(3, 10))
    assert {b["booking_id"] for b in preview["bookings"]} == {running, later}
    created = api.restrict(
        "M3_REPAIR", "rp-0007", m3_body(at(3, 10), preview["conflict_token"]), 201
    )
    body = created.json()
    assert body["ends_at"] is None and body["notifications"] == "queued"
    assert [(b["booking_id"], b["action"]) for b in body["cancelled_bookings"]] == [
        (later, "cancelled")
    ]

    cancelled = booking(owner, later)
    assert cancelled["status"] == "cancelled" and cancelled["cancel_reason"] == "restriction"
    assert (
        cancelled["cancelled_by_source_module"],
        cancelled["cancelled_by_source_record_id"],
    ) == (
        "M3_REPAIR",
        "rp-0007",
    )
    assert booking(owner, running)["status"] == "checked_in"
    with owner.connect() as conn:
        outbox = conn.execute(
            text("SELECT booking_id, recipient_user_id FROM m1.notification_outbox")
        ).all()
    assert outbox == [(later, "user-student2")]
    response = api.book("student2", SEATS[2], at(3, 16), at(3, 17), 409)
    assert error_code(response) == "SEAT_RESTRICTED"


def test_c6_variant_end_checked_in_occupants(api, owner, clock):
    running = api.book("student", SEATS[0], at(3, 9), at(3, 11), 201).json()["id"]
    check_in(owner, running)
    clock.set(at(3, 10))
    token = api.preview(ROOM, at(3, 10))["conflict_token"]
    body = api.restrict(
        "M3_REPAIR", "rp-0007", m3_body(at(3, 10), token, occupants="end"), 201
    ).json()
    assert body["cancelled_bookings"][0]["action"] == "ended"
    ended = booking(owner, running)
    assert ended["status"] == "completed" and ended["ended_at"] == at(3, 10)


def test_c7_stale_token_changes_nothing(api, owner, clock):
    clock.set(at(3, 10))
    stale = api.preview(ROOM, at(3, 10))["conflict_token"]
    fresh = api.book("student", SEATS[0], at(3, 14), at(3, 15), 201).json()["id"]
    response = api.restrict("M3_REPAIR", "rp-0007", m3_body(at(3, 10), stale), 409)
    assert error_code(response) == "CONFLICTS_CHANGED"
    details = response.json()["error"]["details"]
    assert [b["booking_id"] for b in details["bookings"]] == [fresh]
    assert details["conflict_token"] != stale
    assert booking(owner, fresh)["status"] == "upcoming" and restrictions(owner) == []
    # The technician confirms the fresh list; now it goes through.
    api.restrict("M3_REPAIR", "rp-0007", m3_body(at(3, 10), details["conflict_token"]), 201)


def test_c8_release_keeps_other_restrictions(api, clock):
    clock.set(at(3, 10))
    api.restrict("M2_APPROVAL", "app-0042", m2_body(at(3, 18), at(3, 20)), 201)
    token = api.preview(ROOM, at(3, 10))["conflict_token"]
    api.restrict("M3_REPAIR", "rp-0007", m3_body(at(3, 10), token), 201)
    api.release("M3_REPAIR", "rp-0007", "M3_ACCEPTED")
    assert api.availability("student", ROOM, at(3, 16), at(3, 17))[SEATS[0]]["reservable"]
    evening = api.availability("student", ROOM, at(3, 18, 30), at(3, 19, 30))[SEATS[0]]
    assert evening["reasons"] == [{"source": "M2_APPROVAL", "record_id": "app-0042"}]


def test_c9_no_classroom_approval_during_repair(api, owner, clock):
    clock.set(at(3, 10))
    api.restrict(
        "M3_REPAIR",
        "rp-0007",
        m3_body(at(3, 10), api.preview(ROOM, at(3, 10))["conflict_token"]),
        201,
    )
    response = api.restrict("M2_APPROVAL", "app-0045", m2_body(at(3, 16), at(3, 17)), 409)
    assert error_code(response) == "ROOM_UNDER_REPAIR"
    assert len(restrictions(owner)) == 1


def test_two_classroom_approvals_cannot_overlap(api):
    api.restrict("M2_APPROVAL", "app-0042", m2_body(at(3, 18), at(3, 20)), 201)
    response = api.restrict("M2_APPROVAL", "app-0050", m2_body(at(3, 19), at(3, 21)), 409)
    assert error_code(response) == "ROOM_ALREADY_RESERVED"
    api.restrict("M2_APPROVAL", "app-0051", m2_body(at(3, 20), at(3, 21)), 201)  # half-open


def test_c10_room_reopens_only_after_every_repair(api, clock):
    clock.set(at(3, 10))
    token = api.preview(ROOM, at(3, 10))["conflict_token"]
    api.restrict("M3_REPAIR", "rp-0007", m3_body(at(3, 10), token), 201)
    api.restrict("M3_REPAIR", "rp-0008", m3_body(at(3, 10), token, reason="Ticket rp-0008"), 201)
    api.release("M3_REPAIR", "rp-0007", "M3_ACCEPTED")
    seat = api.availability("student", ROOM, at(3, 16), at(3, 17))[SEATS[0]]
    assert seat["reasons"] == [{"source": "M3_REPAIR", "record_id": "rp-0008"}]
    api.release("M3_REPAIR", "rp-0008", "M3_ACCEPTED")
    assert api.availability("student", ROOM, at(3, 16), at(3, 17))[SEATS[0]]["reservable"]


def test_c12_sources_are_bound_to_their_service(api, client, owner):
    # The M3 credential must not write an M2 record.
    response = client.put(
        "/api/v1/restrictions/M2_APPROVAL/app-0046",
        headers={"Authorization": service("M3_REPAIR")["Authorization"], "X-Acting-User": "u"},
        json=m2_body(at(3, 18), at(3, 20)),
    )
    assert response.status_code == 403 and error_code(response) == "SOURCE_NOT_PERMITTED"
    unauthenticated = client.put(
        "/api/v1/restrictions/M3_REPAIR/rp-1",
        headers={"X-Acting-User": "u"},
        json=m2_body(at(3, 18), at(3, 20)),
    )
    assert unauthenticated.status_code == 401
    student = client.get(
        f"/api/v1/rooms/{ROOM}/conflicts",
        params={"starts_at": at(3, 10).isoformat()},
        headers={"Authorization": "Bearer tok-student"},
    )
    assert student.status_code == 401  # a user session is not a service credential
    assert restrictions(owner) == []


def test_request_validation(api, client):
    no_end = {**m2_body(at(3, 18), at(3, 20)), "ends_at": None}
    assert error_code(api.restrict("M2_APPROVAL", "app-1", no_end, 400)) == "VALIDATION_ERROR"
    inverted = m2_body(at(3, 20), at(3, 18))
    assert error_code(api.restrict("M2_APPROVAL", "app-2", inverted, 400)) == "VALIDATION_ERROR"
    unknown = {**m2_body(at(3, 18), at(3, 20)), "room_id": "room-unknown"}
    assert error_code(api.restrict("M2_APPROVAL", "app-3", unknown, 404)) == "ROOM_NOT_FOUND"
    no_token = {**m3_body(at(3, 10), None)}
    assert error_code(api.restrict("M3_REPAIR", "rp-1", no_token, 400)) == "VALIDATION_ERROR"
    wrong_reason = api.release("M2_APPROVAL", "app-4", "M3_ACCEPTED", expect=400)
    assert error_code(wrong_reason) == "VALIDATION_ERROR"
    missing_actor = client.delete(
        "/api/v1/restrictions/M3_REPAIR/rp-2",
        headers={"Authorization": service("M3_REPAIR")["Authorization"]},
    )
    assert missing_actor.status_code == 422


def test_repair_cancellation_of_a_classroom_approval_keeps_the_room_protected(api, client, clock):
    """EIE-48 M2-M3 coordination: M3 protects the room first, then M2 cancels its approved
    classroom booking and releases its own record with a dedicated reason."""
    clock.set(at(3, 10))
    attempt = "app-0060-v1"  # one immutable record ID per M2 approval attempt
    api.restrict("M2_APPROVAL", attempt, m2_body(at(3, 18), at(3, 20)), 201)
    token = api.preview(ROOM, at(3, 10))["conflict_token"]
    api.restrict("M3_REPAIR", "rp-0009", m3_body(at(3, 10), token), 201)

    api.release("M2_APPROVAL", attempt, "M2_REPAIR_CANCELLED")

    status = client.get(
        f"/api/v1/restrictions/M2_APPROVAL/{attempt}", headers=service("M2_APPROVAL")
    )
    assert status.json()["status"] == "released"
    assert status.json()["release_reason"] == "M2_REPAIR_CANCELLED"
    evening = api.availability("student", ROOM, at(3, 18, 30), at(3, 19, 30))[SEATS[0]]
    assert evening["reasons"] == [{"source": "M3_REPAIR", "record_id": "rp-0009"}]
    # The released attempt ID can never come back; a later approval uses a new attempt ID.
    again = api.restrict("M2_APPROVAL", attempt, m2_body(at(4, 18), at(4, 20)), 409)
    assert error_code(again) == "ALREADY_RELEASED"
    api.release("M3_REPAIR", "rp-0009", "M3_ACCEPTED")
    api.restrict("M2_APPROVAL", "app-0060-v2", m2_body(at(4, 18), at(4, 20)), 201)


def test_status_supports_m3_recovery(api, client, clock):
    clock.set(at(3, 10))
    token = api.preview(ROOM, at(3, 10))["conflict_token"]
    api.restrict("M3_REPAIR", "rp-0007", m3_body(at(3, 10), token), 201)
    status = client.get("/api/v1/restrictions/M3_REPAIR/rp-0007", headers=service("M3_REPAIR"))
    assert status.status_code == 200
    assert status.json()["status"] == "active" and status.json()["cancelled_bookings"] == []
    api.release("M3_REPAIR", "rp-0007", "M3_ACCEPTED")
    status = client.get("/api/v1/restrictions/M3_REPAIR/rp-0007", headers=service("M3_REPAIR"))
    assert (
        status.json()["status"] == "released" and status.json()["release_reason"] == "M3_ACCEPTED"
    )

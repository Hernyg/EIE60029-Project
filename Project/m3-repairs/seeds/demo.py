"""Idempotent synthetic tickets for demonstrations. Re-running never changes existing rows.

Only states that need no M1 restriction are seeded (submitted, assigned, closed): an in_repair or
pending_acceptance ticket without a matching M1 restriction would contradict the invariant that
those states block the room. User and room IDs match D's synthetic catalogue; `user-technician`
and `user-dispatcher` do not exist in D yet (D must add the roles).
"""

from datetime import UTC, datetime, timedelta

from sqlalchemy import create_engine, text

from app.settings import Settings

TICKETS = [
    {
        "id": "rp-demo-1",
        "requester_id": "user-student",
        "room_id": "room-demo-101",
        "description": "Ceiling light flickers above seats 5-8",
        "severity": "normal",
        "status": "submitted",
        "age_hours": 1,
    },
    {
        "id": "rp-demo-2",
        "requester_id": "user-teacher",
        "room_id": "room-demo-201",
        "description": "Projector will not power on",
        "severity": "normal",
        "status": "assigned",
        "technician_id": "user-technician",
        "age_hours": 5,
    },
    {
        "id": "rp-demo-3",
        "requester_id": "user-student",
        "room_id": "room-demo-301",
        "description": "Loose power socket near the window",
        "severity": "safety_hazard",
        "status": "closed",
        "technician_id": "user-technician",
        "age_hours": 72,
        "closure_reason": "accepted",
        "rating": 5,
    },
]


def seed(engine, now=None):
    now = now or datetime.now(UTC)
    with engine.begin() as connection:
        for ticket in TICKETS:
            created = now - timedelta(hours=ticket["age_hours"])
            closed = ticket["status"] == "closed"
            connection.execute(
                text("""INSERT INTO m3.tickets
                  (id, requester_id, room_id, description, severity, status, technician_id,
                   created_at, assigned_at, started_at, completed_at, completion_note, closed_at,
                   closure_reason, rating, rated_at)
                  VALUES (:id, :requester_id, :room_id, :description, :severity, :status,
                          :technician_id, :created, :assigned, :started, :completed, :note,
                          :closed_at, :closure_reason, :rating, :rated)
                  ON CONFLICT DO NOTHING"""),
                {
                    "id": ticket["id"],
                    "requester_id": ticket["requester_id"],
                    "room_id": ticket["room_id"],
                    "description": ticket["description"],
                    "severity": ticket["severity"],
                    "status": ticket["status"],
                    "technician_id": ticket.get("technician_id"),
                    "created": created,
                    "assigned": created + timedelta(hours=1)
                    if ticket.get("technician_id")
                    else None,
                    "started": created + timedelta(hours=2) if closed else None,
                    "completed": created + timedelta(hours=4) if closed else None,
                    "note": "Socket replaced and tested" if closed else None,
                    "closed_at": created + timedelta(hours=5) if closed else None,
                    "closure_reason": ticket.get("closure_reason"),
                    "rating": ticket.get("rating"),
                    "rated": created + timedelta(hours=6) if ticket.get("rating") else None,
                },
            )


if __name__ == "__main__":
    settings = Settings()
    engine = create_engine(settings.migration_url)
    try:
        seed(engine)
        print("Synthetic repair tickets ready. Existing records left unchanged.")
    finally:
        engine.dispose()

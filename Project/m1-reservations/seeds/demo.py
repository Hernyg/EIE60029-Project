"""Idempotent synthetic seats. Re-running never changes existing rows.

STOPGAP: D owns seat master data (AGENTS.md), but D has no seat API yet. These seats exist only
so M1 can be exercised end to end; room IDs match D's synthetic catalogue (room-demo-101..401).
Replace with D lookups once D publishes seats (decision by Javid, 9 November 2026, EIE-66).
"""

from sqlalchemy import create_engine, text

from app.settings import Settings

OUTLETS = ["fixed", "none", "power_track", "none"]


def seats():
    rows = []
    for room in ["101", "201", "301", "401"]:
        for index, outlet in enumerate(OUTLETS, start=1):
            rows.append(
                {
                    "id": f"seat-demo-{room}-{index:02d}",
                    "room_id": f"room-demo-{room}",
                    "number": f"{index:02d}",
                    "outlet_type": outlet,
                    # One seat out of service in room 101 to demonstrate SEAT_INACTIVE.
                    "active": not (room == "101" and index == 4),
                }
            )
    return rows


def seed(engine):
    with engine.begin() as connection:
        for seat in seats():
            connection.execute(
                text("""INSERT INTO m1.seats (id, room_id, number, outlet_type, active)
                  VALUES (:id, :room_id, :number, :outlet_type, :active)
                  ON CONFLICT DO NOTHING"""),
                seat,
            )


if __name__ == "__main__":
    settings = Settings()
    engine = create_engine(settings.migration_url)
    try:
        seed(engine)
        print("Synthetic seats ready. Existing records left unchanged.")
    finally:
        engine.dispose()

from sqlalchemy import text


def denied_codes(owner, ticket_id):
    with owner.connect() as conn:
        return [
            r[0]
            for r in conn.execute(
                text("""SELECT detail->>'code' FROM m3.ticket_events
                    WHERE ticket_id=:id AND outcome='denied' ORDER BY id"""),
                {"id": ticket_id},
            )
        ]

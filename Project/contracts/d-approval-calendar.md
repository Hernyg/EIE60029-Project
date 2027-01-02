# D approval working calendar

Transport implemented for EIE-69 / M2-R03; the official Fudan source snapshot and affected-owner production acceptance remain pending. The production rule is 24 working hours per approval stage in Asia/Shanghai, including holidays and make-up days from the approved calendar. See the [M2 deadline rules](../m2-classrooms/README.md#lifecycle-policy-groundwork).

D serves a single revisioned snapshot at **GET /api/v1/approval-calendar**, using the same M2 service credential as the room approval-policy API. Configure **D_WORKING_CALENDAR_FILE** with the path to a JSON snapshot mounted read-only on D. D validates the snapshot when it starts and returns HTTP 503 if it is missing, unreadable or invalid. Restart D after changing the file. Use a new revision for each corrected snapshot.

The snapshot contains **revision** (a nonempty source revision) and **days**, an object keyed by Shanghai calendar date. A date maps to a list of **starts_at** and **ends_at** timestamp pairs with offsets. An empty list confirms a closed day. An absent date means coverage is unavailable. Intervals may end at midnight at the end of the named day. The snapshot must cover all days needed to complete a 24-working-hour calculation.

In M2, set **M2_DEADLINE_MODE=working_hours** and the existing D URL and M2 service token. M2 uses one snapshot per stage calculation, continues using the deadline stored on existing stages, and rejects new stage entries when D or the required dates are unavailable. **development** mode retains the existing elapsed-time demo behavior. The official snapshot, source revision, calendar correction process and production configuration remain team-owned.

Local verification passed two D API tests and six M2 calendar/deadline tests. A live HTTP smoke with a synthetic calendar verified service authentication, a closed day, a Sunday make-up day, and refusal when date coverage ends.

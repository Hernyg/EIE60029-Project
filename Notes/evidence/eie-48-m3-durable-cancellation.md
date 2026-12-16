# EIE-48 classroom cancellation recovery

M3 keeps its own room protection until the recorded M2 cancellation operation
confirms the expected repair scope and affected applications. The assigned
technician explicitly confirms the M2 snapshot. M3 persists the operation ID
and command before sending it. Recovery reads use the service credential;
only the original technician, while still assigned, can resend an identical
command after a missing status. A requester or administrator cannot abort an
unconfirmed operation. After confirmation, cancellation releases only M3's
restriction.

The PostgreSQL workflow regression simulates a lost POST response, missing
and pending status, a confirmed result with the wrong room, and eventual
confirmation. It checks that the exact command is stored without a session
credential, duplicate POST uses the same operation ID, and abort before
confirmation keeps M1 protection active. Removing the abort guard reproduces
the unsafe transition and fails the regression.

The [live Chromium test](../../Project/tests/test_m3_m2_start.py) passed with
real D, M1, M2 and M3 services on isolated PostgreSQL databases. It verified
that the M3 browser does not cancel the classroom without explicit
acknowledgment, the classroom's M1 source is released only after confirmation,
and M3's own protection survives the classroom release. It then verified
that abort releases the repair while leaving the M2 cancellation recorded.
The lost response, unmatched result and pending recovery were exercised in the
workflow test with HTTP transport faults.

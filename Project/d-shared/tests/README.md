# D automated tests

See [commands and setup](../README.md#automated-checks-and-native-development). All database checks use isolated real PostgreSQL. Browser tests run an actual service on an ephemeral loopback port and drive Chromium over HTTP.

- `test_access.py`: unauthenticated denial.
- `test_identity.py`: credentials, expiry, logout, live permissions, roles, CSRF and throttling.
- `test_rooms.py`: permissions, inactive rooms, privacy and pagination.
- `test_database.py`: constraints, restricted credentials, seed preservation and migration replay.
- `test_approval_policy.py`: EIE-69 service-only policy reads and revision, approver authority by room and campus, policy changes, revoked assignments and missing or invalid service and session credentials.
- `test_classrooms_relay.py`: `/api/v1/classrooms/...` relay to M2 against a stand-in M2 on a real socket. Covers the allowlist, cookie-only sessions, CSRF and Origin, ignored browser identity and service headers, ID validation, error mapping and the outage path without leaking secrets.
- `test_failures.py`: concurrent login attempts, outage behavior and auditing.
- `test_browser.py`: HTML login/list/refresh/logout, safe rendering and controlled-clock expiry.
- `test_bookings_page.py`: `/bookings` page access and the `/api/v1/reservations` relay to M1 (cookie-to-bearer conversion, no cookies forwarded, CSRF and origin, malformed identifiers, M1 client errors, M1 outage), against a stand-in M1 on a real socket.

See [red/green and deliberate-defect evidence](../../../Notes/evidence/eie-65-login-room-listing.md). These tests do not establish M1/M2/M3 integration.

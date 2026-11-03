# D automated tests

See [commands and setup](../README.md#automated-checks-and-native-development). All database checks use isolated real PostgreSQL. Browser tests run an actual service on an ephemeral loopback port and drive Chromium over HTTP.

- `test_access.py`: unauthenticated denial.
- `test_identity.py`: credentials, expiry, logout, live permissions, roles, CSRF and throttling.
- `test_rooms.py`: permissions, inactive rooms, privacy and pagination.
- `test_database.py`: constraints, restricted credentials, seed preservation and migration replay.
- `test_failures.py`: concurrent login attempts, outage behavior and auditing.
- `test_browser.py`: HTML login/list/refresh/logout, safe rendering and controlled-clock expiry.

See [red/green and deliberate-defect evidence](../../../Notes/evidence/eie-65-login-room-listing.md). These tests do not establish M1/M2/M3 integration.

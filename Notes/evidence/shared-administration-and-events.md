# Shared administration, audit and notifications

This candidate covers SH-03, SH-04 and SH-06. The browser page supports room and seat registration, metadata and activity changes, and custom-role permissions and membership with live authorization checks. New entries start inactive. D provides authenticated room and seat reference reads and accepts source-scoped audit and notification events.

The PostgreSQL-backed D suite passed all 110 tests, including fresh migrations, the browser admin flow, live permission checks, seed idempotence, malformed event input and concurrent event replay. The browser activated a seat and room, then deactivated the room. The API test verified independent room and seat flags, stable references and one audit entry when a deactivation was replayed. Ruff, Node syntax, and the generated OpenAPI check passed.

Removing the role-delegation permission check made the escalation test fail because an unauthorized request created a role. Restoring the check made the test pass. An independently combined D and M1 test stack verified a durable synthetic notification capture receipt and idempotent HTTP replay.

M1 owns time-dependent availability and tests that existing bookings survive D deactivation. Provider delivery, retention, and full cross-module producer coverage remain open. See the [shared operations contract](../../Project/contracts/d-shared-operations.md).

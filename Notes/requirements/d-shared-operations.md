# D shared operations

This requirement slice covers SH-03, SH-04 and SH-06, and [Appendix 1 configuration management](../assignment/assignment-brief.en.md). See the [D shared operations contract](../../Project/contracts/d-shared-operations.md) and [test and verification evidence](../evidence/shared-administration-and-events.md).

| Requirement | Implemented behavior | Acceptance |
| --- | --- | --- |
| SH-03 custom roles | The system administrator can define and assign custom roles from their current capabilities. | Unauthorized actions and unheld permissions are denied; active sessions immediately reflect authorized permission and role changes. |
| SH-04 catalogue | D serves authoritative seat-reference fields. Administrators can register and edit rooms and seats, configure hours for inactive rooms, and change room and seat activity independently. | Stable IDs survive edits and status changes. Inactive resources block new reservations while retaining existing bookings. |
| SH-06 operation auditing | D accepts service-authenticated structured events and provides explicit audit-reader access. | Retries create no duplicate events; origin and delegated actor are validated; reused event IDs with altered meaning are rejected; the read permission is checked on every request. |
| SH-06 notification intake | D durably accepts structured outbox events and supports an opt-in synthetic local capture mode. | Exact retries return the original receipt; mismatches and unknown or inactive recipients fail closed; no address or free-text body is accepted. |

Pending team decisions and implementation include room-scoped catalogue administrators, edits of live opening hours, completion of consumer cutover to D seat lookups, production transport and retries, recipient address handling, audit/report visibility policy, and retention.

# D shared operations draft

This draft implements parts of SH-03, SH-04, and SH-06. It extends the [D OpenAPI contract](d-openapi.json). Consumer and owner review is pending.

## Notifications and audit

Use a distinct caller-to-D `X-Service-Token`. Compose passes `M1_D_SERVICE_TOKEN`, `M2_D_SERVICE_TOKEN` and `M3_D_SERVICE_TOKEN` to D as `D_M1_SERVICE_TOKEN`, `D_M2_SERVICE_TOKEN` and `D_M3_SERVICE_TOKEN`. The implementation derives `source` from the authenticated credential. M2's existing classroom approval permissions remain distinct from these common scopes.

| Operation | Request | Result |
| --- | --- | --- |
| `POST /api/v1/internal/notifications` | `event_id`, `recipient_id`, `template`, `subject_id` | Receipt with `source`, `event_id`, and `state`. First intake returns 201. An exact retry returns 200 and the original receipt. A reused ID with different fields returns 409. Inactive or unknown recipients return 404 before first acceptance. |
| `POST /api/v1/internal/audit-events` | `event_id`, `action`, `outcome` (`success`, `denied`, or `failed`). For user-initiated operations include a live D bearer session. | D records the authenticated service and current user, if supplied, with server receipt time. A request without a session is attributed to the authenticated service. Same-input retries return 200; differences return 409. |
| `GET /api/v1/audit-events` | Optional source, limit and offset. Use a live session with `audit.events.read`. | Newest-first structured events, including D's existing authentication audit records. |

Use stable event IDs for independent outbox items. Put only short identifiers in the payload. Credentials, addresses and free-text content are outside the endpoint schema. Notification state `queued` means D persisted the event. With explicit local `D_NOTIFICATION_CAPTURE=true`, D records `captured` as a synthetic receipt. This mode performs no network delivery and is rejected outside the local environment. Real channel authorization, recipient address handling, provider delivery and retries, visibility beyond the explicit audit permission, and retention need SH-06 review.

## Catalogue and roles

Use **Administration** from the campus navigation when signed in with catalogue or custom-role management permission. The page provides room and seat forms plus a custom-role editor. Catalogue and role controls are shown only for the corresponding permission.

| Operation | Required permission or caller | Effect |
| --- | --- | --- |
| `GET /api/v1/seats/{seat_id}` | `catalogue.room.read` | Stable seat ID, room ID, number, outlet type and administrative active flags. |
| `GET /api/v1/internal/seats/{seat_id}` and `GET /api/v1/internal/rooms/{room_id}/seats` | M1 or M3 caller-to-D token | Same master data; room list is bounded and includes inactive seats for consumers to evaluate. M1 still owns booking availability. |
| `GET /api/v1/internal/rooms/{room_id}` | M1 or M3 caller-to-D token | Current room metadata and active flag, including inactive rooms that own historical or current booking references. |
| `POST /api/v1/admin/rooms`, `POST /api/v1/admin/rooms/{room_id}/seats` | `catalogue.manage` | Register inactive rooms and seats with server-generated immutable IDs. |
| `GET /api/v1/admin/rooms`, `GET /api/v1/admin/rooms/{room_id}/seats` | `catalogue.manage` | Browse the room and seat inventory, including inactive records. |
| `PATCH /api/v1/admin/rooms/{room_id}`, `PUT /api/v1/admin/rooms/{room_id}/opening-hours`, `PATCH /api/v1/admin/seats/{seat_id}` | `catalogue.manage` | Update labels and seat outlet indication. Opening-hours changes are available for inactive rooms; live changes need coordinated effects on existing bookings. |
| `PUT /api/v1/admin/rooms/{room_id}/active`, `PUT /api/v1/admin/seats/{seat_id}/active` | `catalogue.manage` | Set `{"active": true}` or `{"active": false}`. A repeated value returns the same resource without adding another state-change audit entry. |
| `GET` and `POST /api/v1/admin/roles`, `PUT /api/v1/admin/roles/{role_id}/permissions` | `rbac.roles.manage` | List, create and edit custom roles. The current manager must hold the permissions they delegate. Existing built-in roles are outside these writes. |
| `PUT` and `DELETE /api/v1/admin/roles/{role_id}/members/{user_id}` | `rbac.roles.manage` and all permissions in the role | Grant or revoke an existing custom role. Membership changes take effect for the user's next protected request. |

D applies administrative activity flags independently at room and seat level. Consumers require an active room and seat when accepting a new seat reservation and retain existing bookings through deactivation. Restoring a room leaves each seat's individual activity decision in effect. Booking eligibility also depends on the module's existing restrictions and availability.

Cookie-backed administrative writes reuse D's same-origin CSRF protection. The current catalogue-management permission is for a system-wide administrator. Room-scoped assignments and opening-hour updates that affect live bookings await owner decisions. The synthetic seed includes `DEMO-SYSTEM-ADMIN-001` for D administration and `DEMO-OPERATIONS-001` for the M1 operations capability. Production administrators and permissions remain explicitly provisioned.

See the [assignment brief](../../Notes/assignment/assignment-brief.en.md), [shared decisions](../../Notes/decisions/shared-decisions.md), and [service-authentication decisions](../../Notes/decisions/eie-48-service-authentication.md).

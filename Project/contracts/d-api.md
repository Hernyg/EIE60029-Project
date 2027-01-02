# D login and room-list API: EIE-65

Implemented candidate for consumer review. [OpenAPI](d-openapi.json) is exported from the service; verify with `uv run python -m scripts.export_contract --check` from `Project/d-shared/`. Base path `/api/v1`.

## Login and session transport

`POST /auth/login`: JSON `identifier`, `password`, optional `transport` (`cookie` default, or `bearer`). Identifier comparison is exact and case-sensitive; preserve leading zeros. Synthetic identifier formats are not an asserted university policy.

Cookie mode returns `user_id`, `expires_in`, `password_change_required` and sets an opaque HttpOnly, SameSite=Strict session cookie. HTML receives no raw session token in JSON and uses no localStorage credentials. Bearer mode additionally returns `access_token` and `token_type: Bearer`, without setting a session cookie. Non-browser consumers send `Authorization: Bearer <credential>`. Only session-token digests and Argon2id password hashes are stored; credentials never belong in URLs or logs.

Both transports use seven-day absolute expiry and current database permissions. Different cookie/bearer credentials together give `400 CONFLICTING_CREDENTIALS`; malformed bearer headers cannot fall back to cookies. A checked disabled account is denied and its sessions revoked. Later admin workflows must revoke sessions in the same transaction as disabling/password reset: an unobserved manual disable/re-enable is not an implemented administrative workflow.

Browser initialization calls `GET /auth/csrf`. It returns a signed CSRF token and sets the matching cookie. Cookie/origin-based login/logout require `X-CSRF-Token`; signature, header/cookie match and exact configured origin are checked. Missing/forged tokens or foreign origins give `403 CSRF_REJECTED`. JSON non-browser clients without origin or ambient cookies do not need CSRF. No permissive CORS is configured. Reload after CSRF expiry or cross-tab token replacement.

`GET /auth/me`: internal ID, identifier, department, roles, current permissions and password-change flag, without password/session secrets. `POST /auth/logout`: revoke this session, clear browser cookies, return 204. Later use of that credential gets 401. Password-change-required users receive `403 PASSWORD_CHANGE_REQUIRED` on room listing until they replace the temporary password.

`POST /auth/password` (EIE-68, pending consumer review) accepts `current_password` and `new_password` for an authenticated account flagged for password change. Browser callers send the signed CSRF header. Replacement passwords must have 15–128 characters, contain a non-whitespace character and differ from the current password. Success returns 204, clears browser cookies and atomically replaces the hash, clears the flag and revokes all existing sessions. Sign in again with the new password. Wrong current passwords and accounts without the flag receive 403. Invalid replacement passwords receive 422. Attempts are bounded per account by the configured login attempt limit and window.

Unknown/disabled/wrong-password accounts share a generic 401 error. Atomic PostgreSQL login counters enforce a fixed 60-second window, initially five attempts per IP/identifier pair and 30 per IP. All attempts count; configure limits through D settings. A throttle response is 429 with `Retry-After`.

## Room listing

`GET /rooms?limit=20&offset=0` requires configurable `catalogue.room.read`. Student, teacher, administrator and dispatcher synthetic roles initially receive it. The synthetic technician role is available for M3 assigned-ticket access. All active rooms across departments are visible with ownership metadata. M1 separately enforces booking eligibility and time-dependent availability. Inactive rooms are omitted; no seat counts or reservability are claimed.

Response shape:

```json
{"items": [], "total": 0, "limit": 20, "offset": 0}
```

Each room has `id`, `building`, `number`, `name`, `ownership` (`university` or `department`), nullable `department_id`, `opening_hours`, `booking_modes`, `active`, and `time_zone: Asia/Shanghai`. Hours are local HH:MM intervals by weekday; empty lists mean closed. IDs are opaque. Fixtures: active `room-demo-101`, `room-demo-201`, `room-demo-301`; inactive `room-demo-401`.

Order: ascending ID. Limit: 1-100; offset: 0-100000. Invalid pagination gives 422. A valid empty page retains the total count. Offset pages/counts describe the current catalogue, not a transaction snapshot across later administrative changes.

## Errors and operations

Errors use `{"error":{"code":"...","message":"..."}}`; validation never echoes passwords. Statuses: 400 conflicting credentials; 401 invalid session; 403 permission, CSRF or password-change denial; 422 invalid input; 429 throttled; 503 database unavailable. An outage grants no access and exposes no connection details. Responses use `Cache-Control: no-store`.

`GET /health/live` is process liveness; `/health/ready` checks the migrated room table. Javid should review catalogue consumption. See [room approval for M2](d-m2-approval-api.md) and the [cross-service credential proposal](../../Notes/decisions/eie-48-service-authentication.md). Notification/audit retention, admin/reset operations and WeChat storage remain later contracts.

### Browser repair integration (EIE-48 / EIE-53)

`/repairs` is a blank authenticated page linked from the shared HTML login. The same-origin browser routes are `GET` and `POST /api/v1/repairs/tickets`, `GET /api/v1/repairs/tickets/{ticket_id}`, and `POST /api/v1/repairs/tickets/{ticket_id}/dispatch`. They require the D session cookie. For `POST`, send JSON and the `X-CSRF-Token` returned by `/api/v1/auth/csrf` using the same origin.

D converts the session cookie to a bearer credential for M3 on the server. M3 continues to authorize each repair action. D relays M3's JSON results and client errors, and returns `503 REPAIRS_UNAVAILABLE` when M3 cannot serve the request. Compose sets `D_M3_BASE_URL` to the internal M3 address. Browser clients keep using the shared D origin.

For EIE-87, on successful browser `GET /api/v1/repairs/tickets` and `GET /api/v1/repairs/tickets/{ticket_id}` responses only, D adds `room: {name, building}` to each ticket, using its current room records after M3 has authorized and returned the ticket. Ticket IDs, `room_id`, list pagination and status are unchanged. Inactive rooms retain their labels for existing tickets. Missing room metadata returns `503 ROOM_METADATA_UNAVAILABLE`; D database outages return `503 SERVICE_UNAVAILABLE`. M3 4xx responses pass through with their existing status and body, without room lookup or enrichment. This addition does not change M3's public ticket API or grant technicians catalogue browsing rights.

### Browser seat-booking integration (EIE-66)

`/bookings` is the authenticated seat-booking page, linked from the room catalogue; without a session it redirects to `/`. It uses the same pattern as repairs. The same-origin routes are `GET /api/v1/reservations/availability`, `GET` and `POST /api/v1/reservations/bookings`, `GET /api/v1/reservations/bookings/{booking_id}` and `POST /api/v1/reservations/bookings/{booking_id}/cancel`. They map to the same paths under M1's `/api/v1` (see `m1-api.md`), require the D session cookie and, for `POST`, JSON plus `X-CSRF-Token`. A valid `Idempotency-Key` header (letters, digits and `-`, up to 128) is forwarded to M1 for booking retries.

D converts the cookie to a bearer credential on the server; M1 still authorizes every action. D relays M1's JSON results and client errors and returns `503 RESERVATIONS_UNAVAILABLE` when M1 cannot serve the request. Compose sets `D_M1_BASE_URL` to the internal M1 address. The page itself shows booking to students and teachers only; other roles see a short notice.

# Repair technician directory — 17 November 2026

`GET /api/v1/repair-technicians` requires a current dispatcher or administrator session;
password-change-required accounts are denied. Returns only active accounts currently holding
the technician role, as `{items: [{id, identifier}], total, limit, offset}`. It does not expose
passwords, department data or full account records. Other roles receive 403; missing/invalid
sessions receive 401. Optional `reference` matches an exact internal ID or login number.
Pagination defaults to 100, bounded at 100, with offset up to 100000. No match returns an
empty items list. M3 uses this public interface to validate assignment; the browser displays
login numbers and submits canonical IDs. Shared contract addition: Herman review pending.

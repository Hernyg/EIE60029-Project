# D first slice: login and HTML room listing

Task: [EIE-65](https://linear.app/eie60029-group-7/issue/EIE-65), planned under EIE-50; owner Herman. Source: assignment sections 2-3 and Appendix 1, EIE-60 proposals and the user's selected implementation plan. This scopes the first implementation; review of the wider shared architecture remains separate.

| Requirement | Observable acceptance | Verification |
| --- | --- | --- |
| D-R01 | Valid credentials authenticate; unknown/disabled/wrong-password cases share a denial with no session. Login attempts are bounded. | Identity/throttle tests |
| D-R02 | Seven-day sessions expire at the boundary; logout revokes them; account/permission changes apply to protected calls. Raw session credentials are not stored. | Clock, logout and live-permission tests |
| D-R03 | Configurable room-read permission is enforced: 401 without valid authentication, 403 without permission. | API and deliberate-defect checks |
| D-R04 | Permitted users see active catalogue rooms across departments, ownership/hours, stable bounded pagination and empty results. No availability claim. | Room tests |
| D-R05 | HTML supports login/list/refresh/logout; expiry removes room data; room text cannot execute HTML. | Live-HTTP Chromium tests |
| D-R06 | Browser writes reject missing/forged CSRF tokens and foreign origins. Session cookies are HttpOnly; no localStorage credentials. | API/browser checks |
| D-R07 | Versioned migrations replay on empty PostgreSQL; constraints reject invalid data, runtime credentials cannot edit master data, seed reruns preserve changes. | Real PostgreSQL tests |
| D-R08 | Outages fail closed; validation does not echo secrets; catalogue denial is audited without credentials. | Failure tests |

Implementation: [D service](../../Project/d-shared/README.md). Public contract: [D API](../../Project/contracts/d-api.md). Actual results: [verification](../evidence/eie-65-login-room-listing.md). Human consumer review and independent setup verification remain handoffs.

Room approval policy and approver authority for M2 are specified in [EIE-69](../../Project/contracts/d-m2-approval-api.md). Deferred: seats, catalogue/account administration, password-reset UI, WeChat, reservation/approval/repair behavior, notifications and cloud delivery. Retain these requirements in their existing tasks. Administrative revocation transitions and audit/session/attempt retention need later implementation.

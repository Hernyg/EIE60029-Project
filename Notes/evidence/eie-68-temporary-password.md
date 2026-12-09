# EIE-68 temporary password change

18 November 2026. Owner: Herman. [Linear issue](https://linear.app/eie60029-group-7/issue/EIE-68).

Accounts flagged for a password change can replace their temporary password from the D sign-in page. The endpoint verifies the current password and browser CSRF token, then updates the hash and flag and revokes all sessions in one transaction. Login and password change lock the same account row so the old password cannot issue a surviving session during a change. The browser returns to sign-in after success.

The [D API contract](../../Project/contracts/d-api.md) records the 15–128 character rule and account-level throttling. The new migration grants the runtime role update access to the hash and flag columns. Account provisioning and administrator-initiated reset are outside this slice. The new endpoint is pending consumer review under EIE-48.

- The first regression test failed with 404 because the change endpoint was missing.
- The D suite passed 46 tests against real PostgreSQL, including migration replay, denial paths, session revocation, throttling and the Chromium password change flow.
- Temporarily bypassing current-password verification caused the regression test to fail with 204 instead of 403. The original code was restored, and the four focused identity and browser checks passed on the final files.
- Ruff lint and format, JavaScript syntax and the generated OpenAPI comparison passed locally. Remote CI and human review are pending.

## 9 December 2026 browser follow-up

[PR #17's D job](https://github.com/Hernyg/EIE60029-Project/actions/runs/48068971326/job/147486413846) intermittently stayed on the login screen after a successful password change. The Chromium regression holds the CSRF refresh request and checks that sign-in is still hidden. It failed on `f59fbb4`, where the form appeared while session initialization could still clear the password field. D now waits for initialization before showing sign-in.

All 54 D tests passed locally against disposable PostgreSQL, including the Chromium regression. Ruff lint and format, JavaScript syntax, the OpenAPI comparison, and `git diff --check` passed.

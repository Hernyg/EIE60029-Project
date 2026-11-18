# Ayman's M3 contributions — EIE-58 / EIE-59

Prepared for team review on 17 November 2026. This records implementation rationale and
verification performed in this change; it does not invent Ayman's past experience or claim
whole-team agreement. Ayman should add personal tooling experience and constraints during review.

## Stack contribution (EIE-58)

M3 continues the repository's existing FastAPI, PostgreSQL, Alembic, uv and plain HTML/JS
approach. Reusing D's same-origin browser session avoids a second login implementation;
service-to-service calls keep module databases private. PostgreSQL row locks and real
constraints support competing requester/scheduler decisions. Alembic provides replayable
schema evolution. The tradeoff is coordinating public contracts with the other owners;
M2 and D delivery endpoints cannot be replaced by cross-database shortcuts.

The local verification environment uses Python 3.13.9 because the local uv installation
cannot install the repository's configured 3.13.18. Containers retain the existing pinned
Python 3.13.18 image. No global interpreter, dependency lock or team stack decision is changed.

## Behavior-first test contribution (EIE-59)

Given a room already has bookings, when the assigned technician starts repair without
confirming the current conflict list, then no booking is cancelled and the ticket remains
assigned. A changed booking list requires a new warning and confirmation.

The test calls the public M3 API against real PostgreSQL; focused tests replace D/M1 at
their HTTP transport only. Separate Compose browser/network tests use the real services.
The deliberate-defect check bypasses the confirmation guard, verifies the denial test fails,
then restores the guard and reruns verification. No injected defect may be committed.

For this increment the new route/browser tests first failed on the absent start route and
controls. The worker test first failed because sweep errors were silently swallowed. New
escalation/input tests exposed the suppressed second-stage escalation and whitespace-only
input producing a 503. The implementations were then corrected and checked again.

Unit/API tests cover denial and dependency failures; real database tests cover schema
replay, constraints and role restrictions; controllable time covers deadlines; real network
and browser tests cover authenticated cross-service flows. Human/consumer review remains
necessary and cannot be substituted by passing automation.

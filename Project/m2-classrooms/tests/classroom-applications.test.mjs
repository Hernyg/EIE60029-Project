import assert from "node:assert/strict";
import test from "node:test";
import {
  applicationClient, applicationStatusLabel, applicationStatusTone,
} from "../app/classroom-applications.js";

test("shows pending terminal operations and repair cancellations accurately", () => {
  assert.equal(
    applicationStatusLabel({ status: "approved", pending_action: "repair_cancelled" }),
    "Repair cancellation pending",
  );
  assert.equal(
    applicationStatusLabel({ status: "repair_cancelled", pending_action: null }),
    "Cancelled for repair",
  );
});

test("application status presentation distinguishes pending, success and failure", () => {
  assert.equal(applicationStatusTone({ status: "pending_level_1" }), "pending");
  assert.equal(applicationStatusTone({ status: "approved" }), "success");
  assert.equal(applicationStatusTone({ status: "rejected" }), "error");
  assert.equal(applicationStatusTone({ status: "withdrawn" }), "neutral");
  assert.equal(applicationStatusTone({ status: "approved", pending_action: "withdrawn" }), "warning");
});

test("creates through M2 and loads the current user's overview and history", async () => {
  const calls = [];
  const client = applicationClient(async (path, options) => {
    calls.push({ path, options });
    return { ok: true, json: async () => ({ application_id: "app-1", items: [] }) };
  });
  const payload = {
    room_id: "room-demo-101", starts_at: "2027-01-06T01:00:00.000Z",
    ends_at: "2027-01-06T02:00:00.000Z", purpose: "Lecture",
  };
  await client.create(payload);
  await client.list(0);
  await client.detail("app-1");
  await client.events("app-1", 0);
  assert.deepEqual(calls.map(({ path }) => path), [
    "/api/v1/applications",
    "/api/v1/applications?limit=20&offset=0",
    "/api/v1/applications/app-1",
    "/api/v1/applications/app-1/events?limit=20&offset=0",
  ]);
  assert.equal(calls[0].options.method, "POST");
  assert.deepEqual(JSON.parse(calls[0].options.body), payload);
});

test("reports authorization denial and stale versions", async () => {
  const denied = applicationClient(async () => ({
    ok: false, status: 403, json: async () => ({ error: { code: "FORBIDDEN" } }),
  }));
  await assert.rejects(denied.list(0), /not authorized/);

  const stale = applicationClient(async () => ({
    ok: false, status: 409, json: async () => ({ error: { code: "STALE_APPLICATION" } }),
  }));
  await assert.rejects(stale.detail("app-1"), /changed/);
});

test("explains room-specific validation failures from M2", async () => {
  for (const [code, message] of [
    ["OUTSIDE_OPENING_HOURS", /closed during the requested time/],
    ["ROOM_UNAVAILABLE", /unavailable for whole-room applications/],
  ]) {
    const client = applicationClient(async () => ({
      ok: false, status: 422, json: async () => ({ error: { code } }),
    }));
    await assert.rejects(client.create({}), message);
  }
});

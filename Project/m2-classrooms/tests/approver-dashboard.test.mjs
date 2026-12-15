import assert from "node:assert/strict";
import test from "node:test";
import { applicationClient } from "../app/classroom-applications.js";
import { reviewableInQueue } from "../app/approver-dashboard.js";

test("approval queue and decisions use the scoped API and current version", async () => {
  const calls = [];
  const client = applicationClient(async (path, options) => {
    calls.push({ path, options });
    return { ok: true, json: async () => ({ items: [], total: 0 }) };
  });
  await client.queue("room/demo 101", 2, 20);
  await client.approve("application/1", 2, 7);
  await client.reject("application/1", 2, 7, "Room unavailable");
  assert.equal(calls[0].path,
    "/api/v1/applications?room_id=room%2Fdemo+101&stage=2&limit=20&offset=20");
  assert.equal(calls[1].path, "/api/v1/applications/application%2F1/approve");
  assert.deepEqual(JSON.parse(calls[1].options.body), { stage: 2, expected_version: 7 });
  assert.equal(calls[2].path, "/api/v1/applications/application%2F1/reject");
  assert.deepEqual(JSON.parse(calls[2].options.body), {
    stage: 2, expected_version: 7, reason: "Room unavailable",
  });
});

test("decision controls require a current queue item without a pending action", () => {
  const application = {
    room_id: "room-1", status: "pending_level_1", version: 4,
    stage_deadline: "2027-01-05T12:00:00Z", pending_action: null,
  };
  const now = Date.parse("2027-01-04T12:00:00Z");
  assert.equal(reviewableInQueue(application, "room-1", 1, now), true);
  assert.equal(reviewableInQueue({ ...application, pending_action: "withdrawn" }, "room-1", 1, now), false);
  assert.equal(reviewableInQueue(application, "room-2", 1, now), false);
  assert.equal(reviewableInQueue(application, "room-1", 2, now), false);
  assert.equal(reviewableInQueue(application, "room-1", 1, Date.parse(application.stage_deadline)), false);
});

test("decision errors distinguish stale versions, permission denial and uncertain holds", async () => {
  for (const [status, code, message] of [
    [403, "FORBIDDEN", /not authorized/],
    [409, "STALE_APPLICATION", /changed/],
    [409, "INVALID_TRANSITION", /no longer awaiting/],
    [503, "M1_UNAVAILABLE", /could not be confirmed/],
  ]) {
    const client = applicationClient(async () => ({
      ok: false, status, json: async () => ({ error: { code } }),
    }));
    await assert.rejects(client.approve("application-1", 1, 3), message);
  }
});

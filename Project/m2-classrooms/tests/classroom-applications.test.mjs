import assert from "node:assert/strict";
import test from "node:test";
import {
  applicationClient, applicationPayloadFromValues, applicationStatusLabel, applicationStatusTone,
  CAMPUS_TIME_ZONE, campusTimeToIso, campusDateTimeInput, formatCampusTime,
  canEditApplication, canWithdrawApplication, withdrawAfterConfirmation,
} from "../app/classroom-applications.js";

function withClientTimeZone(zone, callback) {
  const previous = process.env.TZ;
  process.env.TZ = zone;
  try {
    return callback();
  } finally {
    if (previous === undefined) delete process.env.TZ;
    else process.env.TZ = previous;
  }
}

const entered = new Map([
  ["room_id", "room-demo-101"],
  ["starts_at", "2027-01-06T09:00"],
  ["ends_at", "2027-01-06T10:30"],
  ["purpose", "Lecture"],
]);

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

test("interprets entered times as campus time under any client time zone", () => {
  assert.equal(CAMPUS_TIME_ZONE, "Asia/Shanghai");
  const results = ["Asia/Shanghai", "UTC", "America/New_York"].map((zone) => withClientTimeZone(
    zone,
    () => ({
      // Proves the client zone really changed for this run.
      deviceReading: new Date("2027-01-06T09:00").toISOString(),
      payload: applicationPayloadFromValues(entered),
    }),
  ));
  assert.equal(new Set(results.map(({ deviceReading }) => deviceReading)).size, 3);
  for (const { payload } of results) {
    assert.deepEqual(payload, {
      room_id: "room-demo-101",
      starts_at: "2027-01-06T01:00:00.000Z",
      ends_at: "2027-01-06T02:30:00.000Z",
      purpose: "Lecture",
    });
  }
});

test("rejects malformed campus times and displays API times in campus time", () => {
  assert.equal(campusTimeToIso("2027-02-30T09:00"), null);
  assert.equal(campusTimeToIso("not a time"), null);
  assert.throws(
    () => applicationPayloadFromValues(new Map([...entered, ["starts_at", "2027-13-01T09:00"]])),
    /valid start/,
  );
  for (const zone of ["UTC", "Asia/Shanghai"]) {
    const shown = withClientTimeZone(zone, () => formatCampusTime("2027-01-06T01:00:00Z"));
    assert.match(shown, /\b0?9:00\b/);
    assert.match(shown, /Shanghai time/);
  }
});

test("edits and withdraws through M2 with the expected version", async () => {
  const calls = [];
  const client = applicationClient(async (path, options) => {
    calls.push({ path, options });
    return { ok: true, json: async () => ({}) };
  });
  const payload = applicationPayloadFromValues(entered);
  await client.edit("app 1", payload, 3);
  await client.withdraw("app 1", 4);
  assert.deepEqual(calls.map(({ path, options }) => [options.method, path]), [
    ["PUT", "/api/v1/applications/app%201"],
    ["POST", "/api/v1/applications/app%201/withdraw"],
  ]);
  assert.deepEqual(JSON.parse(calls[0].options.body), { ...payload, expected_version: 3 });
  assert.deepEqual(JSON.parse(calls[1].options.body), { expected_version: 4 });

  const started = applicationClient(async () => ({
    ok: false, status: 409, json: async () => ({ error: { code: "BOOKING_STARTED" } }),
  }));
  await assert.rejects(started.withdraw("app-1", 4), /already started/);
});

test("requests an approver's room history including completed applications", async () => {
  const paths = [];
  const client = applicationClient(async (path) => {
    paths.push(path);
    return { ok: true, json: async () => ({ items: [], total: 0 }) };
  });
  await client.roomHistory("room 1", 2, 20);
  assert.equal(
    paths[0],
    "/api/v1/applications?room_id=room+1&stage=2&include_completed=true&limit=20&offset=20",
  );
});

test("lifecycle controls follow current state and booking cutoff", () => {
  const now = Date.parse("2027-01-06T00:00:00Z");
  const pending = {
    application_id: "app-1", status: "pending_level_2", version: 3,
    stage_deadline: "2027-01-07T00:00:00Z", starts_at: "2027-01-08T00:00:00Z",
    pending_action: null, approval_attempt_id: null,
  };
  assert.equal(canEditApplication(pending, now), true);
  assert.equal(canWithdrawApplication(pending, now), true);
  assert.equal(canEditApplication({ ...pending, approval_attempt_id: "attempt-1" }, now), false);
  assert.equal(canWithdrawApplication({ ...pending, approval_attempt_id: "attempt-1" }, now), true);
  assert.equal(canEditApplication({ ...pending, stage_deadline: "2027-01-06T00:00:00Z" }, now), false);
  assert.equal(canWithdrawApplication({ ...pending, stage_deadline: "2027-01-06T00:00:00Z" }, now), false);
  assert.equal(canEditApplication({ ...pending, pending_action: "withdrawn" }, now), false);
  assert.equal(canWithdrawApplication({ ...pending, pending_action: "withdrawn" }, now), false);
  for (const status of ["rejected", "withdrawn", "expired", "repair_cancelled"]) {
    assert.equal(canEditApplication({ ...pending, status }, now), false);
    assert.equal(canWithdrawApplication({ ...pending, status }, now), false);
  }
  assert.equal(canEditApplication({ ...pending, status: "approved" }, now), false);
  assert.equal(canWithdrawApplication({ ...pending, status: "approved" }, now), true);
  assert.equal(canWithdrawApplication({ ...pending, status: "approved", starts_at: "2027-01-06T00:00:00Z" }, now), false);
});

test("edit prefill preserves Shanghai wall time under UTC and Shanghai devices", () => {
  for (const zone of ["UTC", "Asia/Shanghai", "America/New_York"]) {
    assert.equal(withClientTimeZone(zone, () => campusDateTimeInput("2027-01-06T01:00:00Z")),
      "2027-01-06T09:00");
  }
  const payload = applicationPayloadFromValues(new Map([
    ["room_id", "room-demo-201"],
    ["starts_at", campusDateTimeInput("2027-01-06T01:00:00Z")],
    ["ends_at", campusDateTimeInput("2027-01-06T02:30:00Z")],
    ["purpose", "Updated lecture"],
  ]));
  assert.deepEqual(payload, {
    room_id: "room-demo-201", starts_at: "2027-01-06T01:00:00.000Z",
    ends_at: "2027-01-06T02:30:00.000Z", purpose: "Updated lecture",
  });
});

test("purpose-only edits preserve stored seconds instead of restarting approval", () => {
  const original = {
    starts_at: "2027-01-06T01:00:37.123Z",
    ends_at: "2027-01-06T02:30:41.456Z",
  };
  for (const zone of ["UTC", "Asia/Shanghai"]) {
    const payload = withClientTimeZone(zone, () => applicationPayloadFromValues(new Map([
      ["room_id", "room-demo-101"],
      ["starts_at", campusDateTimeInput(original.starts_at)],
      ["ends_at", campusDateTimeInput(original.ends_at)],
      ["purpose", "Updated lecture"],
    ]), original));
    assert.equal(payload.starts_at, original.starts_at);
    assert.equal(payload.ends_at, original.ends_at);
  }
});

test("withdrawal needs confirmation and sends the selected version once", async () => {
  const calls = [];
  const application = { application_id: "app-1", version: 7 };
  const client = { withdraw: async (...args) => { calls.push(args); return { status: "withdrawn" }; } };
  assert.equal(await withdrawAfterConfirmation(application, false, client), null);
  assert.deepEqual(calls, []);
  assert.deepEqual(await withdrawAfterConfirmation(application, true, client), { status: "withdrawn" });
  assert.deepEqual(calls, [["app-1", 7]]);
});

test("edit and withdrawal surface stale versions and uncertain M1 release", async () => {
  const stale = applicationClient(async () => ({
    ok: false, status: 409, json: async () => ({ error: { code: "STALE_APPLICATION" } }),
  }));
  await assert.rejects(stale.edit("app-1", applicationPayloadFromValues(entered), 3), /Refresh its details/);
  await assert.rejects(stale.withdraw("app-1", 3), /Refresh its details/);
  const uncertain = applicationClient(async () => ({
    ok: false, status: 503, json: async () => ({ error: { code: "M1_UNAVAILABLE" } }),
  }));
  await assert.rejects(uncertain.withdraw("app-1", 3), /hold could not be confirmed/);
  assert.equal(applicationStatusLabel({ status: "approved", pending_action: "withdrawn" }),
    "Withdrawal pending");
});

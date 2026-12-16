import { mountClassroomApplications } from "../app/classroom-applications.js";

const scenario = new URLSearchParams(location.search).get("scenario") || "normal";
const hoursFromNow = (hours) => new Date(Date.now() + hours * 60 * 60 * 1000).toISOString();
const statuses = ["pending_level_1", "pending_level_2", "approved", "rejected", "expired", "withdrawn"];
const applications = scenario === "empty" ? [] : Array.from({ length: 23 }, (_, index) => ({
  application_id: `sample-${index + 1}`,
  room_id: index % 2 ? "room-demo-201" : "room-demo-101",
  starts_at: hoursFromNow(72 + index * 4),
  ends_at: hoursFromNow(74 + index * 4),
  purpose: `Sample classroom request ${index + 1}`,
  status: statuses[index % statuses.length],
  pending_action: null,
  rejection_reason: index % statuses.length === 3 ? "Room needed for maintenance" : null,
  version: index + 1,
}));
const history = new Map(applications.map((application, index) => [
  application.application_id,
  Array.from({ length: index === 0 ? 23 : 2 }, (_, eventIndex) => ({
    at: hoursFromNow(-24 + eventIndex),
    action: eventIndex ? "approved_level_1" : "submitted",
    reason: null,
  })),
]));
let failFirstList = scenario === "service";
let failFirstDetail = scenario === "detail-service";
let failFirstHistory = scenario === "history-service";

function response(status, body) {
  return new Response(JSON.stringify(body), {
    status, headers: { "Content-Type": "application/json" },
  });
}

async function roomRequest(path) {
  if (scenario === "rooms-denied") return response(403, { error: { code: "FORBIDDEN" } });
  if (scenario === "rooms-empty") return response(200, { items: [], total: 0 });
  const offset = Number(new URL(path, location.origin).searchParams.get("offset") || 0);
  const rooms = [
    { id: "room-demo-101", building: "East", number: "101", name: "Seminar room", active: true, booking_modes: ["whole_room"] },
    { id: "seat-only", building: "East", number: "102", name: "Study room", active: true, booking_modes: ["seat"] },
    { id: "room-demo-201", building: "West", number: "201", name: "Lecture room", active: true, booking_modes: ["whole_room"] },
  ];
  return response(200, { items: rooms.slice(offset, offset + 2), total: rooms.length });
}

async function request(path, options = {}) {
  if (scenario === "denied") return response(403, { error: { code: "FORBIDDEN" } });
  const url = new URL(path, location.origin);
  const parts = url.pathname.split("/").filter(Boolean);
  const id = parts[3];
  if (parts.length === 3 && options.method === "POST") {
    if (scenario === "conflict") return response(409, { error: { code: "BOOKING_CONFLICT" } });
    if (scenario === "closed") return response(422, { error: { code: "OUTSIDE_OPENING_HOURS" } });
    const payload = JSON.parse(options.body);
    const created = {
      ...payload, application_id: `sample-${applications.length + 1}`,
      status: "pending_level_1", pending_action: null, rejection_reason: null, version: 1,
    };
    applications.unshift(created);
    history.set(created.application_id, [{ at: new Date().toISOString(), action: "submitted", reason: null }]);
    return response(201, created);
  }
  if (parts.length === 3) {
    if (failFirstList) {
      failFirstList = false;
      return response(503, { error: { code: "DATABASE_UNAVAILABLE" } });
    }
    const offset = Number(url.searchParams.get("offset") || 0);
    return response(200, {
      items: applications.slice(offset, offset + 20), total: applications.length,
    });
  }
  const application = applications.find((item) => item.application_id === id);
  if (!application) return response(404, { error: { code: "APPLICATION_NOT_FOUND" } });
  const editing = options.method === "PUT" && parts.length === 4;
  const withdrawing = options.method === "POST" && parts[4] === "withdraw";
  if (editing || withdrawing) {
    const { expected_version, ...payload } = JSON.parse(options.body);
    if (expected_version !== application.version) {
      return response(409, { error: { code: "STALE_APPLICATION" } });
    }
    const scheduleChanged = editing && ["room_id", "starts_at", "ends_at"].some((field) => (
      field === "room_id"
        ? payload[field] !== application[field]
        : Date.parse(payload[field]) !== Date.parse(application[field])
    ));
    if (withdrawing) application.status = "withdrawn";
    if (editing) Object.assign(application, payload);
    if (scheduleChanged) application.status = "pending_level_1";
    application.version += 1;
    history.get(id).unshift({
      at: new Date().toISOString(), action: editing ? "edited" : "withdrawn", reason: null,
    });
    return response(200, application);
  }
  if (parts[4] === "events") {
    if (failFirstHistory) {
      failFirstHistory = false;
      return response(503, { error: { code: "DATABASE_UNAVAILABLE" } });
    }
    const offset = Number(url.searchParams.get("offset") || 0);
    const events = history.get(id);
    return response(200, { items: events.slice(offset, offset + 20), total: events.length });
  }
  if (parts.length === 4) {
    if (failFirstDetail) {
      failFirstDetail = false;
      return response(503, { error: { code: "DATABASE_UNAVAILABLE" } });
    }
    if (scenario === "race" && id === "sample-1") {
      await new Promise((resolve) => setTimeout(resolve, 200));
    }
    return response(200, application);
  }
  return response(404, { error: { code: "APPLICATION_NOT_FOUND" } });
}

mountClassroomApplications(document.querySelector("#classroom-applications"), {
  request, roomRequest,
});

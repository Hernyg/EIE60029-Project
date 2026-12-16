import { mountApproverDashboard } from "../app/approver-dashboard.js";

const hoursFromNow = (hours) => new Date(Date.now() + hours * 60 * 60 * 1000).toISOString();
const applications = [
  {
    application_id: "sample-1", applicant_id: "teacher-104", room_id: "room-demo-101",
    starts_at: hoursFromNow(72), ends_at: hoursFromNow(74),
    purpose: "Seminar for first-year students", status: "pending_level_1",
    stage_deadline: hoursFromNow(24), version: 1, pending_action: null,
    rejection_reason: null,
  },
  {
    application_id: "sample-2", applicant_id: "teacher-205", room_id: "room-demo-101",
    starts_at: hoursFromNow(96), ends_at: hoursFromNow(98),
    purpose: "Project presentation", status: "pending_level_1",
    stage_deadline: hoursFromNow(24), version: 1, pending_action: null,
    rejection_reason: null,
  },
];
const events = new Map(applications.map((application) => [application.application_id, [
  { at: hoursFromNow(-2), action: "submitted", reason: null },
]]));
let reviewStage = null;

function result(status, body) {
  return new Response(JSON.stringify(body), {
    status, headers: { "Content-Type": "application/json" },
  });
}

const roomRequest = async () => result(200, {
  items: [{
    id: "room-demo-101", building: "East Building", number: "101",
    name: "Seminar room", active: true, booking_modes: ["whole_room"],
  }],
  total: 1,
});

async function request(path, options = {}) {
  const url = new URL(path, location.origin);
  const parts = url.pathname.split("/").filter(Boolean);
  const id = parts[3];
  const application = applications.find((item) => item.application_id === id);
  const stage = (item) => item.status === `pending_level_${reviewStage}`;

  if (parts.length === 3 && options.method !== "POST") {
    reviewStage = Number(url.searchParams.get("stage"));
    const roomId = url.searchParams.get("room_id");
    const offset = Number(url.searchParams.get("offset") || 0);
    if (roomId !== "room-demo-101" || ![1, 2].includes(reviewStage)) {
      return result(403, { error: { code: "FORBIDDEN" } });
    }
    const queue = applications.filter((item) => item.room_id === roomId && stage(item));
    return result(200, { items: queue.slice(offset, offset + 20), total: queue.length });
  }
  if (!application || !stage(application)) {
    return result(404, { error: { code: "APPLICATION_NOT_FOUND" } });
  }
  if (parts[4] === "events" && !options.method) {
    const offset = Number(url.searchParams.get("offset") || 0);
    const history = events.get(id);
    return result(200, { items: history.slice(offset, offset + 20), total: history.length });
  }
  if (parts.length === 4 && !options.method) return result(200, application);
  if (options.method === "POST" && ["approve", "reject"].includes(parts[4])) {
    const body = JSON.parse(options.body);
    if (body.expected_version !== application.version) {
      return result(409, { error: { code: "STALE_APPLICATION" } });
    }
    if (body.stage !== reviewStage) {
      return result(409, { error: { code: "INVALID_TRANSITION" } });
    }
    if (parts[4] === "reject" && !String(body.reason || "").trim()) {
      return result(422, { error: { code: "INVALID_REQUEST" } });
    }
    application.status = parts[4] === "reject"
      ? "rejected" : reviewStage === 1 ? "pending_level_2" : "approved";
    application.rejection_reason = parts[4] === "reject" ? body.reason : null;
    application.version += 1;
    events.get(id).push({
      at: new Date().toISOString(),
      action: parts[4] === "reject" ? "rejected" : `approved_level_${reviewStage}`,
      reason: application.rejection_reason,
    });
    return result(200, application);
  }
  return result(404, { error: { code: "APPLICATION_NOT_FOUND" } });
}

mountApproverDashboard(document.querySelector("#approver-dashboard"), {
  request,
  roomRequest,
});

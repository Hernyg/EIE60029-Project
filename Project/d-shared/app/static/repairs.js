"use strict";
const $ = (id) => document.getElementById(id);
const STATUS = {
  submitted: "Submitted",
  assigned: "Assigned",
  in_repair: "In repair",
  pending_acceptance: "Awaiting acceptance",
  closed: "Closed",
  cancelled: "Cancelled",
};
const REPORTERS = ["student", "teacher", "dispatcher", "administrator"];
const DISPATCHERS = ["dispatcher", "administrator"];
const limit = 20;
let csrfToken = "";
let me = null;
let offset = 0;
let selectedId = null;
let rooms = new Map();

const hasRole = (names) => me.roles.some((role) => names.includes(role));

function showError(message) {
  $("error").textContent = message;
  $("error").hidden = !message;
}

function showNotice(message) {
  $("notice").textContent = message;
  $("notice").hidden = !message;
}

async function api(path, options = {}) {
  const headers = { ...options.headers };
  if (options.body) headers["Content-Type"] = "application/json";
  if (options.method === "POST") headers["X-CSRF-Token"] = csrfToken;
  const response = await fetch(path, { ...options, headers, credentials: "same-origin", cache: "no-store" });
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    const error = new Error(data.error?.message || "Unable to complete the request. Please try again.");
    error.status = response.status;
    error.code = data.error?.code;
    if (response.status === 401) window.location.assign("/");
    throw error;
  }
  return response.status === 204 ? null : response.json();
}

function formatTime(value) {
  if (!value) return "";
  return new Date(value).toLocaleString("en-GB", { timeZone: "Asia/Shanghai", dateStyle: "medium", timeStyle: "short" });
}

function cell(row, value) {
  const td = document.createElement("td");
  td.textContent = value ?? "";
  row.append(td);
  return td;
}

function badge(status) {
  const span = document.createElement("span");
  span.className = `badge badge-${status}`;
  span.textContent = STATUS[status] || status;
  return span;
}

function roomLabel(id) {
  return rooms.get(id) || id;
}

async function loadRooms() {
  const data = await api("/api/v1/rooms?limit=100&offset=0");
  rooms = new Map(data.items.map((room) => [room.id, `${room.name} (${room.building})`]));
  const select = $("report-room");
  select.replaceChildren();
  for (const [id, label] of rooms) {
    const option = document.createElement("option");
    option.value = id;
    option.textContent = label;
    select.append(option);
  }
}

async function loadTickets() {
  $("loading").hidden = false;
  $("refresh").disabled = true;
  $("previous").disabled = true;
  $("next").disabled = true;
  $("tickets").replaceChildren();
  showError("");
  try {
    const params = new URLSearchParams({ limit, offset });
    if ($("status-filter").value) params.set("status", $("status-filter").value);
    const data = await api(`/api/v1/repairs/tickets?${params}`);
    for (const ticket of data.items) {
      const row = document.createElement("tr");
      cell(row, ticket.id);
      cell(row, roomLabel(ticket.room_id));
      cell(row, "").append(badge(ticket.status));
      cell(row, formatTime(ticket.created_at));
      cell(row, ticket.description.length > 80 ? `${ticket.description.slice(0, 80)}…` : ticket.description);
      const view = document.createElement("button");
      view.className = "secondary";
      view.textContent = "View";
      view.setAttribute("aria-label", `View ticket ${ticket.id}`);
      view.addEventListener("click", () => showTicket(ticket.id));
      cell(row, "").append(view);
      $("tickets").append(row);
    }
    $("empty").hidden = data.items.length !== 0;
    $("count").textContent = `${data.total} ticket${data.total === 1 ? "" : "s"} · Times in Shanghai time`;
    $("page-number").textContent = `Page ${Math.floor(offset / limit) + 1}`;
    $("previous").disabled = offset === 0;
    $("next").disabled = offset + data.items.length >= data.total;
  } catch (error) {
    $("empty").hidden = true;
    $("count").textContent = "";
    showError(error.message);
  } finally {
    $("loading").hidden = true;
    $("refresh").disabled = false;
  }
}

function addDetail(list, term, value) {
  if (value === null || value === undefined || value === "") return;
  const dt = document.createElement("dt");
  dt.textContent = term;
  const dd = document.createElement("dd");
  if (value instanceof Node) dd.append(value);
  else dd.textContent = value;
  list.append(dt, dd);
}

async function showTicket(id) {
  showError("");
  try {
    const ticket = await api(`/api/v1/repairs/tickets/${encodeURIComponent(id)}`);
    selectedId = ticket.id;
    $("detail-title").textContent = `Ticket ${ticket.id}`;
    const list = $("detail");
    list.replaceChildren();
    addDetail(list, "Status", badge(ticket.status));
    addDetail(list, "Room", roomLabel(ticket.room_id));
    addDetail(list, "Seat", ticket.seat_id);
    addDetail(list, "Problem", ticket.description);
    addDetail(list, "Severity", ticket.severity === "safety_hazard" ? "Safety hazard" : "Normal");
    addDetail(list, "Reported by", ticket.requester_id);
    addDetail(list, "Reported", formatTime(ticket.created_at));
    addDetail(list, "Technician", ticket.technician_id);
    addDetail(list, "Assigned", formatTime(ticket.assigned_at));
    addDetail(list, "Expected completion", formatTime(ticket.expected_completion));
    addDetail(list, "Completion note", ticket.completion_note);
    $("detail-panel").hidden = false;
    const canAssign = hasRole(DISPATCHERS) && ["submitted", "assigned"].includes(ticket.status);
    $("dispatch-form").hidden = !canAssign;
    $("dispatch-submit").textContent = ticket.status === "assigned" ? "Reassign technician" : "Assign technician";
    $("dispatch-technician").value = "";
    $("detail-panel").scrollIntoView({ block: "nearest" });
  } catch (error) {
    showError(error.message);
  }
}

$("report-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  $("report-submit").disabled = true;
  showError("");
  showNotice("");
  try {
    const payload = {
      room_id: $("report-room").value,
      description: $("report-description").value.trim(),
      severity: $("report-severity").value,
    };
    const requester = $("report-requester").value.trim();
    if (requester && hasRole(DISPATCHERS)) payload.requester_id = requester;
    const ticket = await api("/api/v1/repairs/tickets", { method: "POST", body: JSON.stringify(payload) });
    $("report-description").value = "";
    $("report-requester").value = "";
    $("report-severity").value = "normal";
    showNotice(`Fault reported as ticket ${ticket.id}.`);
    offset = 0;
    await loadTickets();
    await showTicket(ticket.id);
  } catch (error) {
    showError(error.message);
  } finally {
    $("report-submit").disabled = false;
  }
});

$("dispatch-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  $("dispatch-submit").disabled = true;
  showError("");
  showNotice("");
  try {
    const ticket = await api(`/api/v1/repairs/tickets/${encodeURIComponent(selectedId)}/dispatch`, {
      method: "POST",
      body: JSON.stringify({ technician_id: $("dispatch-technician").value.trim() }),
    });
    showNotice(`Ticket ${ticket.id} assigned to ${ticket.technician_id}.`);
    await loadTickets();
    await showTicket(ticket.id);
  } catch (error) {
    showError(error.message);
  } finally {
    $("dispatch-submit").disabled = false;
  }
});

$("logout").addEventListener("click", async () => {
  $("logout").disabled = true;
  try {
    await api("/api/v1/auth/logout", { method: "POST" });
  } catch (error) {
    if (error.status !== 401) showError(error.message);
  }
  window.location.assign("/");
});

$("refresh").addEventListener("click", loadTickets);
$("status-filter").addEventListener("change", () => { offset = 0; loadTickets(); });
$("previous").addEventListener("click", () => { offset = Math.max(0, offset - limit); loadTickets(); });
$("next").addEventListener("click", () => { offset += limit; loadTickets(); });

async function start() {
  try {
    csrfToken = (await api("/api/v1/auth/csrf")).csrf_token;
    me = await api("/api/v1/auth/me");
    $("identity").textContent = me.identifier;
    const canReport = hasRole(REPORTERS);
    const seesAll = hasRole(DISPATCHERS);
    $("report-panel").hidden = !canReport;
    $("on-behalf").hidden = !seesAll;
    $("list-title").textContent = seesAll ? "All tickets" : me.roles.includes("technician") && !canReport ? "Assigned to me" : "My tickets";
    $("role-description").textContent = seesAll
      ? "Review reported faults and assign a technician."
      : canReport
        ? "Report a fault in a room and follow its progress."
        : "Tickets assigned to you appear here.";
    try { await loadRooms(); }
    catch (error) { if (canReport) showError(error.message); }
    await loadTickets();
  } catch (error) {
    showError(error.message);
  }
}
start();

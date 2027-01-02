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
const ACTIONS = {
  "M3-M2-COORDINATION": "Classroom coordination required",
  "M3-W-T01": "Fault reported", "M3-W-T02": "Technician assigned", "M3-W-T03": "Technician reassigned",
  "M3-W-T04": "Repair started", "M3-W-T05": "Completion submitted", "M3-W-T06": "Repair accepted",
  "M3-W-T07": "Repair automatically accepted", "M3-W-T08": "Completion rejected",
  "M3-W-T09": "Ticket withdrawn", "M3-W-T10": "Ticket cancelled", "M3-W-T11": "Follow-up reported",
  "M3-RATE": "Repair evaluated", "M3-ESC-1": "Overdue ticket escalated", "M3-OVERRUN": "Repair overdue",
};
const limit = 20;
let csrfToken = "";
let me = null;
let offset = 0;
let selectedId = null;
let conflictToken = null;
let classroomConflictToken = null;
let actionBusy = false;
let listVersion = 0;
let selectionVersion = 0;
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
    error.details = data.error?.details;
    if (response.status === 401) window.location.assign("/");
    if (error.code === "PASSWORD_CHANGE_REQUIRED") window.location.assign("/");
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

function roomLabel(ticket) {
  if (ticket.room?.name && ticket.room?.building) {
    return `${ticket.room.name} (${ticket.room.building})`;
  }
  return rooms.get(ticket.room_id) || ticket.room_id;
}

async function loadRooms() {
  rooms = new Map();
  let roomOffset = 0;
  while (true) {
    const data = await api(`/api/v1/rooms?limit=100&offset=${roomOffset}`);
    for (const room of data.items) rooms.set(room.id, `${room.name} (${room.building})`);
    roomOffset += data.items.length;
    if (!data.items.length || roomOffset >= data.total) break;
  }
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
  const version = ++listVersion;
  const status = $("status-filter").value;
  $("loading").hidden = false;
  $("refresh").disabled = true;
  $("previous").disabled = true;
  $("next").disabled = true;
  $("tickets").replaceChildren();
  showError("");
  try {
    const params = new URLSearchParams({ limit, offset });
    if (status) params.set("status", status);
    const data = await api(`/api/v1/repairs/tickets?${params}`);
    if (version !== listVersion) return;
    for (const ticket of data.items) {
      const row = document.createElement("tr");
      cell(row, ticket.id);
      cell(row, roomLabel(ticket));
      cell(row, "").append(badge(ticket.status));
      cell(row, formatTime(ticket.created_at));
      cell(row, ticket.description.length > 80 ? `${ticket.description.slice(0, 80)}…` : ticket.description);
      const view = document.createElement("button");
      view.className = "secondary";
      view.textContent = "View";
      view.dataset.ticketId = ticket.id;
      view.setAttribute("aria-label", `View ticket ${ticket.id}`);
      view.addEventListener("click", () => showTicket(ticket.id));
      cell(row, "").append(view);
      $("tickets").append(row);
    }
    if (status && selectedId && !data.items.some((ticket) => ticket.id === selectedId)) {
      closeTicket();
    }
    $("empty").hidden = data.items.length !== 0;
    $("count").textContent = `${data.total} ticket${data.total === 1 ? "" : "s"} · Times in Shanghai time`;
    $("page-number").textContent = `Page ${Math.floor(offset / limit) + 1}`;
    $("previous").disabled = offset === 0;
    $("next").disabled = offset + data.items.length >= data.total;
  } catch (error) {
    if (version !== listVersion) return;
    $("empty").hidden = true;
    $("count").textContent = "";
    showError(error.message);
  } finally {
    if (version === listVersion) {
      $("loading").hidden = true;
      $("refresh").disabled = false;
    }
  }
}

async function loadTechnicians() {
  const select = $("dispatch-technician");
  select.replaceChildren();
  const placeholder = document.createElement("option");
  placeholder.value = "";
  placeholder.textContent = "Choose a technician";
  select.append(placeholder);
  let offset = 0;
  while (true) {
    const data = await api(`/api/v1/repair-technicians?limit=100&offset=${offset}`);
    for (const technician of data.items) {
      const option = document.createElement("option");
      option.value = technician.id;
      option.textContent = technician.identifier;
      select.append(option);
    }
    offset += data.items.length;
    if (!data.items.length || offset >= data.total) break;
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

function closeTicket(restoreFocus = false) {
  const panel = $("detail-panel");
  const focusWasInPanel = panel.contains(document.activeElement);
  const view = restoreFocus && $("tickets").querySelector(`button[data-ticket-id="${CSS.escape(selectedId)}"]`);
  selectionVersion++;
  selectedId = null;
  panel.hidden = true;
  resetConflicts();
  if (restoreFocus || focusWasInPanel) (view || $("status-filter")).focus();
}

async function showTicket(id) {
  showError("");
  const version = ++selectionVersion;
  selectedId = id;
  resetConflicts();
  $("detail-panel").hidden = true;
  try {
    const ticket = await api(`/api/v1/repairs/tickets/${encodeURIComponent(id)}`);
    if (version !== selectionVersion) return;
    const status = $("status-filter").value;
    if (status && ticket.status !== status) {
      closeTicket();
      return;
    }
    $("detail-title").textContent = `Ticket ${ticket.id}`;
    const list = $("detail");
    list.replaceChildren();
    addDetail(list, "Status", badge(ticket.status));
    addDetail(list, "Room", roomLabel(ticket));
    addDetail(list, "Seat", ticket.seat_id);
    addDetail(list, "Problem", ticket.description);
    addDetail(list, "Severity", ticket.severity === "safety_hazard" ? "Safety hazard" : "Normal");
    addDetail(list, "Reported by", ticket.requester_id);
    addDetail(list, "Reported", formatTime(ticket.created_at));
    addDetail(list, "Technician", ticket.technician_id);
    addDetail(list, "Assigned", formatTime(ticket.assigned_at));
    addDetail(list, "Expected completion", formatTime(ticket.expected_completion));
    addDetail(list, "Completion note", ticket.completion_note);
    addDetail(list, "Acceptance deadline", formatTime(ticket.acceptance_deadline));
    addDetail(list, "Closure", ticket.closure_reason?.replaceAll("_", " "));
    addDetail(list, "Closed", formatTime(ticket.closed_at));
    addDetail(list, "Escalation level", ticket.escalation_level);
    addDetail(list, "Reopened", ticket.reopen_count);
    addDetail(list, "Occupants", ticket.occupant_decision);
    addDetail(list, "Cancellation reason", ticket.cancel_reason);
    addDetail(list, "Rating", ticket.rating === null ? null : `${ticket.rating}/5`);
    addDetail(list, "Evaluation", ticket.rating_comment);
    addDetail(list, "Previous ticket", ticket.linked_ticket_id);
    $("detail-panel").hidden = false;
    const canAssign = hasRole(DISPATCHERS) && ["submitted", "assigned"].includes(ticket.status);
    $("dispatch-form").hidden = !canAssign;
    $("dispatch-submit").textContent = ticket.status === "assigned" ? "Reassign technician" : "Assign technician";
    $("dispatch-technician").value = "";
    $("dispatch-submit").disabled = canAssign;
    if (canAssign) {
      await loadTechnicians();
      if (version !== selectionVersion) return;
      $("dispatch-submit").disabled = false;
    }
    const requester = ticket.requester_id === me.id;
    const worker = hasRole(["technician"]) && ticket.technician_id === me.id;
    $("start-form").hidden = !(worker && ticket.status === "assigned");
    $("complete-form").hidden = !(worker && ticket.status === "in_repair");
    $("acceptance-actions").hidden = !(requester && ticket.status === "pending_acceptance");
    $("cancel-form").hidden = !(["submitted", "assigned"].includes(ticket.status) && requester ||
      hasRole(["administrator"]) && ["submitted", "assigned", "in_repair"].includes(ticket.status));
    $("rating-form").hidden = !(requester && ticket.status === "closed" && ticket.rating === null);
    $("followup-form").hidden = !(requester && ticket.status === "closed");
    $("occupant-decision").querySelector('[value="remain"]').disabled = ticket.severity === "safety_hazard";
    $("occupant-decision").value = "leave";
    $("expected-completion").value = "";
    for (const form of ["complete-form", "reject-form", "cancel-form", "rating-form", "followup-form"]) $(form).reset();
    $("ticket-history").replaceChildren();
    const events = await api(`/api/v1/repairs/tickets/${encodeURIComponent(id)}/events`);
    if (version !== selectionVersion) return;
    for (const event of events) {
      const item = document.createElement("li");
      const outcome = { allowed: "completed", denied: "not permitted", failed: "failed" }[event.outcome] || event.outcome;
      item.textContent = `${formatTime(event.occurred_at)} · ${event.actor_id || "System"} · ${ACTIONS[event.transition] || "Ticket action"} · ${outcome}${event.to_status ? ` · ${STATUS[event.to_status] || event.to_status}` : ""}${event.detail?.reason ? ` · ${event.detail.reason}` : ""}`;
      $("ticket-history").append(item);
    }
    $("detail-panel").scrollIntoView({ block: "nearest" });
  } catch (error) {
    if (version === selectionVersion) showError(error.message);
  }
}

function resetConflicts() {
  $("classroom-warning").hidden = true;
  $("classroom-reservations").replaceChildren();
  $("classroom-confirmation").hidden = true;
  $("confirm-classroom-cancellations").checked = false;
  classroomConflictToken = null;
  conflictToken = null;
  $("conflict-warning").hidden = true;
  $("conflict-bookings").replaceChildren();
  $("confirm-cancellations").checked = false;
}

// The API remains authoritative for permissions, deadlines and current booking conflicts.
async function act(action, payload) {
  if (actionBusy || !selectedId) return;
  actionBusy = true;
  const ticketId = selectedId;
  const version = selectionVersion;
  const buttons = [...$("detail-panel").querySelectorAll("button:not(#close-detail)")];
  buttons.forEach((button) => { button.disabled = true; });
  showError("");
  showNotice("");
  try {
    const ticket = await api(`/api/v1/repairs/tickets/${encodeURIComponent(ticketId)}/${action}`, {
      method: "POST", body: JSON.stringify(payload || {}),
    });
    showNotice(action === "followup" ? `Follow-up reported as ${ticket.id}.` : "Ticket updated.");
    offset = 0;
    await loadTickets();
    if (version === selectionVersion) await showTicket(ticket.id);
  } catch (error) {
    if (version !== selectionVersion) return;
    if (action === "start" && [
      "CLASSROOM_COORDINATION_REQUIRED", "CLASSROOM_CONFIRMATION_REQUIRED",
    ].includes(error.code)) {
      resetConflicts();
      classroomConflictToken = error.details?.classroom_conflict_token || null;
      $("classroom-confirmation").hidden = !classroomConflictToken;
      $("classroom-manual-guidance").hidden = Boolean(classroomConflictToken);
      $("classroom-guidance").textContent = classroomConflictToken
        ? "Confirm the listed classroom cancellations to continue. The room is protected and the repair has not started."
        : error.details?.room_protected
          ? "Repair has not started. Room protection remains active while these classroom bookings are resolved."
          : "Repair has not started and no bookings were cancelled. Resolve these classroom bookings first.";
      const applications = error.details?.classroom_applications || error.details?.classroom_reservations || [];
      for (const reservation of applications) {
        const item = document.createElement("li");
        item.textContent = `${reservation.application_id || reservation.source_record_id} · ${formatTime(reservation.starts_at)} – ${formatTime(reservation.ends_at)}`;
        $("classroom-reservations").append(item);
      }
      $("classroom-warning").hidden = false;
    }
    if (action === "start" && error.code === "CONFLICTS_REQUIRE_CONFIRMATION") {
      resetConflicts();
      conflictToken = error.details?.conflict_token || null;
      for (const booking of error.details?.bookings || []) {
        const item = document.createElement("li");
        item.textContent = `${booking.booking_id} · ${booking.seat_id || booking.room_id || "Room booking"} · ${formatTime(booking.starts_at)}${booking.ends_at ? ` – ${formatTime(booking.ends_at)}` : ""}`;
        $("conflict-bookings").append(item);
      }
      $("conflict-warning").hidden = false;
    }
    if (error.code === "CLASSROOM_CONFLICTS_CHANGED" && selectedId === ticketId) {
      resetConflicts();
    }
    if (error.code === "CLASSROOM_CANCELLATION_PENDING" && selectedId === ticketId) {
      resetConflicts();
      const reference = error.details?.operation_id;
      showError(reference ? `${error.message} Operation ID ${reference}.` : error.message);
    } else {
      showError(error.message);
    }
  } finally {
    actionBusy = false;
    buttons.forEach((button) => { button.disabled = false; });
  }
}

$("start-form").addEventListener("submit", (event) => {
  event.preventDefault();
  if (conflictToken && !$("confirm-cancellations").checked) {
    showError("Confirm cancellation of the listed bookings, or leave the repair unstarted.");
    return;
  }
  if (classroomConflictToken && !$("confirm-classroom-cancellations").checked) {
    showError("Confirm the listed classroom cancellations, or leave the repair unstarted.");
    return;
  }
  act("start", {
    expected_completion: `${$("expected-completion").value}:00+08:00`,
    occupant_decision: $("occupant-decision").value,
    confirm_cancellations: Boolean(conflictToken && $("confirm-cancellations").checked),
    conflict_token: conflictToken,
    confirm_classroom_cancellations: Boolean(classroomConflictToken && $("confirm-classroom-cancellations").checked),
    classroom_conflict_token: classroomConflictToken,
  });
});
for (const id of ["expected-completion", "occupant-decision"]) $(id).addEventListener("input", resetConflicts);
const forms = {
  "complete-form": ["complete", () => ({ note: $("completion-note").value.trim() })],
  "reject-form": ["reject", () => ({ reason: $("rejection-reason").value.trim() })],
  "cancel-form": ["cancel", () => ({ reason: $("cancellation-reason").value.trim() })],
  "rating-form": ["rating", () => ({ rating: Number($("rating-value").value), comment: $("rating-comment").value.trim() || null })],
  "followup-form": ["followup", () => ({ description: $("followup-description").value.trim() })],
};
for (const [id, [action, payload]] of Object.entries(forms)) {
  $(id).addEventListener("submit", (event) => { event.preventDefault(); act(action, payload()); });
}
$("accept-repair").addEventListener("click", () => act("accept", {}));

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
  const version = selectionVersion;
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
    if (version === selectionVersion) await showTicket(ticket.id);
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
$("close-detail").addEventListener("click", () => closeTicket(true));
$("status-filter").addEventListener("change", () => { offset = 0; loadTickets(); });
$("previous").addEventListener("click", () => { offset = Math.max(0, offset - limit); loadTickets(); });
$("next").addEventListener("click", () => { offset += limit; loadTickets(); });

async function start() {
  try {
    csrfToken = (await api("/api/v1/auth/csrf")).csrf_token;
    me = await api("/api/v1/auth/me");
    $("identity").textContent = me.identifier;
    $("rooms-link").hidden = !me.permissions.includes("catalogue.room.read");
    $("bookings-link").hidden = !hasRole(["student", "teacher", "administrator"]) &&
      !me.permissions.includes("reservations.operations.read");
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
    if (canReport) {
      try { await loadRooms(); }
      catch (error) { showError(error.message); }
    }
    await loadTickets();
  } catch (error) {
    showError(error.message);
  }
}
start();

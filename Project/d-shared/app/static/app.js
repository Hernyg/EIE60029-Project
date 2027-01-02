"use strict";
const $ = (id) => document.getElementById(id);
const administrationLink = document.createElement("a");
administrationLink.href = "/admin";
administrationLink.textContent = "Administration";
administrationLink.hidden = true;
$("identity").before(administrationLink);
let csrfToken = "";
let offset = 0;
const limit = 20;
const weekdays = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"];

function showError(message) {
  $("error").textContent = message;
  $("error").hidden = !message;
}

function showLogin() {
  $("password-form").reset();
  $("password-panel").hidden = true;
  $("login-panel").hidden = false;
  $("rooms-panel").hidden = true;
  $("account").hidden = true;
  $("rooms").replaceChildren();
  $("identity").textContent = "";
  $("password").value = "";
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
    throw error;
  }
  return response.status === 204 ? null : response.json();
}

function cell(row, value) {
  const td = document.createElement("td");
  td.textContent = value;
  row.append(td);
  return td;
}

async function loadRooms() {
  $("loading").hidden = false;
  $("refresh").disabled = true;
  $("previous").disabled = true;
  $("next").disabled = true;
  $("rooms").replaceChildren();
  showError("");
  try {
    const data = await api(`/api/v1/rooms?limit=${limit}&offset=${offset}`);
    for (const room of data.items) {
      const row = document.createElement("tr");
      const name = cell(row, room.name);
      const number = document.createElement("small");
      number.textContent = `Room ${room.number}`;
      name.append(number);
      cell(row, room.building);
      cell(row, room.ownership === "university" ? "University-wide" : room.department_id);
      const hours = cell(row, "");
      for (const day of weekdays) {
        const line = document.createElement("div");
        const intervals = room.opening_hours[day] || [];
        line.textContent = `${day.slice(0, 3)}: ${intervals.map((h) => `${h.opens}–${h.closes}`).join(", ") || "Closed"}`;
        hours.append(line);
      }
      cell(row, room.booking_modes.map((m) => m === "seat" ? "Individual seats" : "Whole room").join(", "));
      $("rooms").append(row);
    }
    $("empty").hidden = data.items.length !== 0;
    $("count").textContent = `${data.total} rooms · Opening hours in Shanghai time`;
    $("page-number").textContent = `Page ${Math.floor(offset / limit) + 1}`;
    $("previous").disabled = offset === 0;
    $("next").disabled = offset + data.items.length >= data.total;
  } catch (error) {
    $("empty").hidden = true;
    $("count").textContent = "";
    if (error.status === 401) {
      showLogin();
      showError("Your session ended. Log in again.");
    } else showError(error.message);
  } finally {
    $("loading").hidden = true;
    $("refresh").disabled = false;
  }
}

async function showAccount() {
  const me = await api("/api/v1/auth/me");
  const canReadRooms = me.permissions.includes("catalogue.room.read");
  if (!me.password_change_required && !canReadRooms && me.roles.includes("technician")) {
    window.location.replace($("repairs-link").href);
    return;
  }
  $("identity").textContent = me.identifier;
  administrationLink.hidden = me.password_change_required ||
    !me.permissions?.some((permission) => ["catalogue.manage", "rbac.roles.manage"].includes(permission));
  $("login-panel").hidden = true;
  $("account").hidden = false;
  $("repairs-link").hidden = me.password_change_required;
  $("bookings-link").hidden = me.password_change_required ||
    !(me.roles.some(role => ["student", "teacher", "administrator"].includes(role)) ||
      me.permissions.includes("reservations.operations.read"));
  $("classrooms-link").hidden = me.password_change_required
    || !me.permissions.includes("classroom.application.submit");
  $("classroom-approvals-link").hidden = me.password_change_required
    || !me.permissions.includes("classroom.approval.decide");
  $("rooms-panel").hidden = me.password_change_required;
  $("password-panel").hidden = !me.password_change_required;
  if (me.password_change_required) {
    $("identifier").value = me.identifier;
    $("current-password").focus();
    return;
  }
  offset = 0;
  await loadRooms();
}

$("login-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  $("login").disabled = true;
  $("notice").hidden = true;
  showError("");
  try {
    await api("/api/v1/auth/login", { method: "POST", body: JSON.stringify({
      identifier: $("identifier").value, password: $("password").value, transport: "cookie"
    }) });
    $("password").value = "";
    await showAccount();
  } catch (error) { showError(error.message); }
  finally { $("login").disabled = false; }
});

$("password-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  $("save-password").disabled = true;
  showError("");
  try {
    await api("/api/v1/auth/password", { method: "POST", body: JSON.stringify({
      current_password: $("current-password").value, new_password: $("new-password").value
    }) });
    csrfToken = "";
    await start();
    showLogin();
    $("notice").textContent = "Password changed. Log in with your new password.";
    $("notice").hidden = false;
  } catch (error) {
    if (error.status === 401) showLogin();
    showError(error.message);
  } finally {
    $("save-password").disabled = false;
  }
});

$("logout").addEventListener("click", async () => {
  $("logout").disabled = true;
  try {
    try { await api("/api/v1/auth/logout", { method: "POST" }); }
    catch (error) { if (error.status !== 401) throw error; }
    showLogin();
    $("identifier").value = "";
    showError("");
    csrfToken = (await api("/api/v1/auth/csrf")).csrf_token;
  } catch (error) { showError(error.message); }
  finally { $("logout").disabled = false; }
});
$("refresh").addEventListener("click", loadRooms);
$("previous").addEventListener("click", () => { offset = Math.max(0, offset - limit); loadRooms(); });
$("next").addEventListener("click", () => { offset += limit; loadRooms(); });

async function start() {
  try {
    csrfToken = (await api("/api/v1/auth/csrf")).csrf_token;
    try { await showAccount(); }
    catch (error) { if (error.status !== 401) throw error; showLogin(); }
  } catch (error) { showError(error.message); }
  finally {
    $("login").disabled = !csrfToken;
    $("identifier").disabled = !csrfToken;
    $("password").disabled = !csrfToken;
  }
}
start();

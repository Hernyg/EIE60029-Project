"use strict";
const byId = (id) => document.getElementById(id);
const roomSelect = byId("room-select");
const seatSelect = byId("seat-select");
const roleSelect = byId("role-select");
const days = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"];
const permissionLabels = {
  "catalogue.room.read": "View the room catalogue",
  "catalogue.manage": "Manage rooms and seats",
  "rbac.roles.manage": "Manage custom roles",
  "audit.events.read": "Read the audit log",
  "reservations.operations.read": "View reservation operations"
};
let rooms = [];
let seats = [];
let roles = [];
let myPermissions = [];

async function api(path, method = "GET", body) {
  const headers = {};
  if (method !== "GET") {
    const csrf = await api("/api/v1/auth/csrf");
    headers["X-CSRF-Token"] = csrf.csrf_token;
  }
  if (body !== undefined) headers["Content-Type"] = "application/json";
  const response = await fetch(path, {
    method, headers, body: JSON.stringify(body), credentials: "same-origin", cache: "no-store"
  });
  if (!response.ok) {
    if (response.status === 401) location.assign("/");
    const data = await response.json().catch(() => ({}));
    throw new Error(data.error?.message || "The request could not be completed.");
  }
  return response.status === 204 ? null : response.json();
}

async function inventory(path) {
  const items = [];
  for (let offset = 0; offset <= 100000; offset += 100) {
    const page = await api(path + "?limit=100&offset=" + offset);
    items.push(...page.items);
    if (page.items.length < 100 || items.length >= page.total) break;
  }
  return items;
}

function report(id, message) {
  const element = byId(id);
  element.textContent = message;
  element.hidden = !message;
}

function onSubmit(id, action) {
  byId(id).addEventListener("submit", async (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    const button = event.submitter;
    const fields = Object.fromEntries(new FormData(form));
    report("error", "");
    report("notice", "");
    button.disabled = true;
    try {
      report("notice", await action(fields, button.value));
    } catch (error) {
      report("error", error.message);
    } finally {
      button.disabled = false;
    }
  });
}

function options(element, items, label, selected = "", emptyLabel = "") {
  const choices = items.map((item) => new Option(label(item), item.id));
  if (emptyLabel) choices.unshift(new Option(emptyLabel, ""));
  element.replaceChildren(...choices);
  if ([...element.options].some((option) => option.value === selected)) element.value = selected;
}

function fill(form, values) {
  for (const [key, value] of Object.entries(values)) form.elements.namedItem(key).value = value;
}

function showSeat() {
  const entry = seats.find((seat) => seat.id === seatSelect.value);
  fill(byId("seat-editor"), { number: entry?.number || "", outlet_type: entry?.outlet_type || "none" });
  byId("seat-save").textContent = entry ? "Save seat" : "Register seat";
  byId("seat-activity").hidden = !entry;
  byId("seat-activity-save").textContent = entry?.active ? "Deactivate seat" : "Activate seat";
}

function displayHours(openingHours) {
  const rows = days.map((day) => {
    const row = document.createElement("div");
    const name = day[0].toUpperCase() + day.slice(1);
    row.className = "day-hours";
    const heading = document.createElement("p");
    heading.textContent = name;
    row.append(heading);
    for (const field of ["opens", "closes"]) {
      const label = document.createElement("label");
      const input = document.createElement("input");
      label.textContent = field === "opens" ? "Opens" : "Closes";
      input.type = "time";
      input.name = day + "-" + field;
      input.value = openingHours[day]?.[0]?.[field] || "";
      input.setAttribute("aria-label", name + " " + field);
      label.append(input);
      row.append(label);
    }
    return row;
  });
  byId("hours-list").replaceChildren(...rows);
}

async function showRoom(selectedSeat = "") {
  const room = rooms.find((item) => item.id === roomSelect.value);
  byId("room-actions").hidden = true;
  if (!room) {
    byId("room-state").textContent = "Register a room to manage its seats.";
    return;
  }
  byId("room-state").textContent = room.active ? "Active room" : "Inactive room";
  byId("room-activity-save").textContent = room.active ? "Deactivate room" : "Activate room";
  byId("hours-editor").hidden = room.active;
  fill(byId("room-labels"), { building: room.building, number: room.number, name: room.name });
  displayHours(room.opening_hours);
  const result = await inventory("/api/v1/admin/rooms/" + encodeURIComponent(room.id) + "/seats");
  if (roomSelect.value !== room.id) return;
  seats = result;
  options(seatSelect, seats, (seat) => seat.number + (seat.active ? "" : " (inactive)"), selectedSeat, "New seat");
  showSeat();
  byId("room-actions").hidden = false;
}

async function loadRooms(selected = "") {
  rooms = await inventory("/api/v1/admin/rooms");
  options(roomSelect, rooms, (room) => room.building + " / " + room.number + " / " + room.name, selected);
  await showRoom();
}

function showRole() {
  const role = roles.find((item) => item.id === roleSelect.value);
  const idField = byId("role-editor").elements.namedItem("role_id");
  byId("role-id-label").hidden = Boolean(role);
  idField.disabled = Boolean(role);
  idField.value = "";
  byId("role-save").textContent = role ? "Save permissions" : "Create role";
  byId("role-members").hidden = !role;
  const current = role?.permissions || [];
  const field = byId("permission-fields");
  field.replaceChildren(...Array.from(new Set([...myPermissions, ...current]), (permission) => {
    const label = document.createElement("label");
    const input = document.createElement("input");
    input.type = "checkbox";
    input.name = "permission";
    input.value = permission;
    input.checked = current.includes(permission);
    input.disabled = !myPermissions.includes(permission);
    label.append(input, permissionLabels[permission] || permission);
    return label;
  }));
  byId("role-save").disabled = current.some((permission) => !myPermissions.includes(permission));
}

async function loadRoles(selected = "") {
  roles = await inventory("/api/v1/admin/roles");
  options(roleSelect, roles, (role) => role.id, selected, "New role");
  showRole();
}

function showDepartment() {
  const form = byId("room-create");
  const needsDepartment = form.elements.namedItem("ownership").value === "department";
  const department = form.elements.namedItem("department_id");
  byId("department-field").hidden = !needsDepartment;
  department.required = needsDepartment;
}

byId("room-create").elements.namedItem("ownership").addEventListener("change", showDepartment);
roomSelect.addEventListener("change", () => showRoom().catch((error) => report("error", error.message)));
seatSelect.addEventListener("change", showSeat);
roleSelect.addEventListener("change", showRole);

onSubmit("room-create", async ({ booking_mode, department_id, ...fields }) => {
  const room = await api("/api/v1/admin/rooms", "POST", {
    ...fields,
    department_id: fields.ownership === "department" ? department_id : null,
    booking_modes: booking_mode === "both" ? ["seat", "whole_room"] : [booking_mode],
    opening_hours: {}
  });
  byId("room-create").reset();
  showDepartment();
  byId("register-room").open = false;
  await loadRooms(room.id);
  return "Room registered as inactive.";
});
onSubmit("room-labels", async (fields) => {
  const room = await api("/api/v1/admin/rooms/" + encodeURIComponent(roomSelect.value), "PATCH", fields);
  await loadRooms(room.id);
  return "Room labels saved.";
});
onSubmit("room-hours", async (fields) => {
  const hours = {};
  for (const day of days) {
    const opens = fields[day + "-opens"];
    const closes = fields[day + "-closes"];
    if (!opens && !closes) continue;
    if (!opens || !closes || opens >= closes) throw new Error("Enter a closing time after opening.");
    hours[day] = [{ opens, closes }];
  }
  const room = await api("/api/v1/admin/rooms/" + encodeURIComponent(roomSelect.value) + "/opening-hours",
    "PUT", { opening_hours: hours });
  await loadRooms(room.id);
  return "Opening hours saved.";
});
onSubmit("room-activity", async () => {
  const current = rooms.find((room) => room.id === roomSelect.value);
  const room = await api("/api/v1/admin/rooms/" + encodeURIComponent(current.id) + "/active",
    "PUT", { active: !current.active });
  await loadRooms(room.id);
  return room.active ? "Room activated." : "Room deactivated.";
});
onSubmit("seat-editor", async (fields) => {
  const updating = Boolean(seatSelect.value);
  const seat = updating
    ? await api("/api/v1/admin/seats/" + encodeURIComponent(seatSelect.value), "PATCH", fields)
    : await api("/api/v1/admin/rooms/" + encodeURIComponent(roomSelect.value) + "/seats", "POST", fields);
  await showRoom(seat.id);
  return updating ? "Seat saved." : "Seat registered as inactive.";
});
onSubmit("seat-activity", async () => {
  const current = seats.find((seat) => seat.id === seatSelect.value);
  const seat = await api("/api/v1/admin/seats/" + encodeURIComponent(current.id) + "/active",
    "PUT", { active: !current.active });
  await showRoom(seat.id);
  return seat.active ? "Seat activated." : "Seat deactivated.";
});
onSubmit("role-editor", async (fields) => {
  const id = roleSelect.value;
  const permissions = new FormData(byId("role-editor")).getAll("permission");
  const role = id
    ? await api("/api/v1/admin/roles/" + encodeURIComponent(id) + "/permissions", "PUT", { permissions })
    : await api("/api/v1/admin/roles", "POST", { id: fields.role_id, permissions });
  await loadRoles(role.id);
  return id ? "Permissions saved." : "Role created.";
});
onSubmit("role-members", async ({ user_id }, method) => {
  await api("/api/v1/admin/roles/" + encodeURIComponent(roleSelect.value)
    + "/members/" + encodeURIComponent(user_id.trim()), method);
  return method === "PUT" ? "Role assigned." : "Role removed.";
});

async function initialize() {
  const identity = await api("/api/v1/auth/me");
  myPermissions = identity.permissions;
  if (myPermissions.includes("catalogue.manage")) {
    await loadRooms();
    byId("catalogue").hidden = false;
    byId("catalogue-link").hidden = false;
  }
  if (myPermissions.includes("rbac.roles.manage")) {
    await loadRoles();
    byId("roles").hidden = false;
    byId("roles-link").hidden = false;
  }
}

initialize().catch((error) => report("error", error.message));

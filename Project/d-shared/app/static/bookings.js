"use strict";
const $ = (id) => document.getElementById(id);
const ZONE = "Asia/Shanghai";
const OFFSET = "+08:00"; // Shanghai has no daylight saving time
const BOOKING_WINDOW_MS = 72 * 3600000; // M1_BOOKING_WINDOW_HOURS; M1 still enforces it
const WEEKDAYS = ["sunday", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday"];
const limit = 10;
let csrfToken = "";
let offset = 0;
let me = null;
let rooms = new Map();
let pending = null; // The last booking request with an uncertain outcome.
let rebooking = null;
let banned = false; // set from M1 standing; M1 still enforces the ban

const OUTLETS = { fixed: "Fixed outlet", power_track: "Power track", none: "No outlet" };
const STATUSES = { upcoming: "Upcoming", checked_in: "Checked in", completed: "Completed", cancelled: "Cancelled", no_show: "No-show" };
const REASONS = {
  M1_BOOKING: "Booked",
  M2_APPROVAL: "Room reserved for an approved booking",
  M3_REPAIR: "Room closed for repair",
  ROOM_CLOSED: "Room closed at this time",
  SEAT_INACTIVE: "Out of service",
  DEPARTMENT_NOT_ALLOWED: "Reserved for another department",
  DEPARTMENT_UNKNOWN: "Your department is not recorded",
  OUTSIDE_BOOKING_WINDOW: "Outside the 72-hour booking window",
};
const MESSAGES = {
  INVALID_DURATION: "Bookings last 1 to 4 whole hours.",
  INVALID_START_TIME: "Bookings start at :00, :15, :30 or :45.",
  OUTSIDE_BOOKING_WINDOW: "You can book from now up to 72 hours ahead.",
  OUTSIDE_OPENING_HOURS: "The room is closed for part of that time.",
  DEPARTMENT_NOT_ALLOWED: "This room is reserved for another department.",
  DEPARTMENT_UNKNOWN: "Your department is not recorded, so department rooms cannot be booked.",
  BOOKING_OVERLAP: "You already have a booking during that time.",
  ACTIVE_BOOKING_LIMIT: "You already hold 2 active bookings. Cancel one before booking another.",
  ALLOWANCE_EXCEEDED: "This booking would take you over 8 hours of seat time in 24 hours. Choose a shorter or later time.",
  SEAT_UNAVAILABLE: "That seat is no longer available. Search again to see free seats.",
  SEAT_RESTRICTED: "The room is unavailable for that time.",
  CANCEL_WINDOW_CLOSED: "This booking can no longer be cancelled.",
  INVALID_CHECK_IN_CODE: "That room code is not valid today. Use the code shown in the room.",
  CHECK_IN_LOCKED: "Too many wrong room codes for this booking. Ask staff in the room for help.",
  CHECK_IN_NOT_OPEN: "Check-in opens 10 minutes before your booking starts.",
  CHECK_IN_CLOSED: "Check-in closed 15 minutes after the start, so the seat was released.",
  NOT_CHECKED_IN: "Check in before checking out, or cancel the booking.",
  CHECK_IN_UNAVAILABLE: "Check-in is not available right now. Please try again shortly.",
  BOOKING_BANNED: "You can't make new bookings while a no-show ban is active.",
  RESERVATIONS_UNAVAILABLE: "The booking service is temporarily unavailable. Please try again shortly.",
};

function showError(message) {
  $("error").textContent = message;
  $("error").hidden = !message;
  if (message) $("notice").hidden = true;
}

function showNotice(message) {
  $("notice").textContent = message;
  $("notice").hidden = !message;
  if (message) $("error").hidden = true;
}

async function api(path, options = {}) {
  const headers = { ...options.headers };
  if (options.body) headers["Content-Type"] = "application/json";
  if (options.method === "POST") headers["X-CSRF-Token"] = csrfToken;
  const response = await fetch(path, { ...options, headers, credentials: "same-origin", cache: "no-store" });
  if (response.status === 401) {
    window.location.assign("/");
    throw Object.assign(new Error("Your session ended. Log in again."), { status: 401 });
  }
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    const code = data.error?.code;
    const error = new Error(MESSAGES[code] || data.error?.message || "Unable to complete the request. Please try again.");
    error.status = response.status;
    error.code = code;
    throw error;
  }
  return response.status === 204 ? null : response.json();
}

// ---- time helpers (all display in Shanghai time) ---------------------------------------
function parts(date) {
  const values = {};
  for (const p of new Intl.DateTimeFormat("en-GB", {
    timeZone: ZONE, year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hourCycle: "h23",
  }).formatToParts(date)) values[p.type] = p.value;
  return { day: `${values.year}-${values.month}-${values.day}`, minute: Number(values.hour) * 60 + Number(values.minute) };
}

function dayLabel(day) {
  return new Intl.DateTimeFormat("en-GB", { timeZone: ZONE, weekday: "short", day: "numeric", month: "short" })
    .format(new Date(`${day}T12:00:00${OFFSET}`));
}

function weekday(day) {
  return WEEKDAYS[new Date(`${day}T12:00:00${OFFSET}`).getUTCDay()];
}

function clock(value) {
  return new Intl.DateTimeFormat("en-GB", { timeZone: ZONE, hour: "2-digit", minute: "2-digit", hourCycle: "h23" })
    .format(new Date(value));
}

function period(starts, ends) {
  return `${dayLabel(parts(new Date(starts)).day)}, ${clock(starts)}–${clock(ends)}`;
}

function hhmm(minute) {
  return `${String(Math.floor(minute / 60)).padStart(2, "0")}:${String(minute % 60).padStart(2, "0")}`;
}

function at(day, minute) {
  return `${day}T${hhmm(minute)}:00${OFFSET}`;
}

function minutes(text) {
  const [h, m] = text.split(":").map(Number);
  return h * 60 + m;
}

// ---- search form -------------------------------------------------------------------------
function option(select, value, label) {
  const item = document.createElement("option");
  item.value = value;
  item.textContent = label;
  select.append(item);
  return item;
}

function fillDays() {
  const today = parts(new Date()).day;
  $("day").replaceChildren();
  for (let i = 0; i < 4; i += 1) {
    const day = parts(new Date(Date.now() + i * 86400000)).day;
    option($("day"), day, `${i === 0 && day === today ? "Today, " : ""}${dayLabel(day)}`);
  }
}

function fillStarts() {
  const previous = $("start").value;
  const room = rooms.get($("room").value);
  const day = $("day").value;
  const now = parts(new Date());
  $("start").replaceChildren();
  // Quarter-hour starts that leave room for at least one hour before closing and lie inside
  // the booking window (EIE-85). M1 still enforces the window on search and on booking.
  const latest = Date.now() + BOOKING_WINDOW_MS;
  const starts = [];
  let beyondWindow = false;
  for (const interval of room?.opening_hours[weekday(day)] || []) {
    for (let m = 0; m < 24 * 60; m += 15) {
      const fits = m >= minutes(interval.opens) && m + 60 <= minutes(interval.closes);
      const future = day !== now.day || m > now.minute;
      const inWindow = new Date(at(day, m)).getTime() <= latest;
      if (fits && future && !inWindow) beyondWindow = true;
      if (fits && future && inWindow && !starts.includes(m)) starts.push(m);
    }
  }
  starts.sort((a, b) => a - b);
  for (const m of starts) option($("start"), String(m), hhmm(m));
  if (starts.length === 0) option($("start"), "", beyondWindow ? "More than 72 hours ahead" : "Closed").disabled = true;
  if (previous !== "" && starts.includes(Number(previous))) $("start").value = previous;
  $("start").disabled = starts.length === 0;
  $("search").disabled = starts.length === 0 || banned;
}

function selection() {
  const day = $("day").value;
  const start = Number($("start").value);
  const ends = new Date(new Date(at(day, start)).getTime() + Number($("duration").value) * 3600000);
  return { room: $("room").value, starts_at: at(day, start), ends_at: ends.toISOString().replace(".000Z", "Z") };
}

function seatLabel(seat) {
  return `Seat ${seat.number}`;
}

async function search() {
  const chosen = selection();
  const params = new URLSearchParams({ room_id: chosen.room, starts_at: chosen.starts_at, ends_at: chosen.ends_at });
  if ($("outlet").value) params.set("outlet_type", $("outlet").value);
  $("search").disabled = true;
  showError("");
  try {
    const data = await api(`/api/v1/reservations/availability?${params}`);
    $("seats").replaceChildren();
    for (const seat of data.seats) {
      const row = document.createElement("tr");
      const name = cell(row, seatLabel(seat));
      const id = document.createElement("small");
      id.textContent = seat.id;
      name.append(id);
      cell(row, OUTLETS[seat.outlet_type] || seat.outlet_type);
      const state = cell(row, "");
      const reasons = [...new Set(seat.reasons.map((r) => REASONS[r.source] || r.source))];
      state.append(badge(seat.reservable ? "Available" : reasons.join(" · "), seat.reservable ? "ok" : "off"));
      const action = cell(row, "");
      if (seat.reservable) {
        const button = document.createElement("button");
        button.textContent = "Book";
        button.setAttribute("aria-label", `Book ${seatLabel(seat)}`);
        button.addEventListener("click", () => book(seat, data, button));
        action.append(button);
      }
      $("seats").append(row);
    }
    const free = data.seats.filter((s) => s.reservable).length;
    const room = rooms.get(chosen.room);
    $("summary").textContent = `${free} of ${data.seats.length} seats free · ${room.name} · ${period(data.starts_at, data.ends_at)}`;
    $("no-seats").hidden = data.seats.length !== 0;
    $("results").hidden = false;
  } catch (error) {
    $("results").hidden = true;
    showError(error.message);
  } finally {
    $("search").disabled = $("start").disabled || banned;
  }
}

function newKey() {
  if (crypto.randomUUID) return crypto.randomUUID();
  return [...crypto.getRandomValues(new Uint8Array(16))].map((b) => b.toString(16).padStart(2, "0")).join("");
}

async function submitBooking(path, payload) {
  const body = JSON.stringify(payload);
  // A retry after a lost response reuses the key, so M1 returns the original booking.
  if (!pending || pending.path !== path || pending.body !== body) pending = { path, body, key: newKey() };
  try {
    const result = await api(path, {
      method: "POST", body, headers: { "Idempotency-Key": pending.key },
    });
    pending = null;
    return result;
  } catch (error) {
    if (error.status >= 400 && error.status < 500) pending = null;
    throw error;
  }
}

async function book(seat, slot, button) {
  button.disabled = true;
  showError("");
  try {
    const booking = await submitBooking("/api/v1/reservations/bookings", {
      seat_id: seat.id, starts_at: slot.starts_at, ends_at: slot.ends_at,
    });
    offset = 0;
    showNotice(`Booked ${seatLabel(seat)} in ${roomName(booking.room_id)}, ${period(booking.starts_at, booking.ends_at)}. Booking ${booking.id}.`);
    await Promise.all([search(), loadBookings()]);
  } catch (error) {
    button.disabled = false;
    showError(error.message);
  }
}

// ---- my bookings -------------------------------------------------------------------------
function cell(row, value) {
  const td = document.createElement("td");
  td.textContent = value;
  row.append(td);
  return td;
}

function badge(text, tone) {
  const span = document.createElement("span");
  span.className = `badge ${tone}`;
  span.textContent = text;
  return span;
}

function roomName(id) {
  return rooms.get(id)?.name || id;
}

function cancelNote(booking) {
  if (booking.status === "no_show") return "Not checked in within 15 minutes; the seat was released";
  if (booking.status === "checked_in" && booking.checked_in_at) return `Checked in at ${clock(booking.checked_in_at)}`;
  if (booking.cancel_reason === "user") return "Cancelled by you";
  if (booking.cancelled_by_source_module === "M3_REPAIR") return "Cancelled: room closed for repair";
  if (booking.cancelled_by_source_module === "M2_APPROVAL") return "Cancelled: room reserved for an approved booking";
  return "";
}

const TONES = { upcoming: "ok", checked_in: "ok", completed: "muted", cancelled: "off", no_show: "off" };
const CANCEL_GRACE_MS = 15 * 60000; // M1_CANCEL_GRACE_MINUTES; M1 still enforces it
const CHECK_IN_OPENS_MS = 10 * 60000; // M1_CHECK_IN_OPENS_MINUTES; M1 still enforces it
const NO_SHOW_MS = 15 * 60000; // M1_NO_SHOW_AFTER_MINUTES; M1 still enforces it

// M1's sweep runs about once a minute, so for a moment a booking can still read "upcoming"
// after its time; show it by its time instead.
function displayStatus(booking) {
  const now = Date.now();
  if (booking.status === "upcoming" && new Date(booking.ends_at).getTime() <= now) return ["Ended", "muted"];
  if (booking.status === "upcoming" && new Date(booking.starts_at).getTime() <= now) return ["In progress", "ok"];
  return [STATUSES[booking.status] || booking.status, TONES[booking.status] || "muted"];
}

function cancellable(booking) {
  return booking.status === "upcoming" && Date.now() < new Date(booking.starts_at).getTime() + CANCEL_GRACE_MS;
}

function checkInOpen(booking) {
  const starts = new Date(booking.starts_at).getTime();
  const now = Date.now();
  return booking.status === "upcoming" && now >= starts - CHECK_IN_OPENS_MS && now < starts + NO_SHOW_MS;
}

function checkInForm(booking) {
  const form = document.createElement("form");
  form.className = "check-in";
  const input = document.createElement("input");
  input.inputMode = "numeric";
  input.autocomplete = "off";
  input.maxLength = 6;
  input.placeholder = "Room code";
  input.required = true;
  input.setAttribute("aria-label", `Room code for booking ${booking.id}`);
  const button = document.createElement("button");
  button.type = "submit";
  button.textContent = "Check in";
  form.append(input, button);
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    button.disabled = true;
    showError("");
    try {
      await api(`/api/v1/reservations/bookings/${encodeURIComponent(booking.id)}/check-in`, {
        method: "POST", body: JSON.stringify({ code: input.value.trim() }),
      });
      showNotice(`Checked in to ${booking.seat_id}. Enjoy your study session.`);
      await loadBookings();
    } catch (error) {
      button.disabled = false;
      showError(error.message);
    }
  });
  return form;
}

function checkoutButton(booking) {
  const button = document.createElement("button");
  button.className = "secondary";
  button.textContent = "Check out";
  button.setAttribute("aria-label", `Check out of booking ${booking.id}`);
  let armed = false;
  button.addEventListener("click", async () => {
    if (!armed) {
      armed = true;
      button.textContent = "Confirm check-out";
      return;
    }
    button.disabled = true;
    showError("");
    try {
      await api(`/api/v1/reservations/bookings/${encodeURIComponent(booking.id)}/checkout`, { method: "POST", body: "{}" });
      showNotice(`Checked out of ${booking.seat_id}. The seat is free for others.`);
      await loadBookings();
      if (!$("results").hidden) await search();
    } catch (error) {
      button.disabled = false;
      showError(error.message);
    }
  });
  return button;
}

async function loadBookings() {
  $("loading").hidden = false;
  $("refresh").disabled = true;
  $("previous").disabled = true;
  $("next").disabled = true;
  const params = new URLSearchParams({ limit, offset });
  if ($("status-filter").value) params.set("status", $("status-filter").value);
  try {
    const data = await api(`/api/v1/reservations/bookings?${params}`);
    $("bookings").replaceChildren();
    for (const booking of data.items) {
      const row = document.createElement("tr");
      cell(row, booking.id);
      const seat = cell(row, booking.seat_id);
      const room = document.createElement("small");
      room.textContent = roomName(booking.room_id);
      seat.append(room);
      cell(row, period(booking.starts_at, booking.ends_at));
      const status = cell(row, "");
      const [label, tone] = displayStatus(booking);
      status.append(badge(label, tone));
      const note = cancelNote(booking);
      if (note) {
        const small = document.createElement("small");
        small.textContent = note;
        status.append(small);
      }
      const action = cell(row, "");
      if (checkInOpen(booking)) action.append(checkInForm(booking));
      if (booking.status === "checked_in") action.append(checkoutButton(booking));
      if (cancellable(booking)) action.append(cancelButton(booking));
      action.append(rebookButton(booking));
      $("bookings").append(row);
    }
    $("empty").hidden = data.items.length !== 0;
    $("count").textContent = `${data.total} booking${data.total === 1 ? "" : "s"}`;
    $("page-number").textContent = `Page ${Math.floor(offset / limit) + 1}`;
    $("previous").disabled = offset === 0;
    $("next").disabled = offset + data.items.length >= data.total;
  } catch (error) {
    showError(error.message);
  } finally {
    $("loading").hidden = true;
    $("refresh").disabled = false;
  }
}

function cancelButton(booking) {
  const button = document.createElement("button");
  button.className = "secondary";
  button.textContent = "Cancel";
  button.setAttribute("aria-label", `Cancel booking ${booking.id}`);
  let armed = false;
  button.addEventListener("click", async () => {
    if (!armed) {
      armed = true;
      button.textContent = "Confirm cancel";
      button.classList.add("danger");
      return;
    }
    button.disabled = true;
    showError("");
    try {
      await api(`/api/v1/reservations/bookings/${encodeURIComponent(booking.id)}/cancel`, { method: "POST", body: "{}" });
      showNotice(`Cancelled booking ${booking.id}.`);
      await loadBookings();
      if (!$("results").hidden) await search();
    } catch (error) {
      button.disabled = false;
      showError(error.message);
    }
  });
  return button;
}

// ---- no-show standing and bans (EIE-73, M1-R11, P-13) ------------------------------------
async function loadStanding() {
  const data = await api("/api/v1/reservations/me/standing");
  const box = $("standing");
  banned = Boolean(data.ban);
  if (banned) {
    const ends = new Date(data.ban.ends_at);
    box.textContent = `You can't make new bookings until ${dayLabel(parts(ends).day)}, ${clock(ends)}, because of ${data.ban.marks_in_window} no-shows in 30 days. Your existing bookings are kept.`;
    box.className = "standing banned";
    $("search").disabled = true;
  } else if (data.violations_in_window > 0) {
    const n = data.violations_in_window;
    box.textContent = `You have ${n} no-show${n === 1 ? "" : "s"} in the last 30 days. 3 no-shows lead to a 7-day booking ban, so check in or cancel in time.`;
    box.className = "standing warning";
  }
  box.hidden = !data.ban && data.violations_in_window === 0;
}

// ---- administrators: today's room codes for the room displays (P-07 proposal) --------------
async function showRoomCodes() {
  $("codes-panel").hidden = false;
  const data = await api("/api/v1/rooms?limit=100");
  $("codes").replaceChildren();
  const cells = [];
  for (const room of data.items.filter((r) => r.booking_modes.includes("seat"))) {
    const row = document.createElement("tr");
    const name = cell(row, room.name);
    const small = document.createElement("small");
    small.textContent = room.building;
    name.append(small);
    const value = cell(row, "…");
    value.className = "room-code";
    $("codes").append(row);
    cells.push([room, value]);
  }
  await Promise.all(cells.map(async ([room, value]) => {
    try {
      const result = await api(`/api/v1/reservations/rooms/${encodeURIComponent(room.id)}/check-in-code`);
      value.textContent = result.code;
      $("codes-date").textContent = `Codes for ${dayLabel(result.date)} · they change at midnight, Shanghai time`;
    } catch (error) {
      value.textContent = "Unavailable";
      showError(error.message);
    }
  }));
}

function rebookButton(booking) {
  const button = document.createElement("button");
  button.className = "secondary";
  button.textContent = "Rebook";
  button.setAttribute("aria-label", `Rebook ${booking.id}`);
  button.addEventListener("click", () => {
    rebooking = booking;
    $("rebook-form").reset();
    $("rebook-seat").textContent = `${booking.seat_id} · ${roomName(booking.room_id)}`;
    $("rebook-error").hidden = true;
    $("rebook-dialog").showModal();
  });
  return button;
}

$("rebook-cancel").addEventListener("click", () => $("rebook-dialog").close());
$("rebook-dialog").addEventListener("cancel", (event) => {
  if ($("rebook-submit").disabled) event.preventDefault();
});
$("rebook-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const submit = $("rebook-submit");
  const close = $("rebook-cancel");
  if (submit.disabled) return;
  submit.disabled = close.disabled = true;
  const errorMessage = $("rebook-error");
  errorMessage.hidden = true;
  try {
    const start = new Date(`${$("rebook-start").value}${OFFSET}`);
    const end = new Date(start.getTime() + Number($("rebook-duration").value) * 3600000);
    const path = `/api/v1/reservations/bookings/${encodeURIComponent(rebooking.id)}/rebook`;
    const booked = await submitBooking(path, { starts_at: start.toISOString(), ends_at: end.toISOString() });
    $("rebook-dialog").close();
    offset = 0;
    $("status-filter").value = "";
    showNotice(`Booked ${booked.seat_id} in ${roomName(booked.room_id)}, ${period(booked.starts_at, booked.ends_at)}. Booking ${booked.id}.`);
    await loadBookings();
    if (!$("results").hidden) await search();
  } catch (error) {
    errorMessage.textContent = error.message;
    errorMessage.hidden = false;
  } finally {
    submit.disabled = close.disabled = false;
  }
});

let operationsQuery = null;

async function loadOperations(offset = 0) {
  const query = operationsQuery;
  const room = encodeURIComponent(query.room);
  const params = new URLSearchParams({ ...query.period, limit: 50, offset });
  $("operations-results").hidden = true;
  try {
    const data = await api(`/api/v1/reservations/operations/rooms/${room}/reservations?${params}`);
    if (query !== operationsQuery) return;
    $("operations-bookings").replaceChildren();
    for (const reservation of data.items) {
      const row = document.createElement("tr");
      cell(row, reservation.seat_id);
      cell(row, period(reservation.starts_at, reservation.ends_at));
      cell(row, STATUSES[reservation.status] || reservation.status);
      $("operations-bookings").append(row);
    }
    query.offset = offset;
    $("operations-count").textContent = `${data.total} reservation${data.total === 1 ? "" : "s"}`;
    $("operations-previous").disabled = offset === 0;
    $("operations-next").disabled = offset + data.items.length >= data.total;
    $("operations-results").hidden = false;
  } catch (error) {
    if (query === operationsQuery) showError(error.message);
  }
}

$("operations-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const starts = new Date(at($("operations-day").value, 0));
  operationsQuery = {
    room: $("operations-room").value,
    period: { starts_at: starts.toISOString(), ends_at: new Date(starts.getTime() + 86400000).toISOString() },
  };
  showError("");
  loadOperations();
});
$("operations-previous").addEventListener("click", () => loadOperations(operationsQuery.offset - 50));
$("operations-next").addEventListener("click", () => loadOperations(operationsQuery.offset + 50));

// ---- start-up ----------------------------------------------------------------------------
async function loadRooms() {
  const data = await api("/api/v1/rooms?limit=100");
  rooms = new Map(data.items.filter((r) => r.booking_modes.includes("seat")).map((r) => [r.id, r]));
  $("room").replaceChildren();
  for (const room of rooms.values()) {
    const own = room.ownership !== "department" || room.department_id === me.department_id;
    option($("room"), room.id, `${room.name} · ${room.building}${own ? "" : " (other department)"}`);
  }
}

$("search-form").addEventListener("submit", (event) => { event.preventDefault(); search(); });
for (const id of ["room", "day"]) $(id).addEventListener("change", () => { fillStarts(); $("results").hidden = true; });
for (const id of ["start", "duration", "outlet"]) $(id).addEventListener("change", () => { $("results").hidden = true; });
$("status-filter").addEventListener("change", () => { offset = 0; loadBookings(); });
$("refresh").addEventListener("click", loadBookings);
$("previous").addEventListener("click", () => { offset = Math.max(0, offset - limit); loadBookings(); });
$("next").addEventListener("click", () => { offset += limit; loadBookings(); });
$("logout").addEventListener("click", async () => {
  $("logout").disabled = true;
  try { await api("/api/v1/auth/logout", { method: "POST" }); } catch (error) { if (error.status !== 401) showError(error.message); }
  window.location.assign("/");
});

async function start() {
  try {
    csrfToken = (await api("/api/v1/auth/csrf")).csrf_token;
    me = await api("/api/v1/auth/me");
    $("identity").textContent = me.identifier;
    const canBook = me.roles.includes("student") || me.roles.includes("teacher");
    const canOperate = me.permissions.includes("reservations.operations.read");
    if (!canBook) {
      for (const section of document.querySelectorAll("main section")) section.hidden = true;
    }
    const canShowCodes = me.roles.includes("administrator");
    if (canShowCodes) await showRoomCodes();
    if (!canBook && !canOperate) {
      if (!canShowCodes) showNotice("Seat booking is available to students and teachers.");
      return;
    }
    await loadRooms();
    if (canOperate) {
      for (const room of rooms.values()) option($("operations-room"), room.id, room.name);
      $("operations-day").value = parts(new Date()).day;
      $("operations").hidden = false;
    }
    if (!canBook) return;
    fillDays();
    fillStarts();
    for (const id of ["room", "day", "duration", "outlet"]) $(id).disabled = false;
    await Promise.all([loadBookings(), loadStanding()]);
  } catch (error) {
    if (error.status !== 401) showError(error.message);
  }
}
start();

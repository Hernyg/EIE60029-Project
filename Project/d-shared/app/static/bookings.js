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
let allowance = null; // from M1 standing (EIE-76); M1 still enforces the allowance
const seatNumbers = new Map(); // seat id -> number, from search results or D's seat reference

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

// ---- messages ----------------------------------------------------------------------------
// Messages stay at the top of the window while scrolling, so the result of an action further
// down the page is always visible. A confirmation fades after a while; an error stays.
let noticeTimer = null;

function showError(message) {
  $("error-text").textContent = message;
  $("error").hidden = !message;
  if (message) $("notice").hidden = true;
}

function showNotice(message) {
  $("notice-text").textContent = message;
  $("notice").hidden = !message;
  if (message) $("error").hidden = true;
  clearTimeout(noticeTimer);
  if (message) noticeTimer = setTimeout(() => { $("notice").hidden = true; }, 12000);
}

for (const button of document.querySelectorAll("[data-dismiss]")) {
  button.addEventListener("click", () => { $(button.dataset.dismiss).hidden = true; });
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
    error.details = data.error?.details;
    if (code === "ALLOWANCE_EXCEEDED" && error.details?.window_starts_at) {
      const from = error.details.window_starts_at;
      error.message = `This booking would make ${duration(error.details.minutes_in_window)} of seat time in the 24 hours from ${dayLabel(parts(new Date(from)).day)}, ${clock(from)}. The limit is ${duration(error.details.limit_minutes)}. Choose a shorter or later time.`;
    }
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

// A time of day, with the date only when it is not today.
function moment(ms) {
  const date = new Date(ms);
  const day = parts(date).day;
  return day === parts(new Date()).day ? clock(date) : `${dayLabel(day)}, ${clock(date)}`;
}

function duration(total) {
  const h = Math.floor(total / 60);
  const m = total % 60;
  if (h === 0) return `${m} min`;
  return m === 0 ? `${h} h` : `${h} h ${m} min`;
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

function lengthMinutes(starts, ends) {
  return Math.round((new Date(ends).getTime() - new Date(starts).getTime()) / 60000);
}

// ---- names -------------------------------------------------------------------------------
function roomName(id) {
  return rooms.get(id)?.name || id;
}

function seatName(id) {
  return seatNumbers.has(id) ? `Seat ${seatNumbers.get(id)}` : id;
}

async function learnSeats(ids) {
  const unknown = [...new Set(ids)].filter((id) => !seatNumbers.has(id));
  await Promise.all(unknown.map(async (id) => {
    try {
      seatNumbers.set(id, (await api(`/api/v1/seats/${encodeURIComponent(id)}`)).number);
    } catch (error) {
      if (error.status === 401) throw error; // otherwise the seat id is shown instead
    }
  }));
}

// ---- confirmation dialog -----------------------------------------------------------------
// Resolves true only when the confirm button is pressed; Escape and "Back" resolve false.
function confirmAction({ title, rows, note, confirm, back = "Back", danger = false }) {
  const dialog = $("confirm-dialog");
  $("confirm-title").textContent = title;
  const list = $("confirm-details");
  list.replaceChildren();
  for (const [term, value] of rows) {
    const dt = document.createElement("dt");
    dt.textContent = term;
    const dd = document.createElement("dd");
    dd.textContent = value;
    list.append(dt, dd);
  }
  $("confirm-note").textContent = note || "";
  $("confirm-note").hidden = !note;
  $("confirm-ok").textContent = confirm;
  $("confirm-ok").className = danger ? "danger" : "";
  $("confirm-back").textContent = back;
  dialog.returnValue = "";
  return new Promise((resolve) => {
    dialog.addEventListener("close", () => resolve(dialog.returnValue === "confirm"), { once: true });
    dialog.showModal();
    (danger ? $("confirm-back") : $("confirm-ok")).focus();
  });
}

function bookingRows(booking) {
  return [
    ["Seat", `${seatName(booking.seat_id)} · ${roomName(booking.room_id)}`],
    ["When", `${period(booking.starts_at, booking.ends_at)} (${duration(lengthMinutes(booking.starts_at, booking.ends_at))})`],
  ];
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
      seatNumbers.set(seat.id, seat.number);
      const row = document.createElement("tr");
      const name = cell(row, seatName(seat.id));
      const id = document.createElement("small");
      id.textContent = seat.id;
      name.append(id);
      cell(row, OUTLETS[seat.outlet_type] || seat.outlet_type);
      const state = cell(row, "");
      const reasons = [...new Set(seat.reasons.map((r) => REASONS[r.source] || r.source))];
      state.append(tag(seat.reservable ? "Available" : reasons.join(" · "), seat.reservable ? "ok" : "off"));
      const action = cell(row, "");
      action.className = "actions";
      if (seat.reservable) {
        const button = document.createElement("button");
        button.textContent = "Book";
        button.setAttribute("aria-label", `Book ${seatName(seat.id)}`);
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

function checkInNote(starts) {
  const t = new Date(starts).getTime();
  return `Check in with the code shown in the room between ${moment(t - CHECK_IN_OPENS_MS)} and ${clock(t + NO_SHOW_MS)}, or the seat is released and a no-show is recorded.`;
}

// The limit applies to every rolling window, not to all bookings added up (EIE-76 review). A new
// booking adds at most its own length to any window, so busiest + length within the limit is
// certainly fine; otherwise only M1 can tell, and it checks when the booking is confirmed.
function allowanceNote(length) {
  if (!allowance) return "";
  const { busiest_minutes: busiest, limit_minutes: cap, window_hours: hours } = allowance;
  const fits = busiest + length <= cap
    ? "This booking keeps you within the limit."
    : "This booking may go over the limit, depending on which hours it shares with your other bookings; it is checked when you confirm.";
  return ` It uses ${duration(length)} of seat time. Any ${hours} hours can hold at most ${duration(cap)} of your seat time, and your busiest ${hours} hours hold ${duration(busiest)}. ${fits}`;
}

async function book(seat, slot, button) {
  const preview = { seat_id: seat.id, room_id: $("room").value, starts_at: slot.starts_at, ends_at: slot.ends_at };
  const outlet = OUTLETS[seat.outlet_type] || seat.outlet_type;
  const confirmed = await confirmAction({
    title: "Confirm booking",
    rows: [...bookingRows(preview), ["Power outlet", outlet]],
    note: checkInNote(slot.starts_at) + allowanceNote(lengthMinutes(slot.starts_at, slot.ends_at)),
    confirm: "Confirm booking",
  });
  if (!confirmed) return;
  button.disabled = true;
  showError("");
  try {
    const booking = await submitBooking("/api/v1/reservations/bookings", {
      seat_id: seat.id, starts_at: slot.starts_at, ends_at: slot.ends_at,
    });
    offset = 0;
    showNotice(`Booked ${seatName(booking.seat_id)} in ${roomName(booking.room_id)}, ${period(booking.starts_at, booking.ends_at)}. Booking ${booking.id}. Check-in opens at ${moment(new Date(booking.starts_at).getTime() - CHECK_IN_OPENS_MS)}.`);
    await refreshAll();
  } catch (error) {
    button.disabled = false;
    showError(error.message);
  }
}

// ---- shared rendering ----------------------------------------------------------------------
function cell(row, value) {
  const td = document.createElement("td");
  td.textContent = value;
  row.append(td);
  return td;
}

function tag(text, tone) {
  const span = document.createElement("span");
  span.className = `badge ${tone}`;
  span.textContent = text;
  return span;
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
  if (booking.status === "upcoming" && new Date(booking.starts_at).getTime() <= now) return ["Starting", "ok"];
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

// What happens next for a current booking.
function nextStep(booking) {
  const starts = new Date(booking.starts_at).getTime();
  const now = Date.now();
  if (booking.status === "checked_in") {
    return `Checked in at ${clock(booking.checked_in_at)} · ends at ${clock(booking.ends_at)}. Check out early to return the unused time.`;
  }
  if (now < starts - CHECK_IN_OPENS_MS) return `Check-in opens at ${moment(starts - CHECK_IN_OPENS_MS)}.`;
  if (now < starts + NO_SHOW_MS) return `Check in by ${clock(starts + NO_SHOW_MS)} with the code shown in the room.`;
  return "Not checked in in time; the seat is being released.";
}

// ---- current bookings (upcoming and checked in) -----------------------------------------------
async function loadCurrent() {
  const [upcoming, checkedIn] = await Promise.all(["upcoming", "checked_in"].map((status) =>
    api(`/api/v1/reservations/bookings?${new URLSearchParams({ status, limit: 10, offset: 0 })}`)));
  const items = [...checkedIn.items, ...upcoming.items]
    .sort((a, b) => new Date(a.starts_at) - new Date(b.starts_at));
  await learnSeats(items.map((b) => b.seat_id));
  $("current").replaceChildren(...items.map(currentCard));
  $("no-current").hidden = items.length !== 0;
}

function currentCard(booking) {
  const card = document.createElement("article");
  card.className = "booking-card";
  const head = document.createElement("div");
  head.className = "card-head";
  const title = document.createElement("h3");
  title.textContent = `${seatName(booking.seat_id)} · ${roomName(booking.room_id)}`;
  const [label, tone] = displayStatus(booking);
  head.append(title, tag(label, tone));
  const when = document.createElement("p");
  when.className = "card-when";
  when.textContent = period(booking.starts_at, booking.ends_at);
  const step = document.createElement("p");
  step.className = "card-step";
  step.textContent = nextStep(booking);
  const meta = document.createElement("small");
  meta.textContent = `Booking ${booking.id}`;
  const actions = document.createElement("div");
  actions.className = "card-actions";
  if (checkInOpen(booking)) actions.append(checkInForm(booking));
  if (booking.status === "checked_in") actions.append(checkoutButton(booking));
  if (cancellable(booking)) actions.append(cancelButton(booking));
  card.append(head, when, step, meta);
  if (actions.childElementCount) card.append(actions);
  return card;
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
      showNotice(`Checked in to ${seatName(booking.seat_id)} in ${roomName(booking.room_id)} until ${clock(booking.ends_at)}. Enjoy your study session.`);
      await refreshAll();
    } catch (error) {
      button.disabled = false;
      input.select();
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
  button.addEventListener("click", async () => {
    const confirmed = await confirmAction({
      title: "Check out now?",
      rows: bookingRows(booking),
      note: `The seat is released for others straight away. The unused time until ${clock(booking.ends_at)} is returned to your allowance.`,
      confirm: "Check out",
      back: "Stay checked in",
    });
    if (!confirmed) return;
    button.disabled = true;
    showError("");
    try {
      await api(`/api/v1/reservations/bookings/${encodeURIComponent(booking.id)}/checkout`, { method: "POST", body: "{}" });
      showNotice(`Checked out of ${seatName(booking.seat_id)} in ${roomName(booking.room_id)}. The seat is free for others.`);
      await refreshAll();
    } catch (error) {
      button.disabled = false;
      showError(error.message);
    }
  });
  return button;
}

function cancelButton(booking) {
  const button = document.createElement("button");
  button.className = "secondary";
  button.textContent = "Cancel";
  button.setAttribute("aria-label", `Cancel booking ${booking.id}`);
  button.addEventListener("click", async () => {
    const started = Date.now() >= new Date(booking.starts_at).getTime();
    const confirmed = await confirmAction({
      title: "Cancel this booking?",
      rows: bookingRows(booking),
      note: started
        ? `It started at ${clock(booking.starts_at)}, so the time until now counts towards your allowance. Cancelling records no no-show.`
        : "Nothing counts towards your allowance, and the seat becomes free for others.",
      confirm: "Cancel booking",
      back: "Keep booking",
      danger: true,
    });
    if (!confirmed) return;
    button.disabled = true;
    showError("");
    try {
      await api(`/api/v1/reservations/bookings/${encodeURIComponent(booking.id)}/cancel`, { method: "POST", body: "{}" });
      showNotice(`Cancelled ${seatName(booking.seat_id)} in ${roomName(booking.room_id)}, ${period(booking.starts_at, booking.ends_at)}. Booking ${booking.id}.`);
      await refreshAll();
    } catch (error) {
      button.disabled = false;
      showError(error.message);
    }
  });
  return button;
}

// ---- all bookings -----------------------------------------------------------------------------
async function loadBookings() {
  $("loading").hidden = false;
  $("refresh").disabled = true;
  $("previous").disabled = true;
  $("next").disabled = true;
  const params = new URLSearchParams({ limit, offset });
  if ($("status-filter").value) params.set("status", $("status-filter").value);
  try {
    const data = await api(`/api/v1/reservations/bookings?${params}`);
    await learnSeats(data.items.map((b) => b.seat_id));
    $("bookings").replaceChildren();
    for (const booking of data.items) {
      const row = document.createElement("tr");
      const seat = cell(row, seatName(booking.seat_id));
      const room = document.createElement("small");
      room.textContent = roomName(booking.room_id);
      seat.append(room);
      cell(row, period(booking.starts_at, booking.ends_at));
      const status = cell(row, "");
      const [label, tone] = displayStatus(booking);
      status.append(tag(label, tone));
      const note = cancelNote(booking);
      if (note) {
        const small = document.createElement("small");
        small.textContent = note;
        status.append(small);
      }
      cell(row, booking.id).className = "booking-id";
      const action = cell(row, "");
      action.className = "actions";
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

// ---- no-show standing, bans (EIE-73, M1-R11) and allowance (EIE-76, M1-R12), P-13 ----------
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
  allowance = data.allowance || null;
  if (allowance) {
    const { used_minutes: used, upcoming_minutes: ahead, busiest_minutes: busiest, limit_minutes: cap, window_hours: hours } = allowance;
    $("allowance-text").textContent = `Busiest ${hours} hours: ${duration(busiest)} of ${duration(cap)} · ${duration(used)} used in the last ${hours} hours · ${duration(ahead)} booked ahead`;
    $("meter-busiest").style.width = `${Math.min(100, (busiest / cap) * 100)}%`;
    $("allowance").hidden = false;
  }
}

async function refreshAll() {
  const work = [loadCurrent(), loadBookings(), loadStanding()];
  if (!$("results").hidden) work.push(search());
  const results = await Promise.allSettled(work);
  const failed = results.find((r) => r.status === "rejected");
  if (failed && failed.reason?.status !== 401) showError(failed.reason.message);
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
    $("rebook-seat").textContent = `${seatName(booking.seat_id)} (${booking.seat_id}) · ${roomName(booking.room_id)}`;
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
    showNotice(`Booked ${seatName(booked.seat_id)} in ${roomName(booked.room_id)}, ${period(booked.starts_at, booked.ends_at)}. Booking ${booked.id}.`);
    await refreshAll();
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
    await learnSeats(data.items.map((r) => r.seat_id));
    $("operations-bookings").replaceChildren();
    for (const reservation of data.items) {
      const row = document.createElement("tr");
      const seat = cell(row, seatName(reservation.seat_id));
      const id = document.createElement("small");
      id.textContent = reservation.seat_id;
      seat.append(id);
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
$("refresh").addEventListener("click", refreshAll);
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
    await Promise.all([loadCurrent(), loadBookings(), loadStanding()]);
    // Keep the next step current: the check-in field appears when check-in opens.
    setInterval(() => {
      if (!$("confirm-dialog").open && !document.activeElement?.closest?.(".check-in")) {
        loadCurrent().catch(() => {});
      }
    }, 30000);
  } catch (error) {
    if (error.status !== 401) showError(error.message);
  }
}
start();

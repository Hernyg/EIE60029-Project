/**
 * Mount in a dedicated container inside the M2 form. The form receives the
 * catalogue ID as room_id. The caller owns form submission and validation.
 */
export function mountRoomPicker(container, request = globalThis.fetch.bind(globalThis), { initialRoom, onChange = () => {} } = {}) {
  const document = container.ownerDocument;
  const label = document.createElement("label");
  const select = document.createElement("select");
  select.name = "room_id";
  select.required = true;
  select.disabled = true;

  const placeholder = document.createElement("option");
  placeholder.value = "";
  placeholder.textContent = "Choose a room";
  select.append(placeholder);
  const current = initialRoom ? document.createElement("option") : null;
  if (current) {
    current.value = initialRoom;
    current.textContent = initialRoom;
    current.selected = true;
    select.append(current);
  }
  label.append("Room ", select);

  const status = document.createElement("div");
  status.role = "status";
  const more = document.createElement("button");
  more.type = "button";
  more.className = "secondary";
  more.hidden = true;
  container.replaceChildren(label, status, more);

  let offset = 0;
  const roomIds = new Set();
  const rooms = new Map();
  let catalogueAvailable = false;
  select.onchange = () => onChange(rooms.get(select.value) || null);

  function stop(message) {
    catalogueAvailable = false;
    select.replaceChildren(placeholder);
    select.disabled = true;
    more.hidden = true;
    status.textContent = message;
    onChange(null);
  }

  async function loadPage() {
    more.disabled = true;
    status.textContent = "Loading rooms…";
    try {
      const response = await request(`/api/v1/rooms?limit=20&offset=${offset}`);
      if (response.status === 401) {
        return stop("Sign in again to load rooms.");
      }
      if (response.status === 403) {
        const body = await response.json();
        return stop(body?.error?.code === "PASSWORD_CHANGE_REQUIRED"
          ? "Change your temporary password to load rooms."
          : "Your account cannot view the room catalogue.");
      }
      if (!response.ok) {
        throw new Error("Catalogue request failed");
      }

      const { items, total } = await response.json();
      for (const room of items) {
        if (!room.active || !room.booking_modes?.includes("whole_room")) continue;
        if (roomIds.has(room.id)) continue;
        const option = current && current.value === room.id ? current : document.createElement("option");
        option.value = room.id;
        option.textContent = `${room.building} ${room.number} — ${room.name}`;
        if (option !== current) select.append(option);
        roomIds.add(room.id);
        rooms.set(room.id, room);
      }
      offset += items.length;
      catalogueAvailable = true;
      select.disabled = roomIds.size === 0;
      status.textContent = select.disabled
        ? offset < total
          ? "No whole-room choices on this page. Load more rooms."
          : "No available whole-room choices in the catalogue."
        : "";
      more.textContent = "Load more rooms";
      more.hidden = items.length === 0 || offset >= total;
      onChange(rooms.get(select.value) || null);
    } catch {
      catalogueAvailable = false;
      status.textContent = "Rooms could not be loaded. Try again.";
      more.textContent = "Retry";
      more.hidden = false;
      onChange(null);
    } finally {
      more.disabled = false;
    }
  }

  more.onclick = loadPage;
  function selectRoom(roomId) {
    if (!roomIds.has(roomId)) {
      const current = document.createElement("option");
      current.value = roomId;
      current.textContent = `Current room (${roomId})`;
      select.append(current);
      roomIds.add(roomId);
    }
    select.disabled = false;
    select.value = roomId;
    onChange(rooms.get(roomId) || null);
  }
  return { select, ready: loadPage(), selectRoom, getRoom: () => catalogueAvailable ? rooms.get(select.value) || null : null };
}

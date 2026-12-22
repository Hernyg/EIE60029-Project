import assert from "node:assert/strict";
import test from "node:test";
import { mountRoomPicker } from "../app/room-picker.js";

// Minimal DOM surface for these tests. The live check uses a browser and D.
function element() {
  return {
    ownerDocument: { createElement: element },
    children: [],
    append(...children) { this.children.push(...children); },
    replaceChildren(...children) { this.children = children; },
  };
}

const room = (id, number) => ({ id, building: "North", number, name: "Classroom", active: true, booking_modes: ["whole_room"] });
const response = (data, status = 200) => ({
  ok: status === 200, status, json: async () => data,
});

test("uses catalogue IDs as form values and preserves selection across pages", async () => {
  const root = element();
  const offsets = [];
  const { select, ready } = mountRoomPicker(root, async (url) => {
    const offset = Number(new URL(url, "http://local").searchParams.get("offset"));
    offsets.push(offset);
    return response({ items: [room(offset ? "room-b" : "room-a", "101")], total: 2 });
  });
  await ready;
  assert.equal(select.name, "room_id");
  assert.equal(select.children[1].value, "room-a");
  assert.equal(select.children[1].textContent, "North 101 — Classroom");
  select.value = "room-a";
  await root.children[2].onclick();
  assert.deepEqual(offsets, [0, 1]);
  assert.equal(select.value, "room-a");
  assert.equal(select.children[2].value, "room-b");
  assert.equal(root.children[2].hidden, true);
});

test("distinguishes an empty catalogue, expired session, and denied access", async () => {
  for (const [status, message] of [
    [200, "No available whole-room choices in the catalogue."],
    [401, "Sign in again to load rooms."],
    [403, "Your account cannot view the room catalogue."],
  ]) {
    const root = element();
    const { select, ready } = mountRoomPicker(root, async () =>
      response({ items: [], total: 0 }, status));
    await ready;
    assert.equal(select.disabled, true);
    assert.equal(select.children.length, 1);
    assert.equal(root.children[1].textContent, message);
  }
});

test("retries a temporary failure at the same offset", async () => {
  const root = element();
  const urls = [];
  const { select, ready } = mountRoomPicker(root, async (url) => {
    urls.push(url);
    return urls.length === 1
      ? response({}, 503)
      : response({ items: [room("room-a", "101")], total: 1 });
  });
  await ready;
  assert.equal(select.disabled, true);
  assert.equal(root.children[2].textContent, "Retry");
  await root.children[2].onclick();
  assert.equal(urls[0], urls[1]);
  assert.equal(select.disabled, false);
});



test("shows only active rooms offering whole-room booking", async () => {
  const root = element();
  const { select, ready } = mountRoomPicker(root, async () => response({
    items: [
      { ...room("seat-only", "201"), booking_modes: ["seat"] },
      { ...room("inactive", "202"), active: false },
      room("classroom", "203"),
    ],
    total: 3,
  }));
  await ready;
  assert.deepEqual(select.children.map((option) => option.value), ["", "classroom"]);
});

test("explains that later catalogue pages may contain classroom choices", async () => {
  const root = element();
  const { select, ready } = mountRoomPicker(root, async () => response({
    items: [{ ...room("seat-only", "201"), booking_modes: ["seat"] }],
    total: 2,
  }));
  await ready;
  assert.equal(select.disabled, true);
  assert.match(root.children[1].textContent, /Load more rooms/);
  assert.equal(root.children[2].hidden, false);
});

test("exposes authoritative room hours and rechecks on room selection or catalogue failure", async () => {
  const root = element();
  const changes = [];
  const hours = { monday: [{ opens: "09:00", closes: "17:00" }] };
  const picker = mountRoomPicker(root, async () => response({ items: [{ ...room("room-a", "101"), time_zone: "Asia/Shanghai", opening_hours: hours }], total: 1 }), {
    onChange: (selected) => changes.push(selected),
  });
  await picker.ready;
  picker.selectRoom("room-a");
  assert.deepEqual(picker.getRoom().opening_hours, hours);
  assert.equal(changes.at(-1).id, "room-a");
  picker.selectRoom("missing-room");
  assert.equal(picker.getRoom(), null);
  assert.equal(changes.at(-1), null);
});

test("a later catalogue failure invalidates previously loaded room validation data", async () => {
  const root = element();
  let requests = 0;
  const picker = mountRoomPicker(root, async () => {
    requests += 1;
    return requests === 1
      ? response({ items: [{ ...room("room-a", "101"), time_zone: "Asia/Shanghai", opening_hours: { monday: [{ opens: "09:00", closes: "17:00" }] } }], total: 2 })
      : response({}, 503);
  });
  await picker.ready;
  picker.selectRoom("room-a");
  assert.equal(picker.getRoom()?.id, "room-a");
  await root.children[2].onclick();
  assert.equal(picker.getRoom(), null);
});

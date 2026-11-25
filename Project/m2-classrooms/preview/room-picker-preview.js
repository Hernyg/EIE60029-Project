import { mountRoomPicker } from "./room-picker.js";

const form = document.querySelector("form");
const output = document.querySelector("#selected");
const { select } = mountRoomPicker(document.querySelector("#picker"));

form.addEventListener("submit", (event) => event.preventDefault());
select.addEventListener("change", () => {
  const roomId = new FormData(form).get("room_id");
  output.textContent = roomId ? `Selected room ID: ${roomId}` : "";
});

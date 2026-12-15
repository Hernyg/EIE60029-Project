import { mountClassroomApplications } from "./classroom-applications.js";

mountClassroomApplications(document.querySelector("#classroom-applications"), {
  roomRequest: fetch.bind(globalThis),
});

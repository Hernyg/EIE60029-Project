import { mountClassroomApplications } from "/classrooms/assets/classroom-applications.js";
import { mountApproverDashboard } from "/classrooms/assets/approver-dashboard.js";

async function request(path, options = {}) {
  const headers = new Headers(options.headers);
  if (options.method === "POST" || options.method === "PUT") {
    const response = await fetch("/api/v1/auth/csrf", { credentials: "same-origin", cache: "no-store" });
    if (!response.ok) return response;
    const { csrf_token } = await response.json();
    headers.set("X-CSRF-Token", csrf_token);
  }
  return fetch(path, { ...options, headers, credentials: "same-origin", cache: "no-store" });
}

const clients = {
  request: (path, options) => request(
    // Preserve the mount prefix already present in the deployed M2 client.
    path.replace(/(\/api\/v1)\/applications(?=[/?]|$)/, "$1/classrooms/applications"), options,
  ),
  roomRequest: request,
};
const applicant = document.querySelector("#classroom-applications");
const approver = document.querySelector("#approver-dashboard");
if (applicant) mountClassroomApplications(applicant, clients);
if (approver) mountApproverDashboard(approver, clients);

const logout = document.querySelector("#logout");
logout.addEventListener("click", async () => {
  logout.disabled = true;
  try {
    const response = await request("/api/v1/auth/logout", { method: "POST" });
    if (!response.ok && response.status !== 401) throw new Error("Logout failed");
    window.location.assign("/");
  } catch {
    logout.textContent = "Retry log out";
    logout.disabled = false;
  }
});

import { mountRoomPicker } from "./room-picker.js";

const statusLabels = {
  pending_level_1: "Awaiting room administrator",
  pending_level_2: "Awaiting campus administrator",
  approved: "Approved",
  rejected: "Rejected",
  withdrawn: "Withdrawn",
  expired: "Expired",
  repair_cancelled: "Cancelled for repair",
};

export function applicationStatusLabel(application) {
  if (application.pending_action) {
    const pending = {
      rejected: "Rejection pending",
      withdrawn: "Withdrawal pending",
      expired: "Expiration pending",
      repair_cancelled: "Repair cancellation pending",
    };
    return pending[application.pending_action] || "Status update pending";
  }
  return statusLabels[application.status] || application.status.replaceAll("_", " ");
}

export function applicationPayload(form) {
  const values = new FormData(form);
  const roomId = String(values.get("room_id") || "").trim();
  const purpose = String(values.get("purpose") || "").trim();
  const startInput = String(values.get("starts_at") || "");
  const endInput = String(values.get("ends_at") || "");
  const startsAt = new Date(startInput);
  const endsAt = new Date(endInput);

  if (!roomId) throw new Error("Choose a classroom.");
  if (!startInput || Number.isNaN(startsAt.getTime())) {
    throw new Error("Enter a valid start date and time.");
  }
  if (!endInput || Number.isNaN(endsAt.getTime())) {
    throw new Error("Enter a valid end date and time.");
  }
  if (endsAt <= startsAt) throw new Error("End time must be after start time.");
  if (!purpose) throw new Error("Describe the purpose of the booking.");

  return {
    room_id: roomId,
    starts_at: startsAt.toISOString(),
    ends_at: endsAt.toISOString(),
    purpose,
  };
}

export function applicationClient(request) {
  async function read(path, options) {
    let response;
    try {
      response = await request(path, options);
    } catch {
      throw new Error("The application service could not be reached. Try again.");
    }

    let body;
    try {
      body = await response.json();
    } catch {
      body = {};
    }
    if (response.ok) return body;

    const code = body?.error?.code;
    if (response.status === 401) throw new Error("Your session has ended. Sign in again.");
    if (response.status === 403) throw new Error("Your account is not authorized for this action.");
    if (response.status === 404) {
      throw new Error("This application is no longer available to you. Refresh the queue.");
    }
    if (response.status === 409 && code === "STALE_APPLICATION") {
      throw new Error("This application changed. Refresh its details before continuing.");
    }
    if (response.status === 409) {
      throw new Error(code === "ROOM_UNDER_REPAIR"
        ? "This room is under repair for the selected time."
        : code === "INVALID_TRANSITION"
          ? "This application is no longer awaiting that decision. Refresh its details."
        : code === "BOOKING_CONFLICT" || code === "ROOM_ALREADY_RESERVED"
          ? "The room is unavailable for the selected time."
          : "The application changed or the room is unavailable. Refresh and try again.");
    }
    if (response.status === 422) throw new Error("Check the room, time period, and purpose.");
    if (response.status === 503 && code === "ROOM_POLICY_UNAVAILABLE") {
      throw new Error("Classroom application permissions cannot be verified right now.");
    }
    if (response.status === 503 && code === "M1_UNAVAILABLE") {
      throw new Error("The room hold could not be confirmed. Refresh the application before retrying.");
    }
    throw new Error("The request could not be completed. Try again.");
  }

  return {
    create: (payload) => read("/api/v1/applications", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
    list: (offset) => read(`/api/v1/applications?limit=20&offset=${offset}`),
    detail: (id) => read(`/api/v1/applications/${encodeURIComponent(id)}`),
    events: (id, offset) => read(
      `/api/v1/applications/${encodeURIComponent(id)}/events?limit=20&offset=${offset}`
    ),
    queue: (roomId, stage, offset) => read(
      `/api/v1/applications?${new URLSearchParams({
        room_id: roomId, stage: String(stage), limit: "20", offset: String(offset),
      })}`
    ),
    approve: (id, stage, expectedVersion) => read(
      `/api/v1/applications/${encodeURIComponent(id)}/approve`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ stage, expected_version: expectedVersion }),
      }
    ),
    reject: (id, stage, expectedVersion, reason) => read(
      `/api/v1/applications/${encodeURIComponent(id)}/reject`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ stage, expected_version: expectedVersion, reason }),
      }
    ),
  };
}

function paragraph(document, text, className) {
  const node = document.createElement("p");
  node.textContent = text;
  if (className) node.className = className;
  return node;
}

function formatTime(value) {
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium", timeStyle: "short",
  }).format(new Date(value));
}

export function mountClassroomApplications(root, { request, roomRequest } = {}) {
  const form = root.querySelector("#application-form");
  const notice = root.querySelector("#application-notice");
  const list = root.querySelector("#application-list");
  const listNotice = root.querySelector("#list-notice");
  const more = root.querySelector("#load-more");
  const detail = root.querySelector("#application-detail");
  const submit = form.querySelector('button[type="submit"]');
  const document = root.ownerDocument;
  let offset = 0;
  let total = 0;
  let busy = false;

  const roomPicker = mountRoomPicker(
    root.querySelector("#room-picker"),
    roomRequest || (() => Promise.reject(new Error("Catalogue connection unavailable")))
  );
  const client = request ? applicationClient(request) : null;
  submit.disabled = !client;
  more.hidden = true;

  function showError(target, error) {
    target.textContent = error.message;
    target.hidden = false;
  }

  async function loadList() {
    if (!client || busy) return;
    busy = true;
    more.disabled = true;
    listNotice.textContent = "Loading your applications…";
    try {
      const page = await client.list(offset);
      if (offset === 0) list.replaceChildren();
      for (const application of page.items) {
        const row = document.createElement("li");
        const button = document.createElement("button");
        button.type = "button";
        button.className = "application-row";
        const room = paragraph(document, application.room_id, "application-room");
        const period = paragraph(
          document,
          `${formatTime(application.starts_at)} – ${formatTime(application.ends_at)}`,
          "application-period",
        );
        const state = paragraph(
          document,
          applicationStatusLabel(application),
          "application-status",
        );
        button.append(room, period, state);
        button.addEventListener("click", () => showDetail(application.application_id));
        row.append(button);
        list.append(row);
      }
      offset += page.items.length;
      total = page.total;
      more.hidden = offset >= total || page.items.length === 0;
      listNotice.textContent = total === 0
        ? "You have no classroom applications yet."
        : `Showing ${offset} of ${total} applications.`;
    } catch (error) {
      showError(listNotice, error);
    } finally {
      busy = false;
      more.disabled = false;
    }
  }

  async function showDetail(id) {
    detail.replaceChildren(paragraph(document, "Loading application details…"));
    try {
      const application = await client.detail(id);
      const heading = document.createElement("h3");
      heading.textContent = application.room_id;
      const status = paragraph(
        document,
        applicationStatusLabel(application),
        "application-status",
      );
      const period = paragraph(
        document,
        `${formatTime(application.starts_at)} – ${formatTime(application.ends_at)}`,
      );
      const purpose = paragraph(document, application.purpose);
      detail.replaceChildren(heading, status, period, purpose);
      if (application.rejection_reason) {
        detail.append(paragraph(document, `Reason: ${application.rejection_reason}`));
      }
      if (application.pending_action) {
        detail.append(paragraph(
          document,
          `Waiting to complete ${application.pending_action}. Refresh for an update.`,
        ));
      }

      const historyHeading = document.createElement("h4");
      historyHeading.textContent = "Decision history";
      const history = document.createElement("ol");
      const historyStatus = paragraph(document, "");
      const historyMore = document.createElement("button");
      historyMore.type = "button";
      historyMore.className = "secondary";
      historyMore.textContent = "Load more history";
      historyMore.hidden = true;
      detail.append(historyHeading, history, historyStatus, historyMore);

      let eventOffset = 0;
      async function loadHistory() {
        historyMore.disabled = true;
        try {
          const page = await client.events(id, eventOffset);
          for (const event of page.items) {
            const item = document.createElement("li");
            item.textContent = `${formatTime(event.at)} · ${event.action.replaceAll("_", " ")}${event.reason ? ` · ${event.reason}` : ""}`;
            history.append(item);
          }
          eventOffset += page.items.length;
          historyMore.hidden = eventOffset >= page.total || page.items.length === 0;
          historyStatus.textContent = page.total === 0 ? "No decisions recorded yet." : "";
        } catch (error) {
          showError(historyStatus, error);
        } finally {
          historyMore.disabled = false;
        }
      }
      historyMore.addEventListener("click", loadHistory);
      await loadHistory();
    } catch (error) {
      detail.replaceChildren(paragraph(document, error.message, "error-text"));
    }
  }

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!client || submit.disabled) return;
    notice.hidden = true;
    let payload;
    try {
      payload = applicationPayload(form);
    } catch (error) {
      return showError(notice, error);
    }
    submit.disabled = true;
    try {
      const created = await client.create(payload);
      form.reset();
      notice.textContent = "Application submitted. It is awaiting approval.";
      notice.hidden = false;
      offset = 0;
      await loadList();
      await showDetail(created.application_id);
    } catch (error) {
      showError(notice, error);
    } finally {
      submit.disabled = false;
    }
  });

  more.addEventListener("click", loadList);
  if (!client) {
    notice.textContent = "Application submission requires the campus authentication integration.";
    notice.hidden = false;
    listNotice.textContent = "Your applications will appear after authentication is connected.";
  } else {
    loadList();
  }
  return { roomPicker, refresh: () => { offset = 0; return loadList(); } };
}

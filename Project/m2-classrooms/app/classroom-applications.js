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

export function applicationStatusTone(application) {
  if (application.pending_action) return "warning";
  if (application.status?.startsWith("pending_level_")) return "pending";
  if (application.status === "approved") return "success";
  if (["rejected", "expired", "repair_cancelled"].includes(application.status)) {
    return "error";
  }
  return "neutral";
}

// Classroom times are campus times, independent of the device's time-zone setting.
export const CAMPUS_TIME_ZONE = "Asia/Shanghai";
export const CAMPUS_TIME_LABEL = "Shanghai time";

const campusParts = new Intl.DateTimeFormat("en-US", {
  timeZone: CAMPUS_TIME_ZONE,
  hourCycle: "h23",
  year: "numeric", month: "2-digit", day: "2-digit",
  hour: "2-digit", minute: "2-digit", second: "2-digit",
});

function campusWallClock(instant) {
  const parts = Object.fromEntries(
    campusParts.formatToParts(new Date(instant)).map(({ type, value }) => [type, Number(value)]),
  );
  return Date.UTC(parts.year, parts.month - 1, parts.day, parts.hour, parts.minute, parts.second);
}

export function campusTimeInput(instant) {
  return new Date(campusWallClock(instant)).toISOString().slice(0, 19);
}

export function applicantActions(application, now = Date.now()) {
  const ready = Number.isInteger(application.version) && !application.pending_action;
  const pending = ready && ["pending_level_1", "pending_level_2"].includes(application.status)
    && (!application.stage_deadline || Date.parse(application.stage_deadline) > now);
  const futureBooking = ready && application.status === "approved"
    && Date.parse(application.starts_at) > now;
  return { edit: pending && !application.approval_attempt_id, withdraw: pending || futureBooking };
}

export function campusTimeToIso(value) {
  const match = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})(?::(\d{2}))?$/.exec(String(value));
  if (!match) return null;
  const [year, month, day, hour, minute, second] = match.slice(1).map((part) => Number(part || 0));
  const wallClock = Date.UTC(year, month - 1, day, hour, minute, second);
  const fields = new Date(wallClock);
  if (fields.getUTCFullYear() !== year || fields.getUTCMonth() !== month - 1
    || fields.getUTCDate() !== day || fields.getUTCHours() !== hour
    || fields.getUTCMinutes() !== minute || fields.getUTCSeconds() !== second) {
    return null;
  }
  // Resolve the campus offset at that wall-clock time, then confirm the round trip.
  let instant = wallClock - (campusWallClock(wallClock) - wallClock);
  instant = wallClock - (campusWallClock(instant) - instant);
  if (campusWallClock(instant) !== wallClock) return null;
  return new Date(instant).toISOString();
}

export function formatCampusTime(value) {
  return `${new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium", timeStyle: "short", timeZone: CAMPUS_TIME_ZONE,
  }).format(new Date(value))} ${CAMPUS_TIME_LABEL}`;
}

export function applicationPayloadFromValues(values) {
  const roomId = String(values.get("room_id") || "").trim();
  const purpose = String(values.get("purpose") || "").trim();
  const startInput = String(values.get("starts_at") || "");
  const endInput = String(values.get("ends_at") || "");
  const startsAt = campusTimeToIso(startInput);
  const endsAt = campusTimeToIso(endInput);

  const invalid = (field, message) => Object.assign(new Error(message), { field });
  if (!roomId) throw invalid("room_id", "Choose a classroom.");
  if (!startsAt) throw invalid("starts_at", "Enter a valid start date and time.");
  if (!endsAt) throw invalid("ends_at", "Enter a valid end date and time.");
  if (Date.parse(endsAt) <= Date.parse(startsAt)) {
    throw invalid("ends_at", "End time must be after start time.");
  }
  if (!purpose) throw invalid("purpose", "Describe the purpose of the booking.");

  return { room_id: roomId, starts_at: startsAt, ends_at: endsAt, purpose };
}

export function applicationPayload(form) {
  return applicationPayloadFromValues(new FormData(form));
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
      throw new Error(code === "BOOKING_STARTED"
        ? "This booking has already started and can no longer be withdrawn."
        : code === "ROOM_UNDER_REPAIR"
        ? "This room is under repair for the selected time."
        : code === "INVALID_TRANSITION"
          ? "This application is no longer awaiting that decision. Refresh its details."
        : code === "BOOKING_CONFLICT" || code === "ROOM_ALREADY_RESERVED"
          ? "The room is unavailable for the selected time."
          : "The application changed or the room is unavailable. Refresh and try again.");
    }
    if (response.status === 422) {
      if (code === "OUTSIDE_OPENING_HOURS") {
        throw new Error("The classroom is closed during the requested time.");
      }
      if (code === "ROOM_UNAVAILABLE") {
        throw new Error("This room is unavailable for whole-room applications.");
      }
      throw new Error("Check the room, time period, and purpose.");
    }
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
    // Changing the room or time restarts approval at stage 1.
    edit: (id, payload, expectedVersion) => read(
      `/api/v1/applications/${encodeURIComponent(id)}`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ...payload, expected_version: expectedVersion }),
      }
    ),
    withdraw: (id, expectedVersion) => read(
      `/api/v1/applications/${encodeURIComponent(id)}/withdraw`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ expected_version: expectedVersion }),
      }
    ),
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
    roomHistory: (roomId, stage, offset) => read(
      `/api/v1/applications?${new URLSearchParams({
        room_id: roomId, stage: String(stage), include_completed: "true",
        limit: "20", offset: String(offset),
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

const formatTime = formatCampusTime;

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
  let refreshQueued = false;
  let selectedDetail = 0;

  const catalogue = roomRequest || (() => Promise.reject(new Error("Catalogue connection unavailable")));
  const roomPicker = mountRoomPicker(root.querySelector("#room-picker"), catalogue);
  const client = request ? applicationClient(request) : null;
  submit.disabled = !client;
  more.hidden = true;

  function showError(target, error) {
    target.textContent = error.message;
    target.hidden = false;
    target.dataset.state = "error";
    target.classList.add("error-text");
  }

  function actionButton(text) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "secondary";
    button.textContent = text;
    return button;
  }

  function editField(name, labelText, value, type) {
    const label = document.createElement("label");
    const input = document.createElement(type ? "input" : "textarea");
    if (type) {
      input.type = type;
      input.step = "1";
    }
    input.name = name;
    input.required = true;
    input.value = value;
    label.append(labelText, input);
    return label;
  }

  function appendApplicantActions(application, currentDetail) {
    const id = application.application_id;
    const allowed = applicantActions(application);
    const controls = document.createElement("div");
    controls.className = "applicant-actions";
    const status = paragraph(document, "");
    status.role = "status";
    status.hidden = true;
    const edit = actionButton("Edit application");
    const withdraw = actionButton("Withdraw application");
    const refresh = actionButton("Refresh details");
    const actions = [refresh];
    if (allowed.edit) actions.unshift(edit);
    if (allowed.withdraw) actions.unshift(withdraw);
    controls.append(...actions, status);
    detail.append(controls);
    refresh.addEventListener("click", () => showDetail(id));

    let submitting = false;
    async function perform(change, save) {
      if (submitting) return;
      submitting = true;
      for (const button of actions) button.disabled = true;
      if (save) save.disabled = true;
      status.hidden = true;
      try {
        await change();
        await loadList(true);
        if (currentDetail === selectedDetail) await showDetail(id);
      } catch (error) {
        if (currentDetail === selectedDetail) showError(status, error);
      } finally {
        submitting = false;
        for (const button of actions) button.disabled = false;
        if (save) save.disabled = false;
      }
    }

    withdraw.addEventListener("click", () => {
      if (document.defaultView.confirm("Withdraw this classroom application?")) {
        perform(() => client.withdraw(id, application.version));
      }
    });
    edit.addEventListener("click", () => {
      const editor = document.createElement("form");
      const room = document.createElement("div");
      const initialStart = campusTimeInput(application.starts_at);
      const initialEnd = campusTimeInput(application.ends_at);
      const start = editField("starts_at", "Starts at (Shanghai time)", initialStart, "datetime-local");
      const end = editField("ends_at", "Ends at (Shanghai time)", initialEnd, "datetime-local");
      const purpose = editField("purpose", "Purpose", application.purpose);
      const save = actionButton("Save changes");
      save.type = "submit";
      const close = actionButton("Cancel edit");
      editor.append(
        room, start, end, purpose,
        paragraph(document, "Changing the room or time restarts approval."),
        save, " ", close,
      );
      const picker = mountRoomPicker(room, catalogue, { initialRoom: application.room_id });
      controls.insertBefore(editor, status);
      edit.hidden = true;
      withdraw.hidden = true;
      purpose.querySelector("textarea").focus();
      close.addEventListener("click", () => {
        if (submitting) return;
        editor.remove();
        status.hidden = true;
        edit.hidden = false;
        withdraw.hidden = false;
        edit.focus();
      });
      editor.addEventListener("submit", (event) => {
        event.preventDefault();
        if (picker.select.disabled) return;
        try {
          const payload = applicationPayload(editor);
          for (const field of ["starts_at", "ends_at"]) {
            if (campusTimeInput(payload[field]) === campusTimeInput(application[field])) {
              payload[field] = application[field];
            }
          }
          perform(() => client.edit(id, payload, application.version), save);
        } catch (error) {
          showError(status, error);
          editor.elements.namedItem(error.field)?.focus();
        }
      });
    });
  }

  async function loadList(reset = false) {
    if (!client) return;
    if (busy) {
      if (reset) refreshQueued = true;
      return;
    }
    if (reset) offset = 0;
    const pageOffset = offset;
    busy = true;
    more.disabled = true;
    listNotice.classList.remove("error-text");
    listNotice.textContent = "Loading your applications…";
    try {
      const page = await client.list(pageOffset);
      if (pageOffset === 0) list.replaceChildren();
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
        state.dataset.tone = applicationStatusTone(application);
        button.append(room, period, state);
        button.addEventListener("click", () => showDetail(application.application_id));
        row.append(button);
        list.append(row);
      }
      offset = pageOffset + page.items.length;
      total = page.total;
      more.textContent = "Load more";
      more.hidden = offset >= total || page.items.length === 0;
      listNotice.textContent = total === 0
        ? "You have no classroom applications yet."
        : `Showing ${offset} of ${total} applications.`;
    } catch (error) {
      showError(listNotice, error);
      more.textContent = "Retry loading applications";
      more.hidden = false;
    } finally {
      busy = false;
      more.disabled = false;
      if (refreshQueued) {
        refreshQueued = false;
        await loadList(true);
      }
    }
  }

  async function showDetail(id) {
    const currentDetail = ++selectedDetail;
    detail.replaceChildren(paragraph(document, "Loading application details…"));
    try {
      const application = await client.detail(id);
      if (currentDetail !== selectedDetail) return;
      const heading = document.createElement("h3");
      heading.textContent = application.room_id;
      const status = paragraph(
        document,
        applicationStatusLabel(application),
        "application-status",
      );
      status.dataset.tone = applicationStatusTone(application);
      const period = paragraph(
        document,
        `${formatTime(application.starts_at)} – ${formatTime(application.ends_at)}`,
      );
      const purpose = paragraph(document, application.purpose);
      detail.replaceChildren(heading, status, period, purpose);
      detail.append(paragraph(document, `Application ID: ${application.application_id}`));
      if (application.stage_deadline) {
        detail.append(paragraph(document, `Current approval deadline: ${formatTime(application.stage_deadline)}`));
      }
      if (application.rejection_reason) {
        detail.append(paragraph(document, `Reason: ${application.rejection_reason}`));
      }
      if (application.pending_action) {
        detail.append(paragraph(
          document,
          `Waiting to complete ${application.pending_action}. Refresh for an update.`,
        ));
      }
      appendApplicantActions(application, currentDetail);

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
        historyStatus.classList.remove("error-text");
        historyStatus.textContent = "Loading decision history…";
        try {
          const page = await client.events(id, eventOffset);
          if (currentDetail !== selectedDetail) return;
          for (const event of page.items) {
            const item = document.createElement("li");
            item.textContent = `${formatTime(event.at)} · ${event.action.replaceAll("_", " ")}${event.reason ? ` · ${event.reason}` : ""}`;
            history.append(item);
          }
          eventOffset += page.items.length;
          historyMore.textContent = "Load more history";
          historyMore.hidden = eventOffset >= page.total || page.items.length === 0;
          historyStatus.textContent = page.total === 0 ? "No decisions recorded yet." : "";
        } catch (error) {
          if (currentDetail === selectedDetail) {
            showError(historyStatus, error);
            historyMore.textContent = "Retry history";
            historyMore.hidden = false;
          }
        } finally {
          historyMore.disabled = false;
        }
      }
      historyMore.addEventListener("click", loadHistory);
      await loadHistory();
    } catch (error) {
      if (currentDetail !== selectedDetail) return;
      const retry = document.createElement("button");
      retry.type = "button";
      retry.className = "secondary";
      retry.textContent = "Retry details";
      retry.addEventListener("click", () => showDetail(id));
      detail.replaceChildren(paragraph(document, error.message, "error-text"), retry);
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
      showError(notice, error);
      form.elements.namedItem(error.field)?.focus();
      return;
    }
    submit.disabled = true;
    try {
      const created = await client.create(payload);
      form.reset();
      notice.textContent = "Application submitted. It is awaiting approval.";
      notice.hidden = false;
      notice.dataset.state = "success";
      notice.classList.remove("error-text");
      await loadList(true);
      await showDetail(created.application_id);
    } catch (error) {
      showError(notice, error);
    } finally {
      submit.disabled = false;
    }
  });

  more.addEventListener("click", () => loadList());
  if (!client) {
    notice.textContent = "Application submission requires the campus authentication integration.";
    notice.dataset.state = "warning";
    notice.hidden = false;
    listNotice.textContent = "Your applications will appear after authentication is connected.";
  } else {
    loadList();
  }
  return { roomPicker, refresh: () => loadList(true) };
}

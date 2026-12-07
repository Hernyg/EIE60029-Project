import {
  applicationClient, applicationStatusLabel, applicationStatusTone,
} from "./classroom-applications.js";
import { mountRoomPicker } from "./room-picker.js";

function textNode(document, tag, text, className) {
  const node = document.createElement(tag);
  node.textContent = text;
  if (className) node.className = className;
  return node;
}

function formatTime(value) {
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium", timeStyle: "short",
  }).format(new Date(value));
}

function stageOf(application) {
  if (application.status === "pending_level_1") return 1;
  if (application.status === "pending_level_2") return 2;
  return null;
}

export function reviewableInQueue(application, roomId, stage, now = Date.now()) {
  // Queue access is established by the M2 server. This only hides obsolete controls.
  return application.room_id === roomId && stageOf(application) === stage
    && !application.pending_action && Number.isInteger(application.version)
    && Date.parse(application.stage_deadline) > now;
}

export function mountApproverDashboard(root, { request, roomRequest } = {}) {
  const document = root.ownerDocument;
  const client = request ? applicationClient(request) : null;
  const queueForm = root.querySelector("#approval-queue-form");
  const stageInput = queueForm.querySelector('[name="stage"]');
  const queueButton = queueForm.querySelector('button[type="submit"]');
  const notice = root.querySelector("#approval-queue-notice");
  const list = root.querySelector("#approval-queue-list");
  const more = root.querySelector("#approval-queue-more");
  const detail = root.querySelector("#approval-detail");
  const roomPicker = mountRoomPicker(
    root.querySelector("#approval-room-picker"),
    roomRequest || (() => Promise.reject(new Error("Catalogue connection unavailable"))),
  );
  let scope = null;
  let offset = 0;
  let loading = false;
  let selection = 0;
  const authorizedIds = new Set();

  queueButton.disabled = !client;
  more.hidden = true;
  if (!client) {
    notice.textContent = "Approval review requires the campus authentication integration.";
    notice.dataset.state = "warning";
  }

  async function loadQueue(reset = false, preserveDetail = false) {
    if (!client || !scope || loading) return;
    if (reset) {
      authorizedIds.clear();
      more.hidden = true;
      if (!preserveDetail) {
        detail.replaceChildren(textNode(document, "p", "Loading approval queue…"));
      }
    }
    loading = true;
    queueButton.disabled = true;
    more.disabled = true;
    notice.textContent = "Loading applications awaiting a decision…";
    notice.dataset.state = "pending";
    notice.className = "";
    const pageOffset = reset ? 0 : offset;
    try {
      const page = await client.queue(scope.roomId, scope.stage, pageOffset);
      if (reset) {
        list.replaceChildren();
        offset = 0;
      }
      for (const application of page.items) {
        authorizedIds.add(application.application_id);
        const row = document.createElement("li");
        const button = textNode(document, "button", "", "application-row");
        button.type = "button";
        const state = textNode(document, "span", applicationStatusLabel(application),
          "application-status");
        state.dataset.tone = applicationStatusTone(application);
        button.replaceChildren(
          textNode(document, "span", application.room_id, "application-room"),
          textNode(document, "span", `${application.applicant_id} · ${
            formatTime(application.starts_at)} – ${formatTime(application.ends_at)}`,
          "application-period"),
          state,
        );
        button.addEventListener("click", () => showDetail(application.application_id));
        row.append(button);
        list.append(row);
      }
      offset += page.items.length;
      more.hidden = page.items.length === 0 || offset >= page.total;
      notice.textContent = page.total === 0
        ? "No applications await your decision for this room and stage."
        : `Showing ${offset} of ${page.total} applications awaiting review.`;
      notice.dataset.state = "neutral";
    } catch (error) {
      if (reset) {
        list.replaceChildren();
        if (!preserveDetail) {
          detail.replaceChildren(textNode(document, "p", "Review unavailable. Reload the queue."));
        }
      }
      notice.textContent = error.message;
      notice.dataset.state = "error";
      notice.className = "error-text";
      return;
    } finally {
      loading = false;
      queueButton.disabled = false;
      more.disabled = false;
    }
    notice.className = "";
  }

  function showApplication(application, message = "") {
    const heading = textNode(document, "h3", application.room_id);
    const state = textNode(document, "p", applicationStatusLabel(application), "application-status");
    state.dataset.tone = applicationStatusTone(application);
    const applicant = textNode(document, "p", `Applicant: ${application.applicant_id}`);
    const period = textNode(document, "p", `Requested: ${formatTime(application.starts_at)} – ${
      formatTime(application.ends_at)}`);
    const purpose = textNode(document, "p", `Purpose: ${application.purpose}`);
    const stage = stageOf(application);
    const stageLabel = textNode(document, "p", stage
      ? `Approval stage ${stage} · deadline ${formatTime(application.stage_deadline)}`
      : "Approval stage complete");
    const version = textNode(document, "p", `Application version ${application.version}`);
    detail.replaceChildren(heading, state, applicant, period, purpose, stageLabel, version);
    if (application.rejection_reason) {
      detail.append(textNode(document, "p", `Rejection reason: ${application.rejection_reason}`));
    }
    if (application.pending_action) {
      detail.append(textNode(document, "p", "A status change is pending. Refresh to check it."));
    }
    if (message) detail.append(textNode(document, "p", message, "decision-notice"));
  }

  async function showHistory(id, currentSelection) {
    const heading = textNode(document, "h4", "Decision history");
    const history = document.createElement("ol");
    const status = textNode(document, "p", "Loading decision history…");
    const historyMore = textNode(document, "button", "Load more history", "secondary");
    historyMore.type = "button";
    historyMore.hidden = true;
    detail.append(heading, history, status, historyMore);
    let eventOffset = 0;
    async function load() {
      historyMore.disabled = true;
      status.dataset.state = "pending";
      try {
        const page = await client.events(id, eventOffset);
        if (currentSelection !== selection) return;
        for (const event of page.items) {
          history.append(textNode(document, "li", `${formatTime(event.at)} · ${
            event.action.replaceAll("_", " ")}${event.reason ? ` · ${event.reason}` : ""}`));
        }
        eventOffset += page.items.length;
        historyMore.hidden = eventOffset >= page.total || page.items.length === 0;
        status.textContent = page.total === 0 ? "No decisions recorded yet." : "";
        status.dataset.state = "neutral";
      } catch (error) {
        if (currentSelection === selection) {
          status.textContent = error.message;
          status.dataset.state = "error";
        }
      } finally {
        historyMore.disabled = false;
      }
    }
    historyMore.addEventListener("click", load);
    await load();
  }

  function showActions(application, currentSelection) {
    if (!scope || !authorizedIds.has(application.application_id)
      || !reviewableInQueue(application, scope.roomId, scope.stage)) return;
    const form = document.createElement("form");
    form.className = "decision-form";
    const approve = textNode(document, "button", "Approve application");
    approve.type = "button";
    const reasonLabel = textNode(document, "label", "Rejection reason");
    const reason = document.createElement("textarea");
    reason.rows = 3;
    reason.maxLength = 2000;
    reasonLabel.append(reason);
    const reject = textNode(document, "button", "Reject application", "secondary");
    reject.type = "submit";
    const status = textNode(document, "p", "");
    status.role = "status";
    form.append(approve, reasonLabel, reject, status);
    detail.append(form);

    async function decide(action) {
      if (currentSelection !== selection || approve.disabled) return;
      if (!authorizedIds.has(application.application_id)) {
        status.textContent = "Reload the approval queue before deciding.";
        status.dataset.state = "error";
        return;
      }
      const rejectionReason = reason.value.trim();
      if (action === "reject" && !rejectionReason) {
        status.textContent = "Enter a reason before rejecting this application.";
        status.dataset.state = "error";
        reason.focus();
        return;
      }
      approve.disabled = reject.disabled = true;
      status.textContent = action === "approve" ? "Approving application…" : "Rejecting application…";
      status.dataset.state = "pending";
      try {
        const changed = action === "approve"
          ? await client.approve(application.application_id, scope.stage, application.version)
          : await client.reject(application.application_id, scope.stage, application.version, rejectionReason);
        if (currentSelection !== selection) return;
        const result = action === "approve" ? "Approval recorded." : "Rejection recorded.";
        showApplication(changed, `${result} The approval queue is refreshing.`);
        await loadQueue(true, true);
        // A completed decision may remove the approver's read access to this application.
        try {
          const fresh = await client.detail(application.application_id);
          if (currentSelection === selection) {
            showApplication(fresh, result);
            await showHistory(application.application_id, currentSelection);
          }
        } catch {
          if (currentSelection === selection) {
            detail.append(textNode(document, "p",
              "The decision is saved. This application is no longer in your review scope."));
          }
        }
      } catch (error) {
        if (currentSelection !== selection) return;
        status.textContent = error.message;
        status.dataset.state = "error";
        await loadQueue(true);
        if (currentSelection !== selection) return;
        await showDetail(application.application_id);
        if (selection === currentSelection + 1) {
          detail.prepend(textNode(document, "p", error.message, "error-text"));
        }
      } finally {
        approve.disabled = reject.disabled = false;
      }
    }
    approve.addEventListener("click", () => decide("approve"));
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      decide("reject");
    });
  }

  async function showDetail(id) {
    const currentSelection = ++selection;
    detail.replaceChildren(textNode(document, "p", "Loading application details…"));
    try {
      const application = await client.detail(id);
      if (currentSelection !== selection) return;
      showApplication(application);
      await showHistory(id, currentSelection);
      if (currentSelection === selection) showActions(application, currentSelection);
    } catch (error) {
      if (currentSelection === selection) {
        detail.replaceChildren(textNode(document, "p", error.message, "error-text"));
      }
    }
  }

  queueForm.addEventListener("submit", (event) => {
    event.preventDefault();
    if (!client) return;
    const roomId = roomPicker.select.value;
    const stage = Number(stageInput.value);
    if (!roomId || ![1, 2].includes(stage)) {
      notice.textContent = "Choose a room and approval stage.";
      notice.dataset.state = "error";
      return;
    }
    scope = { roomId, stage };
    selection += 1;
    detail.replaceChildren(textNode(document, "p", "Select an application to review."));
    loadQueue(true);
  });
  more.addEventListener("click", () => loadQueue());
  return { roomPicker, refresh: () => loadQueue(true) };
}

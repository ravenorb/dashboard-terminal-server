"use strict";
const $ = (selector) => document.querySelector(selector);
const el = (tag, text, cls) => {
  const n = document.createElement(tag);
  if (text != null) n.textContent = text;
  if (cls) n.className = cls;
  return n;
};
const glyphs = {
  monitor: "M4 3h16q2 0 2 2v11H2V5q0-2 2-2M12 16v5m-5 0h10",
  settings:
    "M10 2h4l1 3 2 1 3-1 2 4-2 2v2l2 2-2 4-3-1-2 1-1 3h-4l-1-3-2-1-3 1-2-4 2-2v-2L2 9l2-4 3 1 2-1z M15 12a3 3 0 1 1-6 0 3 3 0 0 1 6 0",
  refresh: "M20 9a8.5 8.5 0 1 0 0 6M20 3v6h-6",
  more: "M12 5v.5m0 6.5v.5m0 6.5v.5",
  edit: "M3 21l5-1L21 7l-4-4L4 16zM14 6l4 4",
  restart:
    "M4 12a8 8 0 0 1 14-5l2 2m0-6v6h-6M20 12a8 8 0 0 1-14 5l-2-2m0 6v-6h6",
  disconnect:
    "M2 2l20 20M8 9l-4 4a5 5 0 0 0 7 7l4-4M14 6l2-2a4 4 0 0 1 6 6l-3 3",
  clear: "M4 21v-2a8 6 0 0 1 16 0v2M16 7a4 4 0 1 1-8 0 4 4 0 1 1 8 0",
  remove: "M3 6h18M9 6V3h6v3M5 6l1 15h12l1-15M10 10v7m4-7v7",
};
function icon(name) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  const path = document.createElementNS(svg.namespaceURI, "path");
  for (const [k, v] of Object.entries({
    viewBox: "0 0 24 24",
    fill: "none",
    stroke: "currentColor",
    "stroke-width": name === "more" ? 4 : 1.9,
    "stroke-linecap": "round",
    "stroke-linejoin": "round",
    "aria-hidden": true,
  }))
    svg.setAttribute(k, v);
  path.setAttribute("d", glyphs[name]);
  svg.append(path);
  return svg;
}
$("#logo").append(icon("monitor"));
$("#settings").prepend(icon("settings"));
const editor = $("#editor"),
  fields = editor.elements;
let state,
  pending = false,
  editing = false;
async function request(body) {
  const response = await fetch(
    body ? "api/action" : "api/terminals",
    body
      ? {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-DTS": "1" },
          body: JSON.stringify(body),
        }
      : { cache: "no-store" },
  );
  if (!response.headers.get("Content-Type")?.includes("application/json"))
    throw Error("Session unavailable. Reopen the app in Home Assistant.");
  const data = await response.json();
  if (!response.ok) throw Error(data.error || "Request failed");
  return data;
}
async function execute(body, success) {
  if (pending) return;
  const error = $("dialog[open] [role=alert]") || $("#error");
  error.textContent = "";
  pending = true;
  try {
    const result = await request(body);
    if (success) success(result);
    if (result.skipped?.length)
      error.textContent =
        "Skipped offline terminals: " + result.skipped.join(", ");
  } catch (e) {
    error.textContent = e.message;
  } finally {
    pending = false;
    await load(true);
  }
}
function edit(row) {
  editing = !!row;
  $("#heading").textContent = row ? "Edit terminal" : "Add terminal";
  for (const key of ["name", "username", "group", "dashboard", "timeout"])
    fields[key].value =
      row?.[key] ?? { group: "default", timeout: 0 }[key] ?? "";
  fields.username.readOnly = editing;
  fields.password.value = "";
  fields.password.required = !editing || row.locked;
  fields.password.placeholder = fields.password.required
    ? "At least 12 characters"
    : "Leave blank to keep current password";
  fields.choices.value = Object.entries(row?.dashboards ?? {})
    .map(([k, v]) => k + " = " + v)
    .join("\n");
  $("#edit [role=alert]").textContent = "";
  $("#edit").showModal();
}
editor.onsubmit = (e) => {
  e.preventDefault();
  const { password, choices, ...terminal } = Object.fromEntries(
    new FormData(editor),
  );
  terminal.timeout = Number(terminal.timeout);
  terminal.dashboards = Object.create(null);
  for (const line of choices.split("\n").filter((s) => s.trim())) {
    const i = line.indexOf("="),
      name = line.slice(0, i).trim();
    if (i < 1 || name in terminal.dashboards) {
      $("#edit [role=alert]").textContent =
        "Each line needs a unique name = URL.";
      return;
    }
    terminal.dashboards[name] = line.slice(i + 1).trim();
  }
  execute({ action: editing ? "edit" : "add", terminal, password }, () =>
    $("#edit").close(),
  );
};
$("#edit").onclose = () => editor.reset();
$("#add").onclick = () => edit(null);
for (const button of document.querySelectorAll("[data-close]"))
  button.onclick = () => button.closest("dialog").close();
function confirmAction(title, detail, callback) {
  const modal = $("#confirm");
  $("#confirm h2").textContent = title;
  $("#confirm p").textContent = detail;
  modal.returnValue = "";
  modal.onclose = () => {
    if (modal.returnValue === "yes") callback();
  };
  modal.showModal();
}
$("#settings").onclick = () => {
  if (!state) return;
  $("#defaults").replaceChildren();
  for (const [key, name] of Object.entries({
    ha_url: "Home Assistant",
    rdp_host: "RDP certificate host",
    session_timeout: "Timeout (seconds)",
    max_sessions: "Session limit",
    session_memory_mb: "RSS cutoff (MiB)",
    renderer_limit: "Renderer target",
  })) {
    $("#defaults").append(
      el("dt", name),
      el("dd", state.settings[key] || "Off"),
    );
  }
  $("#host").value = state.hostname;
  $("#pin").value = state.fingerprint;
  $("#server [role=alert]").textContent = "";
  $("#server").showModal();
};
$("#rotate").onclick = () =>
  confirmAction(
    "Generate a token?",
    "This revokes the previous integration token immediately.",
    () =>
      execute({ action: "rotate" }, (result) => {
        $("#secret").hidden = false;
        $("#secret input").value = result.token;
      }),
  );
$("#server").onclose = () => {
  $("#secret input").value = "";
  $("#secret").hidden = true;
};
for (const field of document.querySelectorAll("#server input"))
  field.onclick = () => field.select();
function button(name, title, action, visible = false, disabled = false) {
  const b = el("button");
  b.append(icon(name));
  b.title = title;
  b.setAttribute("aria-label", title);
  if (visible) b.append(title);
  b.disabled = disabled;
  b.onclick = action;
  return b;
}
function pair(top, bottom, strong = false) {
  const box = el("div");
  box.append(el(strong ? "strong" : "span", top), el("small", bottom));
  return box;
}
function duration(seconds) {
  if (seconds === null) return "No session";
  return [
    Math.floor(seconds / 3600),
    Math.floor((seconds % 3600) / 60),
    seconds % 60,
  ]
    .map((n) => String(n).padStart(2, "0"))
    .join(":");
}
function closeMenu() {
  $(".menu")?.remove();
  $('[aria-expanded="true"]')?.setAttribute("aria-expanded", "false");
}
document.addEventListener("click", (e) => {
  if (!e.target.closest(".actions")) closeMenu();
});
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") closeMenu();
});
function render(row) {
  const card = el("article", null, "row"),
    identity = el("div", null, "identity"),
    device = el("span", null, "device");
  device.append(icon("monitor"));
  identity.append(
    device,
    pair(row.name, row.username + " · " + row.group, true),
  );
  const off = row.uptime === null,
    username = row.username;
  const status = pair(
    row.connected ? "Connected" : "Disconnected",
    row.locked
      ? "Set RDP password"
      : row.healthy
        ? "Browser healthy"
        : off
          ? "Browser stopped"
          : "Browser unavailable",
    true,
  );
  status.firstChild.prepend(
    el("span", null, "dot" + (row.connected ? " online" : "")),
  );
  const select = el("select");
  select.setAttribute("aria-label", row.name + " dashboard");
  for (const [key, url] of Object.entries(row.dashboards)) {
    const option = el("option", key);
    option.selected = row.current ? key === row.current : url === row.dashboard;
    select.append(option);
  }
  select.disabled = off;
  const act = (action, extra = {}) =>
    execute({ action, target: { username }, ...extra });
  select.onchange = () => act("navigate", { dashboard: select.value });
  const session = pair(row.resolution || "—", duration(row.uptime));
  session.append(
    el(
      "small",
      row.last_connected
        ? "Last " + new Date(row.last_connected).toLocaleString()
        : "Never connected",
    ),
  );
  const actions = el("div", null, "actions");
  const more = button("more", "More actions for " + row.name, () => {
    const open = more.getAttribute("aria-expanded") === "true";
    closeMenu();
    if (open) return;
    more.setAttribute("aria-expanded", "true");
    const menu = el("div", null, "menu");
    const destructive = (key, title) =>
      button(
        key,
        title,
        () =>
          confirmAction(
            title + " · " + row.name + "?",
            "This ends the session and permanently erases its browser data.",
            () => execute({ action: key, username }),
          ),
        true,
      );
    menu.append(
      button("edit", "Edit terminal", () => edit(row), true),
      button(
        "restart",
        "Restart browser",
        () => act("restart_browser"),
        true,
        off,
      ),
      button(
        "disconnect",
        "Disconnect",
        () => act("disconnect"),
        true,
        !row.connected,
      ),
      destructive("clear", "Clear profile"),
      destructive("remove", "Remove terminal"),
    );
    menu.lastChild.className = "danger";
    menu.onclick = closeMenu;
    actions.append(menu);
  });
  more.setAttribute("aria-expanded", "false");
  actions.append(
    button(
      "refresh",
      "Refresh " + row.name,
      () => act("refresh"),
      false,
      !row.healthy,
    ),
    more,
  );
  card.append(
    identity,
    status,
    select,
    session,
    pair("CPU " + row.cpu + "%", row.memory_mb + " MiB"),
    actions,
  );
  return card;
}
const eventNames = {
  ready: "Session manager started",
  rdp_listening: "xRDP listening on container port 3389",
  rdp_incoming: "TCP connection received",
  rdp_tls_selected: "Client and server selected TLS",
  rdp_tls_established: "TLS established",
  rdp_tls_required: "Client did not request TLS. Check its RDP security mode.",
  rdp_certificate_rejected:
    "Client rejected the certificate. Check trust, address and clock.",
  rdp_certificate_unreadable: "Server cannot read its TLS certificate or key",
  rdp_tls_incompatible: "Incompatible TLS version or cipher",
  rdp_tls_failed: "TLS handshake failed or the client closed the connection",
  rdp_negotiation_failed: "RDP negotiation stopped",
  rdp_login_rejected:
    "Login rejected. Check the RDP account, domain and password.",
  rdp_login_accepted: "RDP login accepted",
  rdp_session_unavailable: "Unable to allocate a graphical session",
  session_start: "Graphical session started",
  session_end: "Graphical session ended",
  agent_lost: "Session agent stopped responding",
  connected: "Dashboard connected",
  disconnected: "Dashboard disconnected",
  browser_retry: "Browser restarting after a failure",
  session_limit: "Timeout or memory cutoff reached",
};
const tlsReasons = new Map([
  [
    "unsupported_protocol",
    "Server rejected the protocol. RDP requires TLS 1.2 or 1.3.",
  ],
  ["peer_version_alert", "Client reported a TLS version mismatch."],
  ["no_shared_cipher", "Client and server have no shared TLS cipher."],
]);
const logPanel = $("#diagnostics");
let logTimer, logRequest;
async function readEvents() {
  if (!logPanel.open) return;
  const controller = new AbortController();
  logRequest = controller;
  const timeout = setTimeout(() => controller.abort(), 8000);
  const status = $("#log-status");
  try {
    const response = await fetch("api/diagnostics", {
      cache: "no-store",
      signal: controller.signal,
    });
    if (!response.ok) throw Error();
    const { events } = await response.json();
    if (logRequest !== controller) return;
    const rows = events.map((item) => {
      const row = el("li");
      const stamp = el("time", new Date(item.time).toLocaleString());
      stamp.dateTime = item.time;
      row.append(
        stamp,
        [
          (item.event === "rdp_tls_incompatible" &&
            tlsReasons.get(item.reason)) ||
            eventNames[item.event] ||
            item.event,
          item.source,
          item.protocol,
          item.user,
        ]
          .filter(Boolean)
          .join(" · "),
      );
      return row;
    });
    $("#events").replaceChildren(...rows);
    status.textContent =
      "Updated " +
      new Date().toLocaleTimeString() +
      " · Refreshes every 2 seconds";
  } catch {
    if (logRequest === controller)
      status.textContent = "Live log unavailable. Retrying…";
  } finally {
    clearTimeout(timeout);
    if (logPanel.open && logRequest === controller)
      logTimer = setTimeout(readEvents, 2000);
  }
}
logPanel.ontoggle = () => {
  clearTimeout(logTimer);
  logRequest?.abort();
  logRequest = null;
  if (logPanel.open) readEvents();
};
let generation = 0;
async function load(force = false) {
  if (
    !force &&
    (pending || $(".menu") || document.activeElement?.tagName === "SELECT")
  )
    return;
  const id = ++generation;
  try {
    const data = await request();
    if (id !== generation) return;
    state = data;
    const rows = data.terminals,
      head = el("div", null, "columns");
    for (const key of [
      "Terminal",
      "Connection",
      "Dashboard",
      "Session",
      "Resources",
      "",
    ])
      head.append(el("span", key));
    $("#count").textContent =
      rows.filter((r) => r.connected).length +
      " connected · " +
      rows.length +
      " total";
    $("#list").replaceChildren(
      ...(rows.length
        ? [head, ...rows.map(render)]
        : [el("p", "Add a terminal to set up its first RDP login.", "empty")]),
    );
  } catch (e) {
    if (id === generation) {
      $("#count").textContent = "Status unavailable";
      $("#list").replaceChildren(el("p", e.message, "empty"));
    }
  }
}
load();
setInterval(load, 5000);

const API_BASE = window.location.port === "5173"
  ? `${window.location.protocol}//${window.location.hostname}:8000`
  : window.location.origin;
const STAGES = [
  "Order Confirmed & Measurement Scheduled",
  "Design & Cutting",
  "Welding & Fabrication",
  "Finishing & Painting",
  "Quality Check",
  "Ready for Delivery / Installation",
  "Completed",
];
const CATEGORIES = [
  "Steel Windows", "Doors", "Staircases", "Railings", "Rolling Shutters",
  "Collapsible Gates", "Truss Works", "S.S. Works",
];
const icons = {
  grid: '<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>',
  orders: '<path d="M8 4h11a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h1"/><path d="M8 2h8v4H8zM8 11h8M8 15h8M8 19h4"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  chart: '<path d="M3 3v18h18"/><path d="m19 9-5 5-4-4-5 5"/>',
  search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-4-4"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  spark: '<path d="m12 3 1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8L12 3z"/><path d="m19 16 .8 2.2L22 19l-2.2.8L19 22l-.8-2.2L16 19l2.2-.8L19 16z"/>',
  eye: '<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
  bell: '<path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9M10 21h4"/>',
};
const svg = (name) => `<svg viewBox="0 0 24 24" aria-hidden="true">${icons[name] || icons.grid}</svg>`;
const esc = (value = "") => String(value).replace(/[&<>"']/g, (char) => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
}[char]));
const money = (value) => new Intl.NumberFormat("en-IN", {
  style: "currency", currency: "INR", maximumFractionDigits: 0,
}).format(Number(value || 0));
const fmtDate = (value) => new Date(`${value}T00:00:00`).toLocaleDateString("en-IN", {
  day: "2-digit", month: "short", year: "numeric",
});
const fmtStamp = (value) => new Date(value).toLocaleString("en-IN", {
  day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit",
});
const stageClass = (stage) => `stage-${Math.max(0, STAGES.indexOf(stage))}`;
const initials = (name) => name.split(/\s+/).slice(0, 2).map((part) => part[0] || "").join("").toUpperCase();
let allOrders = [];
let categories = CATEGORIES;
let currentRole = "";
let currentUsername = "";
let warrantyTimer;

async function api(path, options = {}) {
  const response = await fetch(`${API_BASE}${path}`, { credentials: "include", ...options });
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    const error = new Error(body.detail || `Request failed (${response.status})`);
    error.status = response.status;
    if (response.status === 401 && !path.startsWith("/api/auth/") && !path.startsWith("/api/track/")) {
      renderLogin("Your session expired. Sign in again to continue.");
    }
    throw error;
  }
  return body;
}

function toast(message, type = "") {
  const root = document.getElementById("toast-root");
  root.innerHTML = `<div class="toast ${type}">${esc(message)}</div>`;
  window.setTimeout(() => { root.innerHTML = ""; }, 4200);
}

function renderLogin(message = "") {
  window.clearInterval(warrantyTimer);
  document.getElementById("modal-root").innerHTML = "";
  document.getElementById("app").innerHTML = `
    <main class="auth-page">
      <section class="auth-card">
        <div class="brand-mark">SS</div>
        <div class="brand-title">Shiva Shakthi Engineering Works</div>
        <div class="brand-subtitle">Workshop sign in</div>
        <h1>Welcome back</h1>
        <p class="auth-description">Sign in with your assigned owner or employee account.</p>
        <form id="login-form">
          <label class="field-wrap"><span class="field-label">Username</span><input class="field" name="username" autocomplete="username" required></label>
          <label class="field-wrap"><span class="field-label">Password</span><input class="field" name="password" type="password" autocomplete="current-password" required></label>
          <p class="auth-error ${message ? "" : "hidden"}" role="alert">${esc(message)}</p>
          <button class="button button-primary auth-submit" type="submit">Sign in</button>
        </form>
        <p class="auth-contact">Kaggadasapura, C. V. Raman Nagar, Bengaluru - 560093<br>D. Lakshmanan · +91 99009 97849</p>
      </section>
    </main>`;
  document.getElementById("login-form").addEventListener("submit", signIn);
}

async function signIn(event) {
  event.preventDefault();
  const form = event.currentTarget;
  const button = form.querySelector('[type="submit"]');
  const credentials = Object.fromEntries(new FormData(form));
  button.disabled = true;
  button.textContent = "Signing in...";
  try {
    const user = await api("/api/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(credentials),
    });
    await openWorkspace(user);
  } catch (error) {
    renderLogin(error.message);
  }
}

async function openWorkspace(user) {
  currentRole = user.role;
  currentUsername = user.username;
  const meta = await api("/api/meta");
  categories = meta.categories;
  renderDashboard();
  await loadOrders();
}

function renderDashboard() {
  const isOwner = currentRole === "owner";
  document.getElementById("app").innerHTML = `
    <div class="shell">
      <aside class="sidebar">
        <div class="brand"><div class="brand-mark">SS</div><div class="brand-copy"><div class="brand-title">Shiva Shakthi<br>Engineering Works</div><div class="brand-subtitle">Workshop desk</div></div></div>
        <div class="nav-caption">Workspace</div>
        <nav class="nav">
          ${isOwner ? `
            <button class="nav-btn active" data-view="overview">${svg("grid")}<span>Overview</span></button>
            <button class="nav-btn" data-view="orders">${svg("orders")}<span>Active orders</span></button>
            <button class="nav-btn" data-view="delivery">${svg("clock")}<span>Delivery schedule</span></button>
            <button class="nav-btn" data-view="past">${svg("search")}<span>Past works</span></button>
            <button class="nav-btn" data-view="warranty">${svg("clock")}<span>Warranty</span></button>
            <button class="nav-btn" data-view="employees">${svg("orders")}<span>Employees</span></button>
          ` : `<button class="nav-btn active" data-view="queue">${svg("orders")}<span>Workshop queue</span></button>`}
        </nav>
        <div class="sidebar-spacer"></div>
        <div class="workshop-card"><span class="live-dot"></span><strong>Workshop is active</strong><p>Keep clients in the loop with timely progress updates.</p></div>
        <div class="sidebar-footer"><strong>Shiva Shakthi Works</strong><br>Kaggadasapura, C. V. Raman Nagar<br>Bengaluru - 560093<br>D. Lakshmanan · +91 99009 97849</div>
      </aside>
      <main class="main">
        <header class="topbar">
          <div class="crumbs"><span>Workspace</span><span> / </span><strong id="breadcrumb">Overview</strong></div>
          <div class="top-actions">
            <button class="icon-btn" id="assistant-open" aria-label="Open AI assistant">${svg("spark")}</button>
            ${isOwner ? `<button class="icon-btn" id="notification-button" title="Email notifications are logged per order">${svg("bell")}</button>` : ""}
            <div class="profile"><div class="avatar">${esc(initials(currentUsername))}</div><div><div class="profile-name">${esc(currentUsername)}</div><div class="profile-role">${isOwner ? "Owner" : "Employee"}</div></div></div>
            <button class="button button-quiet button-sm" id="logout">Sign out</button>
          </div>
        </header>
        <section class="content">
          <div class="page-heading">
            <div><div class="eyebrow" id="page-eyebrow">${isOwner ? "Workshop overview" : "Workshop queue"}</div><h1 id="page-title">${isOwner ? "Good work starts with a clear view." : "Move every job forward."}</h1><p class="heading-sub" id="page-subtitle">${isOwner ? "Your orders, progress, and what needs attention today." : "Active fabrication orders and the next workshop action."}</p></div>
            ${isOwner ? `<button class="button button-primary" id="new-order">${svg("plus")} New work order</button>` : ""}
          </div>
          <div id="kpi-grid" class="kpis ${isOwner ? "" : "hidden"}"></div>
          <section class="table-card" id="active-orders-section">
            <div class="table-head">
              <div><h2 class="table-title" id="table-title">Recent work orders</h2><p class="table-sub" id="table-sub">Keep every fabrication job moving forward.</p></div>
              <div class="table-controls">
                <label class="search-box">${svg("search")}<input class="search-input" id="order-search" placeholder="Search orders, clients..." aria-label="Search orders"></label>
                <select class="filter-select" id="stage-filter" aria-label="Filter by stage"><option value="">All stages</option>${STAGES.map((stage) => `<option>${esc(stage)}</option>`).join("")}</select>
              </div>
            </div>
            <div class="table-wrap"><table>
              <thead><tr><th>Order / Client</th><th>Work details</th>${isOwner ? "<th>Estimated value</th>" : ""}<th>Due date</th><th>Current stage</th><th>Action</th></tr></thead>
              <tbody id="orders-body"></tbody>
            </table></div>
            <div class="table-bottom"><span id="order-count">Loading orders...</span><span>Progress updates are <strong>emailed to clients</strong></span></div>
          </section>
          <div id="schedule-section" class="hidden" style="margin-top:25px"><h2 class="section-title">Delivery schedule · next 14 days</h2><div class="table-card"><div class="table-wrap"><table><thead><tr><th>Due date</th><th>Order</th><th>Client</th><th>Work</th><th>Stage</th></tr></thead><tbody id="schedule-body"></tbody></table></div></div></div>
          ${isOwner ? `
            <section id="past-works-section" class="owner-block hidden">
              <div class="section-heading"><div><h2 class="section-title">Past works</h2><p class="table-sub">Search completed orders by client, order ID, category, or site location.</p></div>
                <div class="table-controls"><label class="search-box">${svg("search")}<input class="search-input" id="past-search" placeholder="Search past works..." aria-label="Search past works"></label>
                  <select class="filter-select" id="past-category-filter" aria-label="Filter past works by category"><option value="">All categories</option>${categories.map((category) => `<option>${esc(category)}</option>`).join("")}</select></div>
              </div>
              <div class="table-card"><div class="table-wrap"><table><thead><tr><th>Order / Client</th><th>Category</th><th>Site location</th><th>Completed</th><th>Warranty</th></tr></thead><tbody id="past-works-body"></tbody></table></div></div>
            </section>
            <section id="warranty-section" class="owner-block hidden">
              <div class="section-heading"><div><h2 class="section-title">Warranty countdown</h2><p class="table-sub">Active and completed orders · live time remaining to expiry.</p></div></div>
              <div class="table-card"><div class="table-wrap"><table><thead><tr><th>Order / Client</th><th>Warranty starts</th><th>Duration</th><th>Expiry date</th><th>Status / remaining time</th></tr></thead><tbody id="warranty-body"></tbody></table></div></div>
            </section>
            <section id="employee-management-section" class="owner-block hidden">
              <div class="section-heading"><div><h2 class="section-title">Employee accounts</h2><p class="table-sub">Create workshop logins and control employee access.</p></div></div>
              <section class="table-card employee-form-card">
                <div class="table-head"><div><h3 class="table-title">Add Employee</h3><p class="table-sub">Create an employee username and temporary password.</p></div></div>
                <form id="employee-form" class="employee-form">
                  <label class="field-wrap"><span class="field-label">Employee name</span><input class="field" name="employee_name" minlength="2" maxlength="120" required></label>
                  <label class="field-wrap"><span class="field-label">Username</span><input class="field" name="username" minlength="3" maxlength="120" autocomplete="off" required></label>
                  <label class="field-wrap employee-password-field"><span class="field-label">Temporary password</span><input class="field" name="password" type="text" minlength="12" maxlength="72" autocomplete="new-password" required></label>
                  <div class="employee-form-actions">
                    <button class="button button-soft button-sm" id="generate-employee-password" type="button">Generate Password</button>
                    <button class="button button-quiet button-sm" id="copy-employee-credentials" type="button">Copy Credentials</button>
                    <button class="button button-primary button-sm" type="submit">Add Employee</button>
                  </div>
                  <p id="employee-form-status" class="employee-form-status" aria-live="polite"></p>
                </form>
              </section>
              <section class="table-card employee-list-card">
                <div class="table-head"><div><h3 class="table-title">Registered employees</h3><p class="table-sub">Disabled employees cannot sign in; active sessions are revoked when access changes.</p></div></div>
                <div class="table-wrap"><table><thead><tr><th>Employee</th><th>Username</th><th>Status</th><th>Created</th><th>Access</th></tr></thead><tbody id="employees-body"></tbody></table></div>
              </section>
            </section>
          ` : ""}
        </section>
      </main>
    </div>
    <aside class="assistant-drawer" id="assistant-drawer">
      <div class="assistant-head"><div class="assistant-title"><div class="assistant-spark">✦</div><div>Workshop copilot<small>Answers grounded in your order book</small></div></div><button class="close-btn" id="assistant-close" aria-label="Close assistant">×</button></div>
      <div class="assistant-content"><div class="assistant-welcome"><strong>${isOwner ? "How can I help today?" : "Parse a site measurement note."}</strong><br>${isOwner ? "Ask about bottlenecks, order stages, and upcoming deliveries—or draft a clear client update." : "Paste workshop measurements to extract dimensions and material specifications."}</div>
        <div class="suggestions">${isOwner ? '<button class="suggestion" data-prompt="Which active orders are due in the next 14 days?">Which orders are due soon?</button><button class="suggestion" data-prompt="Where are the current bottlenecks in the workshop?">Show workshop bottlenecks</button>' : ""}<button class="suggestion" data-mode="measurements" data-prompt="Parse these measurements: 3 steel windows, each 1200 x 1500 mm, MS box section, 2 mm thick">Parse site measurements</button></div>
        <div class="assistant-messages" id="assistant-messages"></div>
      </div>
      <form class="assistant-form" id="assistant-form">
        <div class="assistant-controls"><select class="select" id="assistant-mode" aria-label="Assistant mode">${isOwner ? '<option value="ask">Ask about orders</option><option value="draft">Draft client update</option>' : ""}<option value="measurements">Parse measurements</option></select></div>
        <div class="assistant-compose"><textarea class="textarea" id="assistant-input" rows="2" placeholder="Ask your workshop copilot..." required></textarea><button class="send-btn" id="assistant-send" aria-label="Send message">↑</button></div>
        <p class="assistant-hint">AI responses can be reviewed before sharing with a client.</p>
      </form>
    </aside>`;
  renderKpis();
  renderOrders();
  renderPastWorks();
  renderWarranty();
  bindDashboardEvents();
  if (currentRole === "owner") loadEmployees().catch((error) => toast(error.message, "error"));
}

function renderKpis() {
  const active = allOrders.filter((order) => order.stage !== STAGES[6]);
  const inFabrication = allOrders.filter((order) => [STAGES[1], STAGES[2], STAGES[3], STAGES[4]].includes(order.stage));
  const ready = allOrders.filter((order) => order.stage === STAGES[5]);
  const completed = allOrders.filter((order) => order.stage === STAGES[6]);
  const items = [
    ["Active orders", active.length, "Across all workshop stages", "orders"],
    ["In fabrication", inFabrication.length, "Design, welding & finishing", "chart"],
    ["Ready for installation", ready.length, "Awaiting delivery or fitting", "clock"],
    ["Completed orders", completed.length, "Successfully handed over", "grid"],
  ];
  document.getElementById("kpi-grid").innerHTML = items.map(([label, value, note, icon]) => `
    <article class="kpi"><div class="kpi-top"><span>${label}</span><span class="kpi-icon">${svg(icon)}</span></div><div class="kpi-value">${value}</div><div class="kpi-foot">${note}</div></article>`).join("");
}

function visibleOrders() {
  const query = document.getElementById("order-search")?.value.trim().toLowerCase() || "";
  const stage = document.getElementById("stage-filter")?.value || "";
  const view = document.querySelector(".nav-btn.active")?.dataset.view || "overview";
  return allOrders.filter((order) => {
    if (order.stage === STAGES[6]) return false;
    const matchesText = !query || [order.id, order.client_name, order.category, order.site_address].join(" ").toLowerCase().includes(query);
    const matchesStage = !stage || order.stage === stage;
    const dueWithin14 = new Date(`${order.estimated_completion_date}T23:59:59`) <= Date.now() + 14 * 86400000;
    const matchesView = view !== "delivery" || dueWithin14;
    return matchesText && matchesStage && matchesView;
  });
}

function renderOrders() {
  const body = document.getElementById("orders-body");
  if (!body) return;
  const orders = visibleOrders();
  body.innerHTML = orders.length ? orders.map((order, index) => {
    const step = STAGES.indexOf(order.stage);
    const dueSoon = new Date(`${order.estimated_completion_date}T00:00:00`) < new Date();
    return `<tr>
      <td><div class="client-cell"><span class="client-avatar tone-${index % 3}">${esc(initials(order.client_name))}</span><div><button class="order-link" data-details="${esc(order.id)}">${esc(order.id)}</button><div class="client-name">${esc(order.client_name)}</div><div class="client-phone">${esc(order.client_phone)}</div></div></div></td>
      <td><div class="job-name">${esc(order.category)}</div><div class="job-spec">${esc(order.dimensions)} · ${esc(order.material_specs)}</div></td>
      ${currentRole === "owner" ? `<td class="amount">${money(order.quoted_amount)}</td>` : ""}
      <td class="due-date ${dueSoon && step < 6 ? "overdue" : ""}">${fmtDate(order.estimated_completion_date)}</td>
      <td><span class="stage-pill ${stageClass(order.stage)}">${esc(order.stage)}</span></td>
      <td><div class="row-actions"><button class="advance-btn" data-advance="${esc(order.id)}">Update progress →</button><button class="view-btn" data-details="${esc(order.id)}" aria-label="View order">${svg("eye")}</button></div></td>
    </tr>`;
  }).join("") : `<tr><td colspan="${currentRole === "owner" ? 6 : 5}"><div class="empty-state">No active work orders match your filters.</div></td></tr>`;
  document.getElementById("order-count").innerHTML = `Showing <strong>${orders.length}</strong> of <strong>${allOrders.length}</strong> work orders`;
  if (document.getElementById("schedule-section")) renderSchedule();
}

function renderPastWorks() {
  const body = document.getElementById("past-works-body");
  if (!body) return;
  const query = document.getElementById("past-search")?.value.trim().toLowerCase() || "";
  const category = document.getElementById("past-category-filter")?.value || "";
  const completed = allOrders.filter((order) => order.stage === STAGES[6]
    && (!category || order.category === category)
    && (!query || [order.id, order.client_name, order.category, order.site_address].join(" ").toLowerCase().includes(query)));
  body.innerHTML = completed.length ? completed.map((order) => `<tr>
    <td><button class="order-link" data-details="${esc(order.id)}">${esc(order.id)}</button><div class="client-name">${esc(order.client_name)}</div></td>
    <td>${esc(order.category)}</td><td>${esc(order.site_address)}</td><td>${fmtDate(order.progress[order.progress.length - 1].created_at.slice(0, 10))}</td>
    <td>${fmtDate(order.warranty_expiry_date)}</td></tr>`).join("")
    : '<tr><td colspan="5"><div class="empty-state">No completed work matches your search.</div></td></tr>';
}

function renderWarranty() {
  const body = document.getElementById("warranty-body");
  if (!body) return;
  const now = new Date();
  body.innerHTML = allOrders.length ? allOrders.map((order) => {
    const start = new Date(`${order.warranty_start_date}T00:00:00`);
    const startDays = Math.ceil((start - now) / 86400000);
    const expiry = new Date(`${order.warranty_expiry_date}T23:59:59`);
    const days = Math.ceil((expiry - now) / 86400000);
    let status;
    let badge;
    if (startDays > 0) {
      status = `Starts in ${startDays} day${startDays === 1 ? "" : "s"}`;
      badge = "warranty-active";
    } else if (days < 0) {
      status = "Expired";
      badge = "warranty-expired";
    } else if (days <= 30) {
      status = `Expiring soon · ${days} day${days === 1 ? "" : "s"} remaining`;
      badge = "warranty-soon";
    } else {
      const months = Math.floor(days / 30.4375);
      const remainingDays = Math.round(days - months * 30.4375);
      status = `${months ? `${months} month${months === 1 ? "" : "s"} ` : ""}${remainingDays} day${remainingDays === 1 ? "" : "s"} remaining`;
      badge = "warranty-active";
    }
    return `<tr><td><button class="order-link" data-details="${esc(order.id)}">${esc(order.id)}</button><div class="client-name">${esc(order.client_name)}</div></td>
      <td>${fmtDate(order.warranty_start_date)}</td><td>${esc(order.warranty_duration_months)} months</td><td>${fmtDate(order.warranty_expiry_date)}</td>
      <td><span class="warranty-badge ${badge}" data-warranty-start="${esc(order.warranty_start_date)}" data-warranty-expiry="${esc(order.warranty_expiry_date)}">${status}</span></td></tr>`;
  }).join("") : '<tr><td colspan="5"><div class="empty-state">No orders have warranty details yet.</div></td></tr>';
  window.clearInterval(warrantyTimer);
  warrantyTimer = window.setInterval(updateWarrantyCountdowns, 60000);
}

function updateWarrantyCountdowns() {
  document.querySelectorAll("[data-warranty-expiry]").forEach((badge) => {
    const startDays = Math.ceil((new Date(`${badge.dataset.warrantyStart}T00:00:00`) - new Date()) / 86400000);
    const days = Math.ceil((new Date(`${badge.dataset.warrantyExpiry}T23:59:59`) - new Date()) / 86400000);
    if (startDays > 0) {
      badge.textContent = `Starts in ${startDays} day${startDays === 1 ? "" : "s"}`;
      badge.className = "warranty-badge warranty-active";
    } else if (days < 0) {
      badge.textContent = "Expired";
      badge.className = "warranty-badge warranty-expired";
    } else if (days <= 30) {
      badge.textContent = `Expiring soon · ${days} day${days === 1 ? "" : "s"} remaining`;
      badge.className = "warranty-badge warranty-soon";
    } else {
      const months = Math.floor(days / 30.4375);
      const remainingDays = Math.round(days - months * 30.4375);
      badge.textContent = `${months ? `${months} month${months === 1 ? "" : "s"} ` : ""}${remainingDays} day${remainingDays === 1 ? "" : "s"} remaining`;
    }
  });
}

function renderSchedule() {
  const body = document.getElementById("schedule-body");
  if (!body) return;
  const upcoming = allOrders.filter((order) =>
    order.stage !== STAGES[6] && new Date(`${order.estimated_completion_date}T23:59:59`) <= Date.now() + 14 * 86400000,
  ).sort((a, b) => a.estimated_completion_date.localeCompare(b.estimated_completion_date));
  body.innerHTML = upcoming.length ? upcoming.map((order) => `<tr><td class="due-date">${fmtDate(order.estimated_completion_date)}</td><td><button class="order-link" data-details="${esc(order.id)}">${esc(order.id)}</button></td><td>${esc(order.client_name)}</td><td>${esc(order.category)}</td><td><span class="stage-pill ${stageClass(order.stage)}">${esc(order.stage)}</span></td></tr>`).join("") : '<tr><td colspan="5"><div class="empty-state">No deliveries due in the next 14 days.</div></td></tr>';
}

async function loadOrders() {
  const result = await api("/api/orders");
  allOrders = result;
  renderKpis();
  renderOrders();
  renderPastWorks();
  renderWarranty();
}

async function loadEmployees() {
  const employees = await api("/api/employees");
  const body = document.getElementById("employees-body");
  if (!body) return;
  body.innerHTML = employees.length ? employees.map((employee) => `<tr>
    <td>${esc(employee.employee_name)}</td><td>${esc(employee.username)}</td>
    <td><span class="employee-status ${employee.is_active ? "active" : "disabled"}">${employee.is_active ? "Active" : "Disabled"}</span></td>
    <td>${fmtStamp(employee.created_at)}</td>
    <td><button class="advance-btn" data-employee-toggle="${employee.id}">${employee.is_active ? "Disable" : "Reactivate"}</button></td>
  </tr>`).join("") : '<tr><td colspan="5"><div class="empty-state">No employee accounts have been created.</div></td></tr>';
}

function generateEmployeePassword() {
  const alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789!@#$%";
  const acceptedLimit = Math.floor(256 / alphabet.length) * alphabet.length;
  let password = "";
  while (password.length < 18) {
    const bytes = new Uint8Array(24);
    crypto.getRandomValues(bytes);
    for (const byte of bytes) {
      if (byte < acceptedLimit) password += alphabet[byte % alphabet.length];
      if (password.length === 18) break;
    }
  }
  document.querySelector('#employee-form [name="password"]').value = password;
  document.getElementById("employee-form-status").textContent = "Generated an 18-character temporary password.";
}

async function copyEmployeeCredentials() {
  const form = document.getElementById("employee-form");
  const values = Object.fromEntries(new FormData(form));
  if (!values.employee_name || !values.username || !values.password) {
    toast("Enter the employee name, username, and temporary password first.", "warning");
    return;
  }
  try {
    await navigator.clipboard.writeText(
      `Employee: ${values.employee_name}\nUsername: ${values.username}\nTemporary password: ${values.password}`,
    );
    document.getElementById("employee-form-status").textContent = "Credentials copied. Share them with the employee securely.";
  } catch (error) {
    toast("Clipboard access failed. Copy the credentials manually.", "error");
  }
}

async function createEmployee(event) {
  event.preventDefault();
  const form = event.currentTarget;
  const button = form.querySelector('[type="submit"]');
  const payload = Object.fromEntries(new FormData(form));
  button.disabled = true;
  button.textContent = "Creating...";
  try {
    const employee = await api("/api/employees", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    document.getElementById("employee-form-status").textContent =
      `${employee.employee_name} created. Copy and share the temporary credentials securely.`;
    await loadEmployees();
    toast(`Employee ${employee.username} created.`);
  } catch (error) {
    toast(error.message, "error");
  } finally {
    button.disabled = false;
    button.textContent = "Add Employee";
  }
}

async function toggleEmployee(employeeId) {
  try {
    const employee = await api(`/api/employees/${encodeURIComponent(employeeId)}/toggle`, { method: "PATCH" });
    await loadEmployees();
    toast(`${employee.employee_name} access ${employee.is_active ? "activated" : "disabled"}.`);
  } catch (error) {
    toast(error.message, "error");
  }
}

function bindDashboardEvents() {
  document.getElementById("new-order")?.addEventListener("click", () => openOrderForm());
  document.getElementById("order-search").addEventListener("input", renderOrders);
  document.getElementById("stage-filter").addEventListener("change", renderOrders);
  document.getElementById("past-search")?.addEventListener("input", renderPastWorks);
  document.getElementById("past-category-filter")?.addEventListener("change", renderPastWorks);
  document.getElementById("employee-form")?.addEventListener("submit", createEmployee);
  document.getElementById("generate-employee-password")?.addEventListener("click", generateEmployeePassword);
  document.getElementById("copy-employee-credentials")?.addEventListener("click", copyEmployeeCredentials);
  document.getElementById("logout").addEventListener("click", signOut);
  document.getElementById("assistant-open").addEventListener("click", () => document.getElementById("assistant-drawer").classList.add("open"));
  document.getElementById("assistant-close").addEventListener("click", closeAssistant);
  document.getElementById("assistant-form").addEventListener("submit", sendAssistant);
  document.getElementById("notification-button")?.addEventListener("click", () => toast("Email delivery status is recorded in each order's details."));
  document.querySelectorAll(".suggestion").forEach((button) => button.addEventListener("click", () => {
    document.getElementById("assistant-input").value = button.dataset.prompt;
    if (button.dataset.mode) document.getElementById("assistant-mode").value = button.dataset.mode;
    document.getElementById("assistant-input").focus();
  }));
  document.querySelectorAll(".nav-btn").forEach((button) => button.addEventListener("click", () => {
    document.querySelectorAll(".nav-btn").forEach((item) => item.classList.toggle("active", item === button));
    const view = button.dataset.view;
    const titles = {
      overview: ["Overview", "Workshop overview", "Good work starts with a clear view.", "Your orders, progress, and what needs attention today."],
      orders: ["Work orders", "All work orders", "Every job, moving forward.", "Search, update, and keep clients up to date."],
      delivery: ["Delivery schedule", "Upcoming delivery", "Plan the handover.", "Active orders expected in the next 14 days."],
      past: ["Past works", "Completed orders", "A record of finished work.", "Search completed jobs by client, order, category, or location."],
      warranty: ["Warranty", "Warranty countdown", "Stay ahead of warranty dates.", "Monitor coverage across active and completed orders."],
      employees: ["Employees", "Employee management", "Manage workshop access.", "Create employee logins and control account access."],
      queue: ["Workshop queue", "Employee workshop queue", "Move every job forward.", "Active fabrication orders and the next workshop action."],
    };
    const [crumb, eyebrow, title, subtitle] = titles[view];
    document.getElementById("breadcrumb").textContent = crumb;
    document.getElementById("page-eyebrow").textContent = eyebrow;
    document.getElementById("page-title").textContent = title;
    document.getElementById("page-subtitle").textContent = subtitle;
    document.getElementById("table-title").textContent = view === "delivery" ? "Upcoming work" : view === "orders" ? "Active work orders" : view === "queue" ? "Active fabrication queue" : "Recent active work orders";
    document.getElementById("table-sub").textContent = view === "delivery" ? "Orders with an estimated completion in the next 14 days." : "Keep every fabrication job moving forward.";
    document.getElementById("schedule-section").classList.toggle("hidden", view !== "delivery");
    document.getElementById("active-orders-section").classList.toggle("hidden", ["past", "warranty", "employees"].includes(view));
    document.getElementById("past-works-section")?.classList.toggle("hidden", view !== "past");
    document.getElementById("warranty-section")?.classList.toggle("hidden", view !== "warranty");
    document.getElementById("employee-management-section")?.classList.toggle("hidden", view !== "employees");
    document.getElementById("new-order")?.classList.toggle("hidden", view === "employees");
    renderOrders();
  }));
  document.getElementById("app").addEventListener("click", (event) => {
    const details = event.target.closest("[data-details]");
    const advance = event.target.closest("[data-advance]");
    const employeeToggle = event.target.closest("[data-employee-toggle]");
    if (details) showOrderDetails(details.dataset.details);
    if (advance) openProgressForm(advance.dataset.advance);
    if (employeeToggle) toggleEmployee(employeeToggle.dataset.employeeToggle);
  });
}

function modal(content) {
  const root = document.getElementById("modal-root");
  root.innerHTML = `<div class="overlay" data-overlay><div class="modal">${content}</div></div>`;
  root.querySelector("[data-overlay]").addEventListener("click", (event) => {
    if (event.target === event.currentTarget) root.innerHTML = "";
  });
  root.querySelector(".close-btn")?.addEventListener("click", () => { root.innerHTML = ""; });
}

function field(label, name, type, placeholder, options = {}) {
  const attrs = options.required === false ? "" : "required";
  if (type === "select") return `<label class="field-wrap ${options.span ? "span-2" : ""}"><span class="field-label">${label}</span><select class="select" name="${name}" ${attrs}>${options.options.map((item) => `<option value="${esc(item)}" ${item === options.value ? "selected" : ""}>${esc(item)}</option>`).join("")}</select></label>`;
  return `<label class="field-wrap ${options.span ? "span-2" : ""}"><span class="field-label">${label}</span><input class="field" name="${name}" type="${type}" placeholder="${placeholder || ""}" value="${esc(options.value ?? "")}" ${attrs} ${options.min ? `min="${options.min}"` : ""} ${options.step ? `step="${options.step}"` : ""}></label>`;
}

function openOrderForm(order = null) {
  const isEditing = Boolean(order);
  modal(`<div class="modal-header"><div><h2>${isEditing ? "Edit fabrication order" : "New fabrication order"}</h2><p>Capture the client brief, planned completion, and warranty details.</p></div><button class="close-btn" aria-label="Close">×</button></div>
    <form class="modal-body" id="order-form">
      <div class="form-grid">
        ${field("Client name", "client_name", "text", "e.g. Ananya Rao", { value: order?.client_name })}
        ${field("Client email", "client_email", "email", "name@example.com", { value: order?.client_email })}
        ${field("Phone number", "client_phone", "tel", "+91", { value: order?.client_phone })}
        ${field("Work category", "category", "select", "", { options: categories, value: order?.category })}
        ${field("Site address · Bengaluru", "site_address", "text", "Site address, locality, Bengaluru - PIN", { span: true, value: order?.site_address })}
        ${field("Material grade / specifications", "material_specs", "text", "e.g. SS 304, satin finish", { value: order?.material_specs })}
        ${field("Dimensions", "dimensions", "text", "e.g. 1200 mm W × 1500 mm H", { value: order?.dimensions })}
        ${field("Quoted amount · ₹", "quoted_amount", "number", "0.00", { min: "0", step: "0.01", value: order?.quoted_amount })}
        ${field("Estimated completion", "estimated_completion_date", "date", "", { value: order?.estimated_completion_date })}
        ${field("Warranty start date", "warranty_start_date", "date", "", { value: order?.warranty_start_date })}
        ${field("Warranty duration · months", "warranty_duration_months", "number", "e.g. 12", { min: "1", value: order?.warranty_duration_months ?? 12 })}
      </div>
      <div class="modal-actions"><button type="button" class="button button-quiet" data-cancel>Cancel</button><button class="button button-primary" type="submit">${isEditing ? "Save order changes" : "Create order & send confirmation"}</button></div>
    </form>`);
  document.getElementById("order-form").addEventListener("submit", (event) => saveOrder(event, order?.id));
  document.querySelector("[data-cancel]").addEventListener("click", () => { document.getElementById("modal-root").innerHTML = ""; });
}

async function saveOrder(event, orderId = null) {
  event.preventDefault();
  const form = event.currentTarget;
  const button = form.querySelector('[type="submit"]');
  button.disabled = true;
  button.textContent = orderId ? "Saving changes..." : "Creating order...";
  const payload = Object.fromEntries(new FormData(form));
  payload.quoted_amount = Number(payload.quoted_amount);
  payload.warranty_duration_months = Number(payload.warranty_duration_months);
  try {
    const result = await api(orderId ? `/api/orders/${encodeURIComponent(orderId)}` : "/api/orders", {
      method: orderId ? "PUT" : "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    document.getElementById("modal-root").innerHTML = "";
    await loadOrders();
    if (orderId) toast("Order details updated.");
    else if (result.email_status === "failed") toast(`Order saved, but confirmation email failed: ${result.email_error}`, "error");
    else if (result.email_status === "dry_run") toast("Order created. Email is in dry-run mode; add SMTP credentials to send it.", "warning");
    else toast(`Order ${result.order.id} created and confirmation emailed.`);
  } catch (error) {
    button.disabled = false;
    button.textContent = orderId ? "Save order changes" : "Create order & send confirmation";
    toast(error.message, "error");
  }
}

function openProgressForm(orderId) {
  const order = allOrders.find((item) => item.id === orderId);
  if (!order) return;
  const current = STAGES.indexOf(order.stage);
  const allowed = [order.stage, STAGES[Math.min(current + 1, STAGES.length - 1)]].filter((item, index, list) => list.indexOf(item) === index);
  modal(`<div class="modal-header"><div><h2>Log workshop progress</h2><p>${esc(order.id)} · ${esc(order.category)}</p></div><button class="close-btn" aria-label="Close">×</button></div>
    <form class="modal-body" id="progress-form">
      <p class="progress-order">Current stage: <strong>${esc(order.stage)}</strong></p>
      <div class="form-grid">
        ${field("New stage", "stage", "select", "", { options: allowed })}
        <label class="field-wrap"><span class="field-label">Progress photo · optional</span><input class="file-pick" name="photo" type="file" accept="image/png,image/jpeg,image/webp"></label>
        <label class="field-wrap span-2"><span class="field-label">Client-facing progress note</span><textarea class="textarea" name="note" maxlength="2000" placeholder="What changed? Add a clear update the client can understand."></textarea></label>
      </div>
      <p class="muted-small" style="margin:12px 0 0">A client email is sent and the update is added to the order timeline.</p>
      <div class="modal-actions"><button type="button" class="button button-quiet" data-cancel>Cancel</button><button class="button button-primary" type="submit">Save progress & notify client</button></div>
    </form>`);
  document.getElementById("progress-form").elements.stage.value = allowed[allowed.length - 1];
  document.getElementById("progress-form").addEventListener("submit", (event) => saveProgress(event, orderId));
  document.querySelector("[data-cancel]").addEventListener("click", () => { document.getElementById("modal-root").innerHTML = ""; });
}

async function saveProgress(event, orderId) {
  event.preventDefault();
  const form = event.currentTarget;
  const button = form.querySelector('[type="submit"]');
  button.disabled = true;
  button.textContent = "Saving and notifying...";
  try {
    const result = await api(`/api/orders/${encodeURIComponent(orderId)}/progress`, { method: "POST", body: new FormData(form) });
    document.getElementById("modal-root").innerHTML = "";
    await loadOrders();
    if (result.email_status === "failed") toast(`Progress saved, but client email failed: ${result.email_error}`, "error");
    else if (result.email_status === "dry_run") toast("Progress saved. Email is in dry-run mode; configure SMTP to notify the client.", "warning");
    else toast("Progress updated and client notified by email.");
  } catch (error) {
    button.disabled = false;
    button.textContent = "Save progress & notify client";
    toast(error.message, "error");
  }
}

async function showOrderDetails(orderId) {
  try {
    const order = await api(`/api/orders/${encodeURIComponent(orderId)}`);
    const isOwner = currentRole === "owner";
    const timeline = order.progress.slice().reverse().map((update) => `<div class="timeline-item"><span class="timeline-dot"></span><div><div class="timeline-stage">${esc(update.stage)}</div><div class="timeline-date">${fmtStamp(update.created_at)}</div>${update.note ? `<div class="timeline-note">${esc(update.note)}</div>` : ""}${update.photo_url ? `<img class="timeline-photo" src="${esc(update.photo_url)}" alt="Workshop progress photo">` : ""}</div></div>`).join("");
    const emails = isOwner ? order.email_notifications.map((email) => `<div class="email-row"><span>${esc(email.subject)}<div class="muted-small">${fmtStamp(email.created_at)} · ${esc(email.recipient)}</div>${email.error ? `<div class="muted-small">${esc(email.error)}</div>` : ""}</span><span class="email-status ${esc(email.status)}">${esc(email.status.replace("_", " "))}</span></div>`).join("") : "";
    modal(`<div class="modal-header"><div><h2>${esc(order.id)} · ${esc(order.category)}</h2><p>${esc(order.client_name)}${isOwner ? ` · ${esc(order.client_email)}` : ""}</p></div><button class="close-btn" aria-label="Close">×</button></div>
      <div class="modal-body">
        <div class="detail-meta"><div><span>Stage</span><strong>${esc(order.stage)}</strong></div><div><span>Est. completion</span><strong>${fmtDate(order.estimated_completion_date)}</strong></div>${isOwner ? `<div><span>Quoted amount</span><strong>${money(order.quoted_amount)}</strong></div>` : ""}<div><span>Site address</span><strong>${esc(order.site_address)}</strong></div><div><span>Material</span><strong>${esc(order.material_specs)}</strong></div><div><span>Dimensions</span><strong>${esc(order.dimensions)}</strong></div>${isOwner ? `<div><span>Warranty starts</span><strong>${fmtDate(order.warranty_start_date)}</strong></div><div><span>Warranty duration</span><strong>${order.warranty_duration_months} months</strong></div><div><span>Warranty expires</span><strong>${fmtDate(order.warranty_expiry_date)}</strong></div>` : ""}</div>
        <div style="display:flex;align-items:center;justify-content:space-between;margin-top:18px"><h3 class="section-title" style="margin:0">Progress timeline</h3><span>${isOwner ? `<button class="button button-soft button-sm" id="detail-edit">Edit order</button>` : ""}${STAGES.indexOf(order.stage) < 6 ? `<button class="button button-soft button-sm" id="detail-advance">Update progress →</button>` : ""}</span></div>
        <div class="tracking-url" style="margin-top:10px">Client tracking link · ${esc(order.tracking_url)}</div>
        <div class="timeline">${timeline}</div>
        ${isOwner ? `<div class="email-log"><h3>Email notification log</h3>${emails || '<div class="muted-small">No email notifications yet.</div>'}</div>` : ""}
      </div>`);
    document.getElementById("detail-edit")?.addEventListener("click", () => openOrderForm(order));
    document.getElementById("detail-advance")?.addEventListener("click", () => openProgressForm(orderId));
  } catch (error) { toast(error.message, "error"); }
}

function closeAssistant() {
  document.getElementById("assistant-drawer")?.classList.remove("open");
}

async function sendAssistant(event) {
  event.preventDefault();
  const input = document.getElementById("assistant-input");
  const messages = document.getElementById("assistant-messages");
  const send = document.getElementById("assistant-send");
  const message = input.value.trim();
  if (!message) return;
  const mode = document.getElementById("assistant-mode").value;
  messages.insertAdjacentHTML("beforeend", `<div class="chat-bubble user">${esc(message)}</div>`);
  input.value = "";
  send.disabled = true;
  const thinking = document.createElement("div");
  thinking.className = "chat-bubble assistant";
  thinking.textContent = "Looking through the workshop...";
  messages.appendChild(thinking);
  try {
    const result = await api("/api/assistant", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ message, mode }),
    });
    thinking.textContent = result.answer;
    thinking.title = result.provider === "mock" ? "Fallback assistant · configure AI_API_KEY for live AI" : "AI assistant";
  } catch (error) {
    thinking.textContent = error.message;
    thinking.classList.add("error");
  } finally {
    send.disabled = false;
    messages.scrollTop = messages.scrollHeight;
  }
}

async function renderTrackingPage(token) {
  const app = document.getElementById("app");
  app.innerHTML = '<div class="track-page"><div class="track-brand"><div class="brand-mark">SS</div><div><div class="brand-title">Shiva Shakthi Engineering Works</div><div class="brand-subtitle">Order progress</div></div></div><div class="skeleton"></div></div>';
  try {
    const order = await api(`/api/track/${encodeURIComponent(token)}`);
    const timeline = order.progress.slice().reverse().map((update) => `<div class="timeline-item"><span class="timeline-dot"></span><div><div class="timeline-stage">${esc(update.stage)}</div><div class="timeline-date">${fmtStamp(update.created_at)}</div>${update.note ? `<div class="timeline-note">${esc(update.note)}</div>` : ""}${update.photo_url ? `<img class="timeline-photo" src="${esc(update.photo_url)}" alt="Workshop progress photo">` : ""}</div></div>`).join("");
    app.innerHTML = `<div class="track-page">
      <div class="track-brand"><div class="brand-mark">SS</div><div><div class="brand-title">Shiva Shakthi Engineering Works</div><div class="brand-subtitle">Order progress</div></div></div>
      <div class="track-card"><div class="track-card-head"><div class="eyebrow">Client tracking portal · ${esc(order.id)}</div><h1>Your project, in progress.</h1><p>A live view of the work happening in our Bengaluru workshop.</p></div>
        <div class="track-content">
          <div class="track-status"><div><div class="track-status-label">Current stage</div><strong>${esc(order.stage)}</strong></div><div class="track-date"><div class="track-status-label">Estimated completion</div><strong>${fmtDate(order.estimated_completion_date)}</strong></div></div>
          <div class="track-facts"><div class="track-fact"><span>Work category</span><strong>${esc(order.category)}</strong></div><div class="track-fact"><span>Material</span><strong>${esc(order.material_specs)}</strong></div><div class="track-fact"><span>Dimensions</span><strong>${esc(order.dimensions)}</strong></div></div>
          <h2>Work progress</h2><div class="timeline track-timeline">${timeline}</div>
        </div></div>
      <p class="track-footer">Questions about your order? Contact D. Lakshmanan at +91 99009 97849<br>Shiva Shakthi Engineering Works · Kaggadasapura, C. V. Raman Nagar, Bengaluru - 560093</p>
    </div>`;
  } catch (error) {
    app.innerHTML = `<div class="track-page"><div class="track-brand"><div class="brand-mark">SS</div><div class="brand-title">Shiva Shakthi Engineering Works</div></div><div class="track-card"><div class="track-error"><h1>We couldn't find this order.</h1><p>This tracking link may be incorrect or expired.<br>Please contact D. Lakshmanan at +91 99009 97849 for help.</p></div></div></div>`;
  }
}

async function signOut() {
  try {
    await api("/api/auth/logout", { method: "POST" });
    allOrders = [];
    currentRole = "";
    currentUsername = "";
    renderLogin();
  } catch (error) {
    toast(`Could not sign out: ${error.message}`, "error");
  }
}

async function start() {
  if (window.location.pathname.startsWith("/track/")) {
    await renderTrackingPage(window.location.pathname.split("/")[2] || "");
    return;
  }
  try {
    const user = await api("/api/auth/me");
    await openWorkspace(user);
  } catch (error) {
    renderLogin(error.status === 401 ? "" : error.message);
  }
}

start();

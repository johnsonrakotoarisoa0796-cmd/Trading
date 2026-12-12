const API_BASE = (import.meta.env.VITE_API_BASE_URL || "").replace(/\/$/, "");
const $ = (id) => document.getElementById(id);
let token = sessionStorage.getItem("trading_ai_token") || "";

async function api(path, options = {}) {
  const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
  if (token) headers.Authorization = "Bearer " + token;
  const response = await fetch(API_BASE + path, { ...options, headers });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.detail || ("HTTP " + response.status));
  return data;
}

function showDashboard() {
  $("login-panel").hidden = Boolean(token);
  $("dashboard").hidden = !token;
}

function renderHeartbeats(items) {
  $("heartbeat").textContent = items.length
    ? JSON.stringify(items, null, 2)
    : "Aucun heartbeat reçu.";
}

function renderSignals(items) {
  const body = $("signals");
  body.replaceChildren();
  if (!items.length) {
    const row = document.createElement("tr");
    const cell = document.createElement("td");
    cell.colSpan = 5;
    cell.textContent = "Aucun signal reçu.";
    row.append(cell);
    body.append(row);
    return;
  }
  for (const item of items) {
    const row = document.createElement("tr");
    const values = [
      new Date(item.created_at).toLocaleString(),
      item.symbol,
      item.decision,
      Number(item.score).toFixed(3),
      (Number(item.confidence) * 100).toFixed(1) + "%"
    ];
    for (const value of values) {
      const cell = document.createElement("td");
      cell.textContent = String(value);
      row.append(cell);
    }
    body.append(row);
  }
}

$("login-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  $("login-error").textContent = "";
  try {
    const result = await api("/v1/auth/login", {
      method: "POST",
      body: JSON.stringify({ password: $("password").value })
    });
    token = result.access_token;
    sessionStorage.setItem("trading_ai_token", token);
    $("password").value = "";
    showDashboard();
    await refresh();
  } catch (error) {
    $("login-error").textContent = error.message;
  }
});

async function refresh() {
  $("api-state").textContent = "Chargement…";
  try {
    const [status, signals] = await Promise.all([
      api("/v1/dashboard/status"),
      api("/v1/dashboard/signals")
    ]);
    $("api-state").textContent = "API connectée";
    $("mode").textContent = status.mode;
    $("execution").textContent = status.execution_enabled ? "Activée" : "Désactivée";
    $("symbols").textContent = status.allowed_symbols.join(", ");
    renderHeartbeats(status.heartbeats);
    renderSignals(signals.items);
  } catch (error) {
    $("api-state").textContent = error.message;
    if (error.message === "dashboard_login_required") logout();
  }
}

function logout() {
  token = "";
  sessionStorage.removeItem("trading_ai_token");
  showDashboard();
}

$("refresh").addEventListener("click", refresh);
$("logout").addEventListener("click", logout);
showDashboard();
if (token) refresh();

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

function showSetup() {
  $("auth-panel").hidden = false;
  $("setup-view").hidden = false;
  $("login-view").hidden = true;
  $("dashboard").hidden = true;
}

function showLogin() {
  $("auth-panel").hidden = false;
  $("setup-view").hidden = true;
  $("login-view").hidden = false;
  $("dashboard").hidden = true;
}

function showDashboard() {
  $("auth-panel").hidden = true;
  $("dashboard").hidden = false;
}

async function loadAuthView() {
  $("auth-error").textContent = "";
  try {
    const state = await api("/v1/auth/setup-status");
    if (state.setup_required) showSetup();
    else showLogin();
  } catch (error) {
    showLogin();
    $("auth-error").textContent = "Impossible de vérifier la configuration du compte : " + error.message;
  }
}

function acceptSession(result) {
  token = result.access_token;
  sessionStorage.setItem("trading_ai_token", token);
  showDashboard();
  refresh();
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

$("setup-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  $("auth-error").textContent = "";
  const password = $("setup-password").value;
  const confirmation = $("setup-password-confirm").value;
  if (password !== confirmation) {
    $("auth-error").textContent = "Les deux mots de passe ne correspondent pas.";
    return;
  }
  try {
    const result = await api("/v1/auth/register", {
      method: "POST",
      body: JSON.stringify({
        display_name: $("setup-name").value.trim(),
        email: $("setup-email").value.trim(),
        password,
        setup_token: $("setup-token").value.trim()
      })
    });
    $("setup-form").reset();
    acceptSession(result);
  } catch (error) {
    $("auth-error").textContent = error.message === "account_already_initialized"
      ? "Le compte initial existe déjà. Connectez-vous."
      : error.message === "invalid_setup_token"
        ? "Le code d'activation est incorrect."
        : error.message === "account_setup_not_configured"
          ? "La configuration de première inscription n'est pas terminée. Contactez l'administrateur."
          : error.message;
    if (error.message === "account_already_initialized") showLogin();
  }
});

$("login-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  $("auth-error").textContent = "";
  try {
    const result = await api("/v1/auth/login", {
      method: "POST",
      body: JSON.stringify({
        email: $("login-email").value.trim(),
        password: $("login-password").value
      })
    });
    $("login-form").reset();
    acceptSession(result);
  } catch (error) {
    $("auth-error").textContent = error.message === "invalid_credentials"
      ? "Adresse e-mail ou mot de passe incorrect."
      : error.message === "too_many_login_attempts"
        ? "Trop de tentatives. Réessayez dans 15 minutes."
        : error.message;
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
  loadAuthView();
}

$("refresh").addEventListener("click", refresh);
$("logout").addEventListener("click", logout);

if (token) {
  showDashboard();
  refresh();
} else {
  loadAuthView();
}

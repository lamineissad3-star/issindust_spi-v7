/* ISSINDUST-SPI v9 TAKT — frontend SPA zéro-dépendance (hors-ligne) */
"use strict";

const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const fmtDA = (v) => new Intl.NumberFormat("fr-DZ", { maximumFractionDigits: 0 }).format(v || 0) + " DA";
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

const state = { me: null, models: null, theme: localStorage.getItem("theme") || "dark", listState: {} };
document.body.dataset.theme = state.theme;

function setSidebarOpen(open) {
  document.body.classList.toggle("sidebar-open", Boolean(open));
  const button = $("#btn-menu");
  if (button) button.setAttribute("aria-expanded", String(Boolean(open)));
}
$("#btn-menu").addEventListener("click", () => setSidebarOpen(!document.body.classList.contains("sidebar-open")));
$("#sidebar-backdrop").addEventListener("click", () => setSidebarOpen(false));
window.addEventListener("resize", () => { if (window.innerWidth > 760) setSidebarOpen(false); });

async function api(path, opts = {}) {
  const res = await fetch("/api" + path, {
    headers: { "Content-Type": "application/json" },
    ...opts,
    body: opts.body ? JSON.stringify(opts.body) : undefined,
  });
  if (res.status === 401) { showLogin(); throw new Error("Session expirée"); }
  if (!res.ok) {
    let msg = res.statusText;
    try { msg = (await res.json()).detail || msg; } catch {}
    if (res.status === 403 && msg.includes("Changement de mot de passe requis")) {
      $("#btn-pwd").click();  // v8 : le logiciel force le changement du mot de passe initial
    }
    throw new Error(msg);
  }
  const ct = res.headers.get("content-type") || "";
  return ct.includes("json") ? res.json() : res.text();
}

function toast(msg, kind = "") {
  const t = $("#toast");
  t.textContent = msg;
  t.className = kind;
  clearTimeout(t._tm);
  t._tm = setTimeout(() => t.classList.add("hidden"), 3200);
}

async function downloadCsv(model) {
  try {
    const res = await fetch(`/api/exports/${model}.csv`);
    if (!res.ok) throw new Error("Export impossible");
    const blob = await res.blob();
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `${model}.csv`;
    a.click();
    toast("Export CSV généré", "ok");
  } catch (e) { toast(e.message, "err"); }
}

/* ================= AUTH ================= */
function showLogin() { $("#login-view").classList.remove("hidden"); $("#main-view").classList.add("hidden"); }
function showMain() { $("#login-view").classList.add("hidden"); $("#main-view").classList.remove("hidden"); }

$("#login-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    state.me = await api("/auth/login", { method: "POST", body: { username: $("#login-user").value, password: $("#login-pass").value } });
    await boot();
  } catch (err) {
    const el = $("#login-error");
    el.textContent = err.message;
    el.classList.remove("hidden");
  }
});

$("#btn-logout").addEventListener("click", async () => { await api("/auth/logout", { method: "POST" }); state.me = null; showLogin(); });

$("#btn-theme").addEventListener("click", () => {
  state.theme = state.theme === "dark" ? "light" : "dark";
  document.body.dataset.theme = state.theme;
  localStorage.setItem("theme", state.theme);
  route();
});

$("#btn-pwd").addEventListener("click", () => {
  openModal("Changer mon mot de passe", `
    <label>Ancien mot de passe</label><input type="password" id="pwd-old">
    <label>Nouveau mot de passe (8 caractères min.)</label><input type="password" id="pwd-new">
    <div class="form-actions"><button class="btn btn-primary" id="pwd-save">Enregistrer</button></div>`);
  $("#pwd-save").onclick = async () => {
    try {
      await api("/auth/change-password", { method: "POST", body: { old_password: $("#pwd-old").value, new_password: $("#pwd-new").value } });
      closeModal(); toast("Mot de passe modifié", "ok");
    } catch (e) { toast(e.message, "err"); }
  };
});

/* ================= NAVIGATION ================= */
const MODULE_LABELS = {
  dashboard: "Command Center", ventes: "Ventes", achats: "Achats", stocks: "Stocks",
  production: "Production verre", equipements: "Équipements", finance: "Finance",
  gouvernance: "Gouvernance", qms: "Qualité & HSE", i5: "Industrie 5.0", admin: "Administration",
};
const MODULE_ICONS = { dashboard: "⚡", ventes: "🧾", achats: "🤝", stocks: "📦", production: "🏭", equipements: "⚙️", finance: "📈", gouvernance: "🧭", qms: "🏅", i5: "🌱", admin: "🔐" };

function buildNav() {
  const groups = {};
  for (const [name, spec] of Object.entries(state.models)) {
    (groups[spec.module] = groups[spec.module] || []).push([name, spec]);
  }
  const order = ["dashboard", ...Object.keys(MODULE_LABELS).filter((m) => m !== "dashboard")];
  const nav = $("#side-nav");
  nav.innerHTML = "";
  for (const mod of order) {
    const items = mod === "dashboard" ? [] : groups[mod] || [];
    if (mod !== "dashboard" && !items.length) continue;
    const g = document.createElement("div");
    g.className = "nav-group";
    g.innerHTML = `<div class="nav-group-title">${MODULE_ICONS[mod]} ${MODULE_LABELS[mod]}</div>`;
    if (mod === "dashboard") {
      g.innerHTML += `<button class="nav-item" data-route="dashboard"><span class="nav-ico">⚡</span>Command Center</button>`;
      g.innerHTML += `<button class="nav-item" data-route="m/daily_management_view"><span class="nav-ico">🧭</span>Revue quotidienne SQCDP</button>`;
      g.innerHTML += `<button class="nav-item" data-route="m/management_scorecard_view"><span class="nav-ico">🎯</span>Scorecard stratégique</button>`;
    }
    for (const [name, spec] of items) {
      g.innerHTML += `<button class="nav-item" data-route="m/${name}"><span class="nav-ico">${spec.icon || "•"}</span>${esc(spec.label)}</button>`;
    }
    if (mod === "finance") {
      g.innerHTML += `<button class="nav-item" data-route="m/finance_view"><span class="nav-ico">📊</span>Plan & simulations</button>`;
    }
    if (mod === "equipements") {
      g.innerHTML += `<button class="nav-item" data-route="m/asset_operations_view"><span class="nav-ico">🛠️</span>Fiabilité & ordres maintenance</button>`;
    }
    if (mod === "production") {
      g.innerHTML += `<button class="nav-item" data-route="m/mes_andon_view"><span class="nav-ico">🚨</span>Board Andon</button>`;
      g.innerHTML += `<button class="nav-item" data-route="m/mes_oee_view"><span class="nav-ico">📈</span>OEE / TRS</button>`;
    }
    if (mod === "i5") {
      g.innerHTML += `<button class="nav-item" data-route="m/i5_carbon_view"><span class="nav-ico">🌱</span>Carbone & énergie</button>`;
      g.innerHTML += `<button class="nav-item" data-route="m/i5_skills_view"><span class="nav-ico">🧑‍🏭</span>Compétences (I5.0)</button>`;
      g.innerHTML += `<button class="nav-item" data-route="m/i5_development_view"><span class="nav-ico">🎓</span>Parcours de formation</button>`;
    }
    nav.appendChild(g);
  }
  $$(".nav-item", nav).forEach((b) => (b.onclick = () => { setSidebarOpen(false); location.hash = "#/" + b.dataset.route; }));
}

async function boot() {
  state.me = await api("/me").then((r) => { state.me = { ...state.me, ...r.user, permissions: r.permissions, settings: r.settings }; return state.me; });
  state.models = await api("/models");
  $("#side-version").textContent = `v${(await api("/health").catch(() => ({ version: "9.0" }))).version || ""}`;
  $("#topbar-user").textContent = `${state.me.nom || state.me.username} · ${state.me.role}`;
  buildNav();
  showMain();
  route();
}

window.addEventListener("hashchange", route);

async function route() {
  if (!state.me) return;
  setSidebarOpen(false);
  $$(".nav-item").forEach((b) => b.classList.toggle("active", b.dataset.route === location.hash.replace(/^#\//, "")));
  const h = location.hash.replace(/^#\//, "");
  const c = $("#content");
  c.setAttribute("aria-busy", "true");
  c.innerHTML = `<div class="card">Chargement…</div>`;
  try {
    if (!h || h === "dashboard") await renderDashboard(c);
    else if (h === "m/daily_management_view") await renderDailyManagement(c);
    else if (h === "m/management_scorecard_view") await renderScorecard(c);
    else if (h === "m/asset_operations_view") await renderAssetOperations(c);
    else if (h === "m/finance_view") await renderFinance(c);
    else if (h === "m/mes_andon_view") await renderAndon(c);
    else if (h === "m/mes_oee_view") await renderOEE(c);
    else if (h === "m/i5_carbon_view") await renderCarbon(c);
    else if (h === "m/i5_skills_view") await renderSkills(c);
    else if (h === "m/i5_development_view") await renderDevelopment(c);
    else if (h.startsWith("m/")) await renderModel(c, h.slice(2));
    else c.innerHTML = `<div class="card">Vue inconnue</div>`;
  } catch (e) { c.innerHTML = `<div class="card"><p class="error">${esc(e.message)}</p></div>`; }
  finally { c.setAttribute("aria-busy", "false"); }
}

/* ================= DASHBOARD ================= */
async function renderDashboard(c) {
  const d = await api("/dashboard/summary");
  const kpi = (label, value, hint, cls = "") => `<div class="kpi ${cls}"><div class="kpi-label">${label}</div><div class="kpi-value">${value}</div><div class="kpi-hint">${hint || ""}</div></div>`;
  const jalonRow = (j) => {
    const start = new Date(j.date_debut || "2026-01-01"), end = new Date(j.date_fin || "2026-12-31");
    const now = Date.now();
    const total = end - start || 1;
    const done = Math.min(1, Math.max(0, (now - start) / total));
    const left = done * 100 * (1 - (j.progress_pct || 0) / 100);
    return `<div class="gantt-row"><span class="gantt-label" title="${esc(j.titre)}">${esc(j.titre)}</span>
      <div class="gantt-track"><div class="gantt-bar" style="left:${(j.progress_pct || 0) / 2}%;width:${Math.max(3, (j.progress_pct || 0) / 2)}%;"></div>
      <div class="gantt-bar" style="left:${(j.progress_pct || 0) / 2 + left / 2}%;width:${Math.max(0, left / 2)}%;background:var(--i-border);"></div></div>
      <span class="gantt-pct">${j.progress_pct || 0}%</span></div>`;
  };
  c.innerHTML = `
    <div class="page-head"><h2>⚡ Command Center</h2><span class="spacer"></span>
      <button class="btn btn-sm" id="dash-backup">💾 Sauvegarde DB</button>
      <button class="btn btn-sm" id="dash-audit">🛡 Intégrité audit</button>
      <button class="btn btn-sm" id="dash-bi-export">⬇ CSV BI agrégé · 90 j</button>
      <button class="btn btn-sm" id="dash-refresh">↻ Actualiser</button></div>
    <div class="kpi-grid">
      ${kpi("CA facturé", fmtDA(d.ca_facture), "hors brouillons/annulés")}
      ${kpi("Encaissé", fmtDA(d.encaisse), "paiements clients reçus", "ok")}
      ${kpi("Créances", fmtDA(d.creances), `${d.factures_impayees} facture(s) impayée(s)`, d.creances > 0 ? "warn" : "ok")}
      ${kpi("Dettes fournisseurs", fmtDA(d.dettes_fournisseurs), "soldes restants", d.dettes_fournisseurs > d.encaisse ? "bad" : "")}
      ${kpi("Stocks critiques", d.stocks_critiques, "articles ≤ stock min", d.stocks_critiques ? "warn" : "ok")}
      ${kpi("Risques critiques", d.risques_critiques, "score P×I ≥ 15", d.risques_critiques ? "bad" : "ok")}
      ${kpi("OF en cours", d.of_ouverts, "ordres de fabrication ouverts")}
      ${kpi("Non-conformités", d.non_conformites, "CQ enregistrés NC", d.non_conformites ? "warn" : "ok")}
      ${kpi("OEE moyen 30 j", d.oee_moyen_30j === null ? "n/d" : d.oee_moyen_30j + " %", "Dispo × Perf × Qual", d.oee_moyen_30j !== null && d.oee_moyen_30j < 65 ? "bad" : "ok")}
      ${kpi("Andon rouge", d.andon_rouges, "signaux actifs", d.andon_rouges ? "bad" : "ok")}
    </div>
    <div class="dash-grid">
      <div class="card full"><h3>🚩 Jalons projet (avancement réel vs plan)</h3>
        ${d.jalons.map(jalonRow).join("") || "Aucun jalon"}</div>
      <div class="card"><h3>📊 Charge ateliers — capacité vs HARA HACHI BU (80 %)</h3>
        ${svgBars(d.capacites.map((x) => ({ label: x.atelier, a: x.cap_nominale, b: x.hara_hachi_bu, unit: x.unite })))}</div>
      <div class="card"><h3>🧭 Activité 7 jours (audit trail)</h3>
        ${d.activite_7j.map((x) => `<div class="gantt-row"><span class="gantt-label">${esc(x.action)}</span><div class="gantt-track"><div class="gantt-bar" style="width:${Math.min(100, x.n * 12)}%"></div></div><span class="gantt-pct">${x.n}</span></div>`).join("") || "Aucune activité"}</div>
      <div class="card full"><h3>🕘 Traçabilité récente</h3><div class="table-wrap"><table>
        <thead><tr><th>Horodatage</th><th>Utilisateur</th><th>Action</th><th>Entité</th><th>ID</th></tr></thead>
        <tbody>${d.activite_recente.map((r) => `<tr><td>${esc(r.ts)}</td><td>${esc(r.user)}</td><td><span class="badge info">${esc(r.action)}</span></td><td>${esc(r.entity)}</td><td>${esc(r.entity_id)}</td></tr>`).join("")}</tbody>
      </table></div></div>
    </div>`;
  $("#dash-audit").onclick = async () => {
    try { const r = await api("/admin/audit-verify"); toast(r.message, r.integre ? "ok" : "err"); }
    catch (e) { toast(e.message, "err"); }
  };
  $("#dash-refresh").onclick = route;
  $("#dash-bi-export").onclick = () => { window.location.href = "/api/analytics/operations.csv?jours=90"; };
  $("#dash-backup").onclick = async () => {
    try { const r = await api("/admin/backup", { method: "POST" }); toast("Sauvegarde : " + r.path, "ok"); }
    catch (e) { toast(e.message, "err"); }
  };
}

async function renderAssetOperations(c) {
  const d = await api("/mes/asset-operations");
  const pClass = (p) => p === "P1" ? "bad" : p === "P2" ? "warn" : "info";
  const down = d.equipements.filter((e) => e.etat === "EN_PANNE").length;
  const noHistory = d.equipements.filter((e) => !e.nb_correctives).length;
  c.innerHTML = `
    <div class="page-head"><h2>🛠️ Fiabilité des actifs & ordres de maintenance</h2><span class="spacer"></span>
      <button class="btn btn-primary btn-sm" id="asset-order-new">＋ Nouvel ordre de travail</button>
      <button class="btn btn-sm" id="asset-refresh">↻ Actualiser</button></div>
    <p class="management-note">Vue inspirée des workflows maintenance et de l'évaluation par preuves : événement observé → priorité → ordre de travail → critère de remise en service → preuve. Les alertes utilisent les fiches saisies; elles ne prédisent pas les pannes et ne remplacent ni diagnostic technique ni procédure HSE.</p>
    <div class="kpi-grid">
      <div class="kpi"><div class="kpi-label">Équipements recensés</div><div class="kpi-value">${d.equipements.length}</div><div class="kpi-hint">registre des actifs</div></div>
      <div class="kpi ${down ? "bad" : ""}"><div class="kpi-label">Déclarés en panne</div><div class="kpi-value">${down}</div><div class="kpi-hint">état saisi dans la fiche équipement</div></div>
      <div class="kpi ${d.ordres_ouverts.some((o) => o.priorite === "P1") ? "warn" : ""}"><div class="kpi-label">Ordres ouverts</div><div class="kpi-value">${d.ordres_ouverts.length}</div><div class="kpi-hint">dont P1 : ${d.ordres_ouverts.filter((o) => o.priorite === "P1").length}</div></div>
      <div class="kpi"><div class="kpi-label">Historique correctif absent</div><div class="kpi-value">${noHistory}</div><div class="kpi-hint">n/d ≠ aucun risque</div></div>
    </div>
    <div class="card"><div class="management-section-head"><h3>Signaux à examiner — règles explicites, non prédictives</h3><span class="badge">${d.alertes.length} signal(aux)</span></div>
      ${d.alertes.length ? `<div class="action-list">${d.alertes.map((a, i) => `<article class="action-row ${pClass(a.priorite)}">
        <div class="action-priority"><span class="badge ${pClass(a.priorite)}">${esc(a.priorite)}</span><small>${esc(a.equipement)} · ${esc(a.atelier || "atelier n/d")}</small></div>
        <div class="action-copy"><b>${esc(a.motif)}</b><p>${esc(a.preuve)}</p><small>À vérifier : ${esc(a.action)}</small></div>
        <button class="btn btn-sm asset-create-order" data-index="${i}">Créer OT →</button></article>`).join("")}</div>`
        : `<p class="empty-state">Aucun signal de maintenance calculé à partir des données présentes. Cela ne remplace pas l'inspection planifiée de l'atelier.</p>`}</div>
    <div class="card"><div class="management-section-head"><h3>Parc équipement</h3><span class="management-footnote">Score heuristique transparent, non calibré et non prédictif.</span></div>
      ${d.equipements.length ? `<div class="table-wrap"><table><thead><tr><th>Actif / atelier</th><th>État saisi</th><th>Criticité déclarée</th><th>OT ouverts</th><th>Pannes correctives enregistrées</th><th>Dernier correctif</th><th>Score indicatif</th><th>Fiabilité</th></tr></thead><tbody>
      ${d.equipements.map((a) => `<tr class="asset-edit-row" data-id="${esc(a.id)}"><td><b>${esc(a.designation)}</b><small>${esc(a.atelier || "Atelier non renseigné")}</small></td><td>${esc(a.etat || "n/d")}</td><td>${esc(a.criticite ?? "n/d")}/5</td><td>${a.ordres_ouverts.length}</td><td>${a.nb_correctives}</td><td>${esc(a.dernier_correctif || "n/d")}</td><td>${a.score_sante_heuristique}/100</td><td><span class="badge ${a.etat_fiabilite === "URGENT" ? "bad" : a.etat_fiabilite === "SURVEILLER" ? "warn" : "info"}">${esc(a.etat_fiabilite)}</span></td></tr>`).join("")}</tbody></table></div>`
      : `<p class="empty-state">Aucun équipement enregistré.</p>`}</div>
    <div class="card"><div class="management-section-head"><h3>Backlog des ordres de travail</h3><button class="btn btn-sm" id="asset-order-list">Ouvrir le registre →</button></div>
      ${d.ordres_ouverts.length ? `<div class="table-wrap"><table><thead><tr><th>OT</th><th>Actif</th><th>Type</th><th>Priorité</th><th>Échéance</th><th>État</th><th>Motif</th></tr></thead><tbody>
      ${d.ordres_ouverts.map((o) => `<tr class="work-order-row" data-id="${esc(o.id)}"><td><b>${esc(o.id)}</b></td><td>${esc(d.equipements.find((a) => a.id === o.equipement_id)?.designation || o.equipement_id)}</td><td>${esc(o.type_ordre)}</td><td><span class="badge ${pClass(o.priorite)}">${esc(o.priorite)}</span></td><td>${esc(o.date_prevue || "Non planifiée")}</td><td>${esc(o.statut)}</td><td>${esc(o.symptome)}</td></tr>`).join("")}</tbody></table></div>`
      : `<p class="empty-state">Aucun ordre ouvert enregistré.</p>`}</div>
    <p class="management-footnote">${esc(d.methodologie)}</p>`;
  $("#asset-order-new").onclick = () => formModal("maintenance_work_orders", null, { date_ouverture: d.date, type_ordre: "PREVENTIF", priorite: "P2", statut: "PLANIFIE" });
  $("#asset-refresh").onclick = route;
  $("#asset-order-list").onclick = () => { location.hash = "#/m/maintenance_work_orders"; };
  $$(".asset-create-order", c).forEach((button) => button.addEventListener("click", (event) => {
    event.stopPropagation();
    const alert = d.alertes[Number(button.dataset.index)];
    formModal("maintenance_work_orders", null, { equipement_id: alert.equipement_id, date_ouverture: d.date,
      type_ordre: "CORRECTIF", priorite: alert.priorite, statut: "PLANIFIE", symptome: `${alert.motif} — ${alert.preuve}` });
  }));
  $$(".asset-edit-row", c).forEach((row) => row.addEventListener("click", () => formModal("equipements", row.dataset.id)));
  $$(".work-order-row", c).forEach((row) => row.addEventListener("click", () => formModal("maintenance_work_orders", row.dataset.id)));
}

async function renderDailyManagement(c) {
  const d = await api("/management/daily");
  const kpi = (label, value, hint, cls = "") => `<div class="kpi ${cls}"><div class="kpi-label">${esc(label)}</div><div class="kpi-value">${esc(value)}</div><div class="kpi-hint">${esc(hint || "")}</div></div>`;
  const priorityClass = (p) => p === "P1" ? "bad" : p === "P2" ? "warn" : "info";
  c.innerHTML = `
    <div class="page-head"><h2>🧭 Revue quotidienne — SQCDP</h2><span class="spacer"></span>
      <span class="badge info">${esc(d.cadence)} · ${esc(d.date)}</span><button class="btn btn-sm" id="daily-refresh">↻ Actualiser</button></div>
    <p class="management-note">Rituel de pilotage basé sur les faits enregistrés : Sécurité, Qualité, Coût, Délai, Personnes. Chaque alerte doit être confirmée sur le terrain et affectée à un responsable.</p>
    <div class="kpi-grid">
      ${kpi("Andon actifs", d.summary.andon_actifs, "signal atelier", d.summary.andon_actifs ? "bad" : "ok")}
      ${kpi("NC ouvertes", d.summary.nc_ouvertes, "NON_CONFORME non clôturées", d.summary.nc_ouvertes ? "warn" : "ok")}
      ${kpi("Événements HSE ouverts", d.summary.evenements_hse_ouverts, "événements à suivre", d.summary.evenements_hse_ouverts ? "bad" : "ok")}
      ${kpi("OF en retard", d.summary.of_en_retard, "échéance passée", d.summary.of_en_retard ? "bad" : "ok")}
      ${kpi("OT maintenance P1 / en retard", d.summary.ordres_maintenance_a_traiter, "prioritaire ou échéance dépassée", d.summary.ordres_maintenance_a_traiter ? "warn" : "ok")}
      ${kpi("Formations à replanifier", d.summary.formations_en_retard, "action échue, revue avec la personne", d.summary.formations_en_retard ? "warn" : "ok")}
      ${kpi("Stocks sous seuil", d.summary.stocks_sous_seuil, "mini de réapprovisionnement", d.summary.stocks_sous_seuil ? "warn" : "ok")}
      ${kpi("OEE / TRS 30 j", d.summary.oee_30j_pct === null ? "n/d" : `${d.summary.oee_30j_pct} %`, "pondéré par les relevés disponibles")}
      ${kpi("Créances ouvertes", fmtDA(d.summary.creances_dzd), "factures émises non soldées")}
    </div>
    <div class="card"><div class="management-section-head"><h3>File d'actions priorisées</h3><span class="badge">${d.actions.length} action(s)</span></div>
      ${d.actions.length ? `<div class="action-list">${d.actions.map((a) => `<article class="action-row ${priorityClass(a.priorite)}">
        <div class="action-priority"><span class="badge ${priorityClass(a.priorite)}">${esc(a.priorite)}</span><small>${esc(a.categorie)}</small></div>
        <div class="action-copy"><b>${esc(a.titre)}</b><p>${esc(a.detail)}</p><small>Prochaine étape : ${esc(a.prochaine_action)}</small></div>
        <button class="btn btn-sm action-open" data-route="${esc(a.route)}">Ouvrir →</button></article>`).join("")}</div>`
        : `<p class="empty-state">Aucune alerte métier détectée dans les données saisies. Cela ne remplace pas la tournée terrain.</p>`}</div>
    ${d.lacunes_de_donnees.length ? `<div class="card"><h3>Couverture des données à renforcer</h3><p class="management-note">Une absence de relevé signifie « inconnu », pas « conforme ».</p>
      <div class="data-gap-list">${d.lacunes_de_donnees.map((g) => `<button class="data-gap" data-route="${esc(g.route)}"><b>${esc(g.domaine)}</b><span>${esc(g.message)}</span><i>Compléter →</i></button>`).join("")}</div></div>` : ""}
    <p class="management-footnote">${esc(d.note)}</p>`;
  $("#daily-refresh").onclick = route;
  $$("[data-route]", c).forEach((button) => button.addEventListener("click", () => { location.hash = `#/${button.dataset.route}`; }));
}

async function renderScorecard(c) {
  const d = await api("/management/scorecard?jours=30");
  const formatMetric = (m) => {
    if (m.valeur === null || m.valeur === undefined) return "n/d";
    if (m.unite === "DZD") return fmtDA(m.valeur);
    return `${new Intl.NumberFormat("fr-DZ", { maximumFractionDigits: 2 }).format(m.valeur)} ${m.unite}`;
  };
  const axisClass = (axis) => ({ FINANCE: "score-finance", "FLUX INDUSTRIEL": "score-flow", QUALITÉ: "score-quality", HUMAIN: "score-people", DURABILITÉ: "score-green" }[axis] || "");
  c.innerHTML = `
    <div class="page-head"><h2>🎯 Scorecard stratégique — modèle équilibré</h2><span class="spacer"></span>
      <button class="btn btn-primary btn-sm" id="objective-new">＋ Nouvel objectif</button><button class="btn btn-sm" id="scorecard-refresh">↻ Actualiser</button></div>
    <p class="management-note">Lecture direction : performance financière et valeur créée, fluidité industrielle, qualité, développement des personnes et impact environnemental. Les données manquantes restent explicitement « n/d ».</p>
    <div class="scorecard-grid">${d.metrics.map((m) => `<article class="scorecard-card ${axisClass(m.axe)}">
      <div class="scorecard-axis">${esc(m.axe)}</div><h3>${esc(m.indicateur)}</h3><div class="scorecard-value">${esc(formatMetric(m))}</div>
      <div class="scorecard-meta">${m.cible === null ? "Cible à définir par la direction" : `Référence indicative : ${m.cible} ${esc(m.unite)}`}</div>
      <p>${esc(m.formule)}</p><small>Source : ${esc(m.source)} · ${esc(m.etat)}</small></article>`).join("")}</div>
    <div class="card"><div class="management-section-head"><h3>Objectifs stratégiques actifs — Hoshin / OKR</h3>
      <span class="badge ${d.objectifs_en_retard ? "warn" : "info"}">${d.objectifs_actifs.length} actifs · ${d.objectifs_en_retard} en retard</span></div>
      ${d.objectifs_actifs.length ? `<div class="table-wrap"><table><thead><tr><th>Axe</th><th>Objectif</th><th>Indicateur</th><th>Départ</th><th>Cible</th><th>Actuel</th><th>Progression</th><th>Échéance</th><th>Responsable</th><th>État</th></tr></thead><tbody>
      ${d.objectifs_actifs.map((o) => `<tr data-id="${esc(o.id)}" class="objective-row"><td>${esc(o.axe)}</td><td><b>${esc(o.objectif)}</b></td><td>${esc(o.indicateur || "")}</td>
        <td>${o.valeur_initiale ?? "n/d"} ${esc(o.unite || "")}</td><td>${o.valeur_cible ?? "n/d"} ${esc(o.unite || "")}</td><td>${o.valeur_actuelle ?? "n/d"} ${esc(o.unite || "")}</td>
        <td>${o.progression_pct === null ? "n/d" : `${o.progression_pct} %`}</td><td>${esc(o.date_echeance || "—")}</td><td>${esc(o.responsable || "À affecter")}</td><td><span class="badge ${o.statut === "À_RISQUE" ? "warn" : "info"}">${esc(o.statut || "À_DÉMARRER")}</span></td></tr>`).join("")}</tbody></table></div>`
        : `<p class="empty-state">Aucun objectif actif. Créez des objectifs mesurables, avec propriétaire, échéance, source de preuve et cadence de revue.</p>`}</div>
    <div class="card scorecard-principles"><h3>Règles de gouvernance des indicateurs</h3><ul>${d.principes.map((p) => `<li>${esc(p)}</li>`).join("")}</ul></div>`;
  $("#objective-new").onclick = () => formModal("strategic_objectives", null);
  $("#scorecard-refresh").onclick = route;
  $$(".objective-row", c).forEach((row) => row.addEventListener("click", () => formModal("strategic_objectives", row.dataset.id)));
}

/* ---------- mini-charts SVG zéro-dépendance ---------- */
function svgBars(data) {
  if (!data.length) return "Aucune donnée";
  const max = Math.max(...data.map((d) => Math.max(d.a || 0, d.b || 0))) || 1;
  const rows = data.map((d) => {
    const w1 = ((d.a || 0) / max) * 70, w2 = ((d.b || 0) / max) * 70;
    return `<div class="gantt-row"><span class="gantt-label">${esc(d.label)} <span style="color:var(--i-muted)">${esc(d.unit || "")}</span></span>
      <div class="gantt-track" style="height:16px"><div class="gantt-bar" style="width:${w1}%;background:var(--i-accent)"></div>
      <div class="gantt-bar" style="width:${w2}%;background:var(--i-warn);top:6px;height:4px"></div></div>
      <span class="gantt-pct">${d.a || 0}</span></div>`;
  });
  return rows.join("") + `<div class="chart-legend"><span><span class="dot" style="background:var(--i-accent)"></span>Capacité nominale</span><span><span class="dot" style="background:var(--i-warn)"></span>Charge optimale 80 % (HARA HACHI BU)</span></div>`;
}

/* ================= MODÈLES GÉNÉRIQUES ================= */
async function renderModel(c, model) {
  const spec = state.models[model];
  if (!spec) { c.innerHTML = `<div class="card">Modèle inconnu</div>`; return; }
  const view = state.listState[model] || (state.listState[model] = { q: "", offset: 0 });
  const q = view.q;
  const pageSize = 50;
  const offset = view.offset;
  const data = await api(`/${model}?q=${encodeURIComponent(q)}&limit=${pageSize}&offset=${offset}`);
  const fields = Object.entries(spec.fields).filter(([k, f]) => f.type !== "textarea" && f.type !== "password");
  const cols = fields.slice(0, 7);
  const refNames = await loadRefNames(model, data.items);

  c.innerHTML = `
    <div class="page-head"><h2>${spec.icon || "•"} ${esc(spec.label)}</h2>
      <input id="m-search" placeholder="Rechercher…" value="${esc(q)}" style="max-width:220px">
      <span class="spacer"></span>
      <span class="badge info">${data.total} enregistrement(s)</span>
      <button class="btn btn-sm" id="m-export">⬇ CSV</button>
      ${spec.read_only ? "" : `<button class="btn btn-primary btn-sm" id="m-new">＋ Nouveau</button>`}
    </div>
    ${modelToolbar(model)}
    <div class="table-wrap"><table><thead><tr>
      <th>ID</th>${cols.map(([k, f]) => `<th>${esc(f.label)}</th>`).join("")}<th></th></tr></thead>
      <tbody>${data.items.map((row) => `<tr data-id="${esc(row.id)}">
        <td><b>${esc(row.id)}</b></td>
        ${cols.map(([k]) => `<td>${fmtCell(model, k, row[k], refNames)}</td>`).join("")}
        <td>›</td></tr>`).join("") || `<tr><td colspan="9" style="color:var(--i-muted)">Aucun enregistrement</td></tr>`}</tbody>
    </table></div>
    <div class="table-pagination">
      <span>Affichage ${data.total ? offset + 1 : 0}–${Math.min(offset + data.items.length, data.total)} sur ${data.total}</span>
      <div><button class="btn btn-sm" id="m-prev" ${offset <= 0 ? "disabled" : ""}>← Précédent</button>
      <button class="btn btn-sm" id="m-next" ${offset + data.items.length >= data.total ? "disabled" : ""}>Suivant →</button></div>
    </div>`;

  $("#m-export").onclick = () => downloadCsv(model);
  if ($("#m-new")) $("#m-new").onclick = () => formModal(model, null);
  $("#m-search").oninput = debounce((e) => { view.q = e.target.value; view.offset = 0; route(); }, 350);
  $("#m-prev").onclick = () => { view.offset = Math.max(0, offset - pageSize); route(); };
  $("#m-next").onclick = () => { if (offset + data.items.length < data.total) { view.offset = offset + pageSize; route(); } };
  $$("tbody tr[data-id]", c).forEach((tr) => (tr.onclick = () => formModal(model, tr.dataset.id)));
  attachToolbar(model, c);
}

function modelToolbar(model) {
  const bars = {
    cutting_plans: `<div class="card"><h3>✂️ Optimiseur de coupe</h3>
      <div class="form-2col">
        <div><label>Largeur feuille (mm)</label><input id="cut-w" type="number" value="3210"></div>
        <div><label>Hauteur feuille (mm)</label><input id="cut-h" type="number" value="2250"></div>
        <div><label>Coût matière DA/m²</label><input id="cut-cost" type="number" value="0"></div>
        <div><label>Marge %</label><input id="cut-margin" type="number" value="35"></div>
      </div>
      <label>Pièces (une par ligne : largeur, hauteur, quantité)</label>
      <textarea id="cut-pieces" rows="3" placeholder="1200,600,4&#10;900,450,2"></textarea>
      <div class="form-actions"><button class="btn btn-primary" id="cut-run">Calculer rendement</button></div>
      <div id="cut-result"></div></div>`,
    equipement_devis: `<div class="card"><h3>⚖️ Comparaison multicritère des devis (score /100)</h3>
      <p style="color:var(--i-muted);margin-bottom:8px">Ouvre un devis enregistré puis clique « Comparer tous les devis » (pondération 25 % prix · 20 % qualité · 18 % efficacité · 15 % SAV · 10 % délai · 7 % garantie · 5 % énergie).</p>
      <div class="form-actions"><button class="btn btn-primary" id="eq-compare">Comparer tous les devis</button></div>
      <div id="eq-result"></div></div>`,
    supplier_offers: `<div class="card"><h3>🤝 Score BATNA</h3>
      <div class="form-2col">
        ${["technique", "prix", "sav", "garantie", "pieces", "delai", "formation", "references", "paiement"].map((k) => `<div><label>${k} /5</label><input type="number" min="0" max="5" step="0.5" value="3" id="batna-${k}"></div>`).join("")}
      </div>
      <div class="form-actions"><button class="btn btn-primary" id="batna-run">Calculer score & décision</button></div>
      <div id="batna-result"></div></div>`,
    articles: `<div class="card"><h3>📚 Classification ABC (valeur de stock)</h3>
      <div class="form-actions"><button class="btn btn-primary" id="abc-run">Classifier</button></div>
      <div id="abc-result"></div></div>`,
  };
  return bars[model] || "";
}

function attachToolbar(model, c) {
  const on = (id, fn) => { const el = $(id, c); if (el) el.onclick = fn; };
  if (model === "cutting_plans") {
    on("#cut-run", async () => {
      const pieces = $("#cut-pieces").value.trim().split("\n").filter(Boolean).map((l) => {
        const [w, h, q] = l.split(",").map((x) => parseFloat(x.trim()));
        return { largeur: w, hauteur: h, quantite: q || 1 };
      });
      try {
        const r = await api("/compute/cutting", { method: "POST", body: { largeur_feuille_mm: +$("#cut-w").value, hauteur_feuille_mm: +$("#cut-h").value, pieces, cout_m2: +$("#cut-cost").value, marge_pct: +$("#cut-margin").value } });
        $("#cut-result").innerHTML = `<div class="table-wrap"><table class="score-table"><tbody>
          <tr><td>Surface utile</td><td class="num">${r.surface_utile} m²</td><td>Feuilles nécessaires</td><td class="num">${r.nb_feuilles}</td></tr>
          <tr><td>Rendement matière</td><td class="num"><b>${r.rendement_pct} %</b></td><td>Chutes</td><td class="num">${r.surface_chute} m²</td></tr>
          <tr><td>Coût matière</td><td class="num">${fmtDA(r.cout_matiere)}</td><td>Prix recommandé</td><td class="num"><b>${fmtDA(r.prix_recommande)}</b></td></tr>
          <tr><td>Statut</td><td colspan="3"><span class="badge ${r.rendement_pct >= 88 ? "ok" : r.rendement_pct >= 75 ? "warn" : "bad"}">${r.statut}</span></td></tr>
        </tbody></table></div>`;
      } catch (e) { toast(e.message, "err"); }
    });
  }
  if (model === "equipement_devis") {
    on("#eq-compare", async () => {
      const all = await api("/equipement_devis?q=");
      try {
        const r = await api("/compute/equipment-score", { method: "POST", body: { offres: all.items } });
        $("#eq-result").innerHTML = `<div class="table-wrap"><table class="score-table"><thead><tr><th>Fournisseur</th><th>Coût total TTC</th><th>Délai (j)</th><th>Score</th><th>Décision</th></tr></thead><tbody>
          ${r.map((o) => `<tr><td>${esc(o.fournisseur_nom || o.fournisseur_id)}</td><td class="num">${fmtDA(o.cout_total)}</td><td class="num">${o.delai_jours}</td><td class="num"><b>${o.score_global}</b></td><td><span class="badge ${o.score_global >= 75 ? "ok" : o.score_global >= 60 ? "warn" : "bad"}">${o.decision}</span></td></tr>`).join("")}
        </tbody></table></div>`;
      } catch (e) { toast(e.message, "err"); }
    });
  }
  if (model === "supplier_offers") {
    on("#batna-run", async () => {
      const body = {};
      ["technique", "prix", "sav", "garantie", "pieces", "delai", "formation", "references", "paiement"].forEach((k) => (body[k] = +$(`#batna-${k}`).value));
      const r = await api("/compute/batna", { method: "POST", body });
      $("#batna-result").innerHTML = `<p style="margin-top:10px">Score : <b>${r.score} /5</b> — Décision : <span class="badge ${r.score >= 4.2 ? "ok" : r.score >= 3.5 ? "info" : "bad"}">${r.decision}</span></p>`;
    });
  }
  if (model === "articles") {
    on("#abc-run", async () => {
      const r = await api("/compute/abc", { method: "POST" });
      const counts = { A: 0, B: 0, C: 0 };
      r.classes && Object.values(r.classes).forEach((k) => counts[k]++);
      $("#abc-result").innerHTML = `<p style="margin-top:10px">Classe A : <b>${counts.A}</b> · Classe B : <b>${counts.B}</b> · Classe C : <b>${counts.C}</b> <span style="color:var(--i-muted)">(A = 80 % de la valeur cumulée)</span></p>`;
    });
  }
}

function fmtCell(model, key, val, refNames) {
  if (val === null || val === undefined || val === "") return "";
  if (key.endsWith("_id") && refNames[key]) return esc(refNames[key][val] || val);
  if (typeof val === "number") return `<span class="num">${new Intl.NumberFormat("fr-DZ", { maximumFractionDigits: 2 }).format(val)}</span>`;
  if (key === "statut" || key === "resultat" || key === "etat" || key === "decision") {
    const cls = /PAYÉE|ACCEPTÉ|OK|TERMINÉ|RETENIR|FAIT|DISPONIBLE|OPÉRATIONNEL|EXCELLENT|CLOS|MAÎTRISÉ|LIVRÉE/.test(val) ? "ok"
      : /PARTIEL|NÉGOCIER|EN_COURS|PLANIFIÉ|OBSERVATION|BROUILLON|ENVOYÉ|OUVERT|BON/.test(val) ? "warn" : /ANNULÉ|REFUSÉ|NON|ÉVITER|EN_PANNE|ECART|URGENTE|RETARD|BLOQUÉ|EN_RETARD|À_ANALYSER/.test(val) ? "bad" : "info";
    return `<span class="badge ${cls}">${esc(val)}</span>`;
  }
  return esc(val);
}

async function loadRefNames(model, items) {
  const spec = state.models[model];
  const refs = [...new Set(Object.entries(spec.fields).filter(([, f]) => f.type === "ref").map(([, f]) => f.ref_model))];
  const names = {};
  for (const refModel of refs) {
    const refSpec = state.models[refModel];
    if (!refSpec) continue;
    try {
      const data = await api(`/${refModel}?limit=1000`);
      const tf = refSpec.title_field;
      names[refModel] = Object.fromEntries(data.items.map((r) => [r.id, r[tf] || r.id]));
    } catch { names[refModel] = {}; }
  }
  const out = {};
  for (const [k, f] of Object.entries(spec.fields)) {
    if (f.type === "ref") out[k] = names[f.ref_model] || {};
  }
  return out;
}

/* ---------- formulaire ---------- */
function openModal(title, bodyHtml, wide) {
  $("#modal-title").textContent = title;
  $("#modal-body").innerHTML = bodyHtml;
  $("#modal-card").classList.toggle("modal-wide", Boolean(wide));
  $("#modal").classList.remove("hidden");
  const firstField = $("input, select, textarea, button", $("#modal-body"));
  if (firstField) firstField.focus();
}
function closeModal() { $("#modal").classList.add("hidden"); }
$("#modal-close").onclick = closeModal;
$("#modal").addEventListener("click", (e) => { if (e.target === $("#modal")) closeModal(); });

async function formModal(model, id, defaults = {}) {
  const spec = state.models[model];
  const item = id ? await api(`/${model}/${id}`) : { ...defaults };
  const title = (id ? "Modifier " : "Nouveau ") + spec.label + (id ? ` — ${id}` : "");
  const refOptions = {};
  for (const [k, f] of Object.entries(spec.fields)) {
    if (f.type === "ref" && f.ref_model) {
      try {
        const data = await api(`/${f.ref_model}?limit=1000`);
        refOptions[k] = data.items.map((r) => [r.id, `${r.id} — ${(r[state.models[f.ref_model].title_field] || "")}`]);
      } catch { refOptions[k] = []; }
    }
  }
  const fieldHtml = (k, f) => {
    const v = item[k] ?? f.default ?? "";
    const req = f.required ? "required" : "";
    if (f.type === "combo")
      return `<div><label>${esc(f.label)}</label><select name="${k}" ${req}>${f.options.map((o) => `<option ${String(v) === String(o) ? "selected" : ""}>${esc(o)}</option>`).join("")}</select></div>`;
    if (f.type === "ref")
      return `<div><label>${esc(f.label)}</label><select name="${k}" ${req}><option value="">—</option>${(refOptions[k] || []).map(([id, label]) => `<option value="${esc(id)}" ${v === id ? "selected" : ""}>${esc(label)}</option>`).join("")}</select></div>`;
    if (f.type === "bool")
      return `<div><label>${esc(f.label)}</label><select name="${k}"><option value="1" ${v == 1 ? "selected" : ""}>Oui</option><option value="0" ${v == 0 ? "selected" : ""}>Non</option></select></div>`;
    if (f.type === "textarea")
      return `<div style="grid-column:1/-1"><label>${esc(f.label)}</label><textarea name="${k}" rows="3">${esc(v)}</textarea></div>`;
    if (f.type === "password")
      return `<div><label>${esc(f.label)}</label><input name="${k}" type="password" ${id ? "" : "required"} placeholder="${id ? "(inchangé)" : ""}"></div>`;
    const t = f.type === "number" ? "number" : f.type === "date" ? "date" : "text";
    return `<div><label>${esc(f.label)}</label><input name="${k}" type="${t}" value="${esc(v)}" step="${f.step || ""}" ${req}></div>`;
  };
  const fieldsHtml = Object.entries(spec.fields).map(([k, f]) => fieldHtml(k, f)).join("");
  const linesHtml = spec.lines ? `
    <h3 style="margin-top:16px">${esc(spec.lines.label)}</h3>
    <table class="lines-table" id="lines-table"><thead><tr>
      <th>Désignation</th><th>Qté</th><th>Prix unitaire</th><th>Remise %</th><th>TVA</th><th>Total HT</th><th></th></tr></thead>
    <tbody>${(item.lines || [{}, {}, {}]).map(lineRow).join("")}</tbody></table>
    <button class="btn btn-sm" id="line-add" style="margin-top:8px">＋ Ligne</button>
    <p style="margin-top:8px" id="lines-totals"></p>` : "";

  openModal(title, `
    <form id="item-form">
      <div class="form-2col">${fieldsHtml}</div>
      ${linesHtml}
      <div class="form-actions">
        ${id && !spec.no_edit ? `<button type="button" class="btn btn-danger" id="item-delete">Supprimer</button>` : ""}
        <button type="button" class="btn btn-ghost" id="item-cancel">Annuler</button>
        <button type="submit" class="btn btn-primary">Enregistrer</button>
      </div>
    </form>`, true);

  if (spec.lines) {
    const recalc = () => {
      let ht = 0, tva = 0;
      $$("#lines-table tbody tr").forEach((tr) => {
        const q = +$("input[name=l-quantite]", tr).value || 0;
        const pu = +$("input[name=l-prix_unitaire]", tr).value || 0;
        const rem = +$("input[name=l-remise_pct]", tr).value || 0;
        const tx = +$("select[name=l-tva_taux]", tr).value || 0;
        const total = q * pu * (1 - rem / 100);
        $("td.line-total", tr).textContent = new Intl.NumberFormat("fr-DZ").format(Math.round(total * 100) / 100);
        ht += total; tva += total * tx;
      });
      $("#lines-totals").innerHTML = `Total HT : <b>${fmtDA(ht)}</b> · TVA : <b>${fmtDA(tva)}</b> · TTC : <b>${fmtDA(ht + tva)}</b>`;
    };
    $("#lines-table").addEventListener("input", recalc);
    $("#lines-table").addEventListener("change", recalc);
    $("#lines-table").addEventListener("click", (event) => {
      const remove = event.target.closest(".line-remove");
      if (remove) { remove.closest("tr").remove(); recalc(); }
    });
    $("#line-add").onclick = () => { $("#lines-table tbody").insertAdjacentHTML("beforeend", lineRow({})); recalc(); };
    recalc();
  }

  $("#item-cancel").onclick = closeModal;
  const delBtn = $("#item-delete");
  if (delBtn) delBtn.onclick = async () => {
    if (!confirm(`Supprimer ${id} définitivement ?`)) return;
    try { await api(`/${model}/${id}`, { method: "DELETE" }); closeModal(); toast("Supprimé", "ok"); route(); }
    catch (e) { toast(e.message, "err"); }
  };
  $("#item-form").onsubmit = async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    const body = {};
    for (const [k, f] of Object.entries(spec.fields)) {
      if (!(k in fd) && f.type !== "password") continue;
      const raw = fd.get(k);
      if (f.type === "password") { if (raw) body[k] = raw; continue; }
      if (raw === "" && f.type === "number") body[k] = 0;
      else body[k] = raw;
    }
    try {
      let itemId = id;
      if (id) { await api(`/${model}/${id}`, { method: "PATCH", body }); }
      else { const r = await api(`/${model}`, { method: "POST", body }); itemId = r.id; }
      if (spec.lines) {
        const lines = $$("#lines-table tbody tr").map((tr) => ({
          designation: $("input[name=l-designation]", tr).value,
          quantite: +$("input[name=l-quantite]", tr).value || 0,
          prix_unitaire: +$("input[name=l-prix_unitaire]", tr).value || 0,
          remise_pct: +$("input[name=l-remise_pct]", tr).value || 0,
          tva_taux: +$("select[name=l-tva_taux]", tr).value || 0,
        })).filter((l) => l.designation || l.quantite);
        const fk = spec.lines.fk;
        await api(`/${model}/${itemId}/lines`, { method: "POST", body: { lines } });
      }
      closeModal();
      toast(`${spec.label} enregistré${itemId ? " : " + itemId : ""}`, "ok");
      route();
    } catch (err) { toast(err.message, "err"); }
  };
}

function lineRow(l) {
  return `<tr>
    <td><input name="l-designation" value="${esc(l.designation || "")}" placeholder="Désignation"></td>
    <td><input name="l-quantite" type="number" step="0.01" value="${l.quantite ?? 1}" style="width:80px"></td>
    <td><input name="l-prix_unitaire" type="number" step="1" value="${l.prix_unitaire ?? 0}" style="width:120px"></td>
    <td><input name="l-remise_pct" type="number" step="1" value="${l.remise_pct ?? 0}" style="width:70px"></td>
    <td><select name="l-tva_taux" style="width:70px"><option value="0.19" ${(l.tva_taux ?? 0.19) == 0.19 ? "selected" : ""}>19%</option><option value="0.09" ${(l.tva_taux ?? 0.19) == 0.09 ? "selected" : ""}>9%</option><option value="0" ${l.tva_taux == 0 ? "selected" : ""}>0%</option></select></td>
    <td class="line-total num">0</td>
    <td><button type="button" class="btn btn-ghost btn-sm line-remove" aria-label="Supprimer la ligne">✕</button></td>
  </tr>`;
}

/* ================= MES lean — Andon / OEE ================= */
const ANDON_COLORS = { ROUGE: "var(--i-danger)", ORANGE: "#f59e0b", JAUNE: "#eab308", VERT: "var(--i-ok)" };

async function renderAndon(c) {
  const d = await api("/mes/andon");
  const card = (s) => `
    <div class="card" style="border-left:4px solid ${ANDON_COLORS[s.niveau] || "var(--i-border)"}">
      <h3 style="margin:0">${esc(s.atelier)} · <span style="color:${ANDON_COLORS[s.niveau]}">${esc(s.niveau)}</span></h3>
      <p style="margin:6px 0"><b>${esc(s.motif)}</b>${s.poste ? " · " + esc(s.poste) : ""}</p>
      <p style="color:var(--i-muted);font-size:11px;margin:0 0 6px">Signalé le ${esc(s.date_signal)} par ${esc(s.signal_par || "?")} · statut ${esc(s.statut)}</p>
      ${s.statut !== "RESOLU" ? `<button class="btn btn-sm btn-primary andon-resolve" data-id="${esc(s.id)}">✔ Marquer résolu</button>` : ""}
    </div>`;
  c.innerHTML = `
    <div class="page-head"><h2>🚨 Board Andon — signaux d'atelier en temps réel</h2><span class="spacer"></span>
      <span class="badge" style="background:${ANDON_COLORS.ROUGE};color:#fff">${d.comptes.ROUGE} rouge</span>
      <span class="badge" style="background:${ANDON_COLORS.ORANGE};color:#fff">${d.comptes.ORANGE} orange</span>
      <span class="badge" style="background:${ANDON_COLORS.JAUNE};color:#fff">${d.comptes.JAUNE} jaune</span></div>
    <div class="kpi-grid">
      <div class="kpi ${d.comptes.ROUGE ? "bad" : "ok"}"><div class="kpi-label">Signaux rouges actifs</div><div class="kpi-value">${d.comptes.ROUGE}</div><div class="kpi-hint">arrêt ligne — action immédiate</div></div>
      <div class="kpi ${d.comptes.ORANGE ? "warn" : ""}"><div class="kpi-label">Oranges actifs</div><div class="kpi-value">${d.comptes.ORANGE}</div><div class="kpi-hint">dégradation — surveillance</div></div>
      <div class="kpi"><div class="kpi-label">Délai moyen de résolution</div><div class="kpi-value">${d.delai_resolution_moyen_j === null ? "n/d" : d.delai_resolution_moyen_j + " j"}</div><div class="kpi-hint">statut RESOLU</div></div>
    </div>
    <div class="dash-grid">
      ${Object.keys(d.par_atelier).length ? Object.entries(d.par_atelier).map(([a, list]) =>
        `<div class="card full"><h3>🏭 ${esc(a)}</h3><div class="kpi-grid">${list.map(card).join("")}</div></div>`).join("")
        : `<div class="card full"><p style="color:var(--i-ok)">✔ Aucun signal actif — tous les ateliers sont au vert.</p></div>`}
    </div>
    <p style="color:var(--i-muted);font-size:11px">Règle lean (pattern Andon) : tout signal ROUGE résolu doit être couvert par une contre-mesure permanente (module Qualité → Contre-mesures) — « stop fixing the same mistake twice ».</p>`;
  $$(".andon-resolve", c).forEach((button) => {
    button.addEventListener("click", () => resolveAndon(button.dataset.id));
  });
}

window.resolveAndon = async (id) => {
  try { await api(`/andon_signals/${id}`, { method: "PATCH", body: { statut: "RESOLU" } }); toast("Signal résolu", "ok"); route(); }
  catch (e) { toast(e.message, "err"); }
};

async function renderOEE(c) {
  const d = await api("/mes/oee?jours=30");
  const gauge = (a) => {
    const oee = a.oee ?? 0, w = Math.min(100, oee);
    const color = "var(--i-accent)";
    return `<div class="gantt-row"><span class="gantt-label">${esc(a.atelier)} <span style="color:var(--i-muted)">${a.n_releves} relevé(s)</span></span>
      <div class="gantt-track" style="height:18px;position:relative">
        <div class="gantt-bar" style="width:${w}%;background:${color}"></div>
        <div style="position:absolute;left:85%;top:0;bottom:0;width:2px;background:var(--i-text)"></div>
      </div>
      <span class="gantt-pct">${oee === null ? "n/d" : oee.toFixed(1) + " %"}</span></div>`;
  };
  c.innerHTML = `
    <div class="page-head"><h2>📈 OEE / TRS — 30 derniers jours</h2></div>
    <div class="kpi-grid">
      <div class="kpi"><div class="kpi-label">OEE moyen pondéré — tous relevés</div>
        <div class="kpi-value">${d.oee_moyen === null ? "n/d" : d.oee_moyen + " %"}</div><div class="kpi-hint">calcul automatique Dispo × Perf × Qual</div></div>
      <div class="kpi"><div class="kpi-label">Repère indicatif</div><div class="kpi-value">${d.repere_indicatif_pct} %</div><div class="kpi-hint">non universel — cible à définir localement, par atelier</div></div>
    </div>
    <div class="dash-grid">
      <div class="card full"><h3>🏭 OEE par atelier (barre verticale = repère indicatif, non contractuel)</h3>
        ${d.par_atelier.length ? d.par_atelier.map(gauge).join("") : `<p style="color:var(--i-muted)">Aucun relevé — Production verre → Relevés OEE/TRS (le calcul est automatique à l'enregistrement).</p>`}</div>
      <div class="card"><h3>⏸ Pertes par motif d'arrêt (Pareto des arrêts)</h3>
        ${d.pertes_par_motif.length ? d.pertes_par_motif.map((m) => `<div class="gantt-row"><span class="gantt-label">${esc(m.arret_motif)}</span><div class="gantt-track"><div class="gantt-bar" style="width:${Math.min(100, m.total_min / 6)}%;background:var(--i-warn)"></div></div><span class="gantt-pct">${m.total_min} min</span></div>`).join("") : `<p style="color:var(--i-muted)">Aucun arrêt enregistré.</p>`}</div>
      <div class="card"><h3>📉 Tendance OEE journalière</h3>
        ${d.tendance.length ? svgBars(d.tendance.map((t) => ({ label: t.date_releve, a: t.oee || 0, b: 0, unit: "%" }))) : "Aucune donnée"}</div>
    </div>`;
}

/* ================= Industrie 5.0 — carbone / compétences ================= */
async function renderCarbon(c) {
  const d = await api("/i5/carbon?jours=90");
  c.innerHTML = `
    <div class="page-head"><h2>🌱 Carbone & énergie — 90 jours (Industrie 5.0 : durabilité)</h2></div>
    <div class="kpi-grid">
      <div class="kpi"><div class="kpi-label">CO₂ total période</div><div class="kpi-value">${new Intl.NumberFormat("fr-DZ").format(d.co2_total_kg)} kg</div><div class="kpi-hint">kWh × facteur + gaz × 2 kg/m³</div></div>
      <div class="kpi"><div class="kpi-label">Intensité globale</div><div class="kpi-value">${d.intensite_globale_kg_m2 === null ? "n/d" : d.intensite_globale_kg_m2 + " kg/m²"}</div><div class="kpi-hint">CO₂ / m² produits</div></div>
      <div class="kpi warn"><div class="kpi-label">Facteur réseau utilisé</div><div class="kpi-value" style="font-size:16px">${d.facteur_co2_kg_kwh} kgCO₂e/kWh</div><div class="kpi-hint">modifiable : Administration → Paramètres (clé facteur_co2_kg_kwh)</div></div>
    </div>
    <div class="dash-grid"><div class="card full"><h3>🏭 Par atelier</h3>
      ${d.ateliers.length ? `<div class="table-wrap"><table><thead><tr><th>Atelier</th><th>kWh</th><th>m² produits</th><th>CO₂ élec.</th><th>CO₂ gaz</th><th>CO₂ total</th><th>kg CO₂/m²</th></tr></thead>
      <tbody>${d.ateliers.map((a) => `<tr><td><b>${esc(a.atelier)}</b></td><td class="num">${a.kwh}</td><td class="num">${a.m2}</td><td class="num">${a.co2_electricite_kg}</td><td class="num">${a.co2_gaz_kg}</td><td class="num">${a.co2_total_kg}</td><td class="num">${a.co2_par_m2_kg ?? "n/d"}</td></tr>`).join("")}</tbody></table></div>`
      : `<p style="color:var(--i-muted)">Aucun relevé — Industrie 5.0 → Énergie & carbone (saisir kWh et m² produits).</p>`}</div></div>
    <p style="color:var(--i-muted);font-size:11px">⚠ ${esc(d.note)}</p>`;
}

async function renderDevelopment(c) {
  const d = await api("/i5/development");
  const needs = d.besoins_declares;
  const actions = d.actions;
  const overdue = (a) => a.statut !== "TERMINE" && a.statut !== "ANNULE" && a.date_prevue && a.date_prevue < d.date;
  c.innerHTML = `
    <div class="page-head"><h2>🎓 Parcours de formation & développement</h2><span class="spacer"></span>
      <button class="btn btn-primary btn-sm" id="training-new">＋ Nouvelle action</button><button class="btn btn-sm" id="training-refresh">↻ Actualiser</button></div>
    <p class="management-note">Parcours inspiré des systèmes d'apprentissage : besoin explicitement déclaré → objectif observable → tutorat/formation → évaluation et preuve. Les compétences ne sont jamais promues automatiquement; l'évaluation reste humaine et doit être discutée avec la personne concernée.</p>
    <div class="kpi-grid">
      <div class="kpi"><div class="kpi-label">Besoins déclarés</div><div class="kpi-value">${d.summary.besoins_declares}</div><div class="kpi-hint">depuis la matrice opérateur-compétence</div></div>
      <div class="kpi"><div class="kpi-label">Actions ouvertes</div><div class="kpi-value">${d.summary.actions_ouvertes}</div><div class="kpi-hint">planifiées ou en cours</div></div>
      <div class="kpi ${d.summary.actions_en_retard ? "warn" : ""}"><div class="kpi-label">Actions échues</div><div class="kpi-value">${d.summary.actions_en_retard}</div><div class="kpi-hint">date planifiée dépassée</div></div>
      <div class="kpi"><div class="kpi-label">Actions documentées comme terminées</div><div class="kpi-value">${d.summary.actions_terminees}</div><div class="kpi-hint">clôture avec preuve et évaluation</div></div>
    </div>
    <div class="card"><div class="management-section-head"><h3>Besoins de formation déclarés</h3><span class="badge">${needs.length}</span></div>
      ${needs.length ? `<div class="table-wrap"><table><thead><tr><th>Personne</th><th>Atelier</th><th>Compétence</th><th>Niveau saisi</th><th>Observation</th><th>Parcours</th></tr></thead><tbody>
      ${needs.map((g, i) => `<tr><td><b>${esc(g.operateur)}</b></td><td>${esc(g.atelier || "—")}</td><td>${esc(g.competence)}</td><td>${esc(g.niveau || "n/d")}</td><td>${esc(g.observations || "—")}</td><td>${g.action_existante ? `<span class="badge info">Action déjà ouverte</span>` : `<button class="btn btn-sm training-from-gap" data-index="${i}">Planifier →</button>`}</td></tr>`).join("")}</tbody></table></div>`
        : `<p class="empty-state">${d.etat_donnees === "AUCUNE_ACTION_ENREGISTREE" ? "Aucun besoin ni parcours saisi. Évaluer les compétences avec l'encadrement et les personnes concernées." : "Aucun besoin de formation actuellement marqué dans la matrice."}</p>`}</div>
    <div class="card"><div class="management-section-head"><h3>Registre des actions de développement</h3><span class="badge">${actions.length} enregistrement(s)</span></div>
      ${actions.length ? `<div class="table-wrap"><table><thead><tr><th>Personne</th><th>Compétence</th><th>Objectif</th><th>Mode</th><th>Prévue</th><th>État</th><th>Résultat</th><th>Preuve</th></tr></thead><tbody>
      ${actions.map((a) => `<tr class="training-action-row" data-id="${esc(a.id)}"><td><b>${esc(a.operateur)}</b><small>${esc(a.atelier || "")}</small></td><td>${esc(a.competence)}</td><td>${esc(a.objectif_pedagogique)}</td><td>${esc(a.mode_formation)}</td><td>${esc(a.date_prevue || "—")}${overdue(a) ? ` <span class="badge warn">ÉCHUE</span>` : ""}</td><td>${esc(a.statut)}</td><td>${esc(a.resultat || "A_EVALUER")}</td><td>${a.preuve ? "Documentée" : "À renseigner"}</td></tr>`).join("")}</tbody></table></div>`
      : `<p class="empty-state">Aucune action de formation enregistrée.</p>`}</div>
    <p class="management-footnote">${esc(d.note)}</p>`;
  $("#training-new").onclick = () => formModal("training_actions", null);
  $("#training-refresh").onclick = route;
  $$(".training-from-gap", c).forEach((button) => button.addEventListener("click", () => {
    const gap = needs[Number(button.dataset.index)];
    formModal("training_actions", null, { operateur: gap.operateur, atelier: gap.atelier, competence: gap.competence,
      objectif_pedagogique: `Développer ${gap.competence} à partir du niveau ${gap.niveau || "à évaluer"}; préciser une tâche observable et les critères de réussite.`,
      mode_formation: "TUTORAT", date_prevue: d.date, statut: "PLANIFIE" });
  }));
  $$(".training-action-row", c).forEach((row) => row.addEventListener("click", () => formModal("training_actions", row.dataset.id)));
}

async function renderSkills(c) {
  const d = await api("/i5/skills");
  const NV = { "0_AUCUN": 0, "1_INITIATION": 1, "2_AUTONOME": 2, "3_REFERENT": 3, "4_FORMATEUR": 4 };
  const heat = (n) => ["#3f3f46", "#7f1d1d", "#b45309", "#15803d", "#0e7490"][n] || "#3f3f46";
  c.innerHTML = `
    <div class="page-head"><h2>🧑‍🏭 Matrice de compétences (Industrie 5.0 : human-centric)</h2></div>
    <div class="kpi-grid">
      <div class="kpi"><div class="kpi-label">Opérateurs évalués</div><div class="kpi-value">${d.nb_operateurs}</div></div>
      <div class="kpi ${d.taux_polyvalence_pct >= 50 ? "ok" : "warn"}"><div class="kpi-label">Polyvalents (≥ 3 compétences autonome+)</div>
        <div class="kpi-value">${d.taux_polyvalence_pct === null ? "n/d" : d.taux_polyvalence_pct + " %"}</div><div class="kpi-hint">résilience de l'organisation (I5.0)</div></div>
      <div class="kpi ${d.besoins_formation.length ? "warn" : "ok"}"><div class="kpi-label">Besoins formation</div><div class="kpi-value">${d.besoins_formation.length}</div></div>
    </div>
    <div class="dash-grid"><div class="card full"><h3>📋 Matrice (couleur = niveau : 0 aucun → 4 formateur)</h3>
      ${d.matrice.length ? `<div class="table-wrap"><table><thead><tr><th>Opérateur</th><th>Atelier</th><th>Compétence</th><th>Niveau</th><th>Formation ?</th></tr></thead>
      <tbody>${d.matrice.map((r) => {
        const n = NV[r.niveau] ?? 0;
        return `<tr><td><b>${esc(r.operateur)}</b></td><td>${esc(r.atelier || "")}</td><td>${esc(r.competence)}</td>
        <td><span class="badge" style="background:${heat(n)};color:#fff">${esc(r.niveau)}</span></td><td>${r.besoin_formation ? "⚠ oui" : ""}</td></tr>`;
      }).join("")}</tbody></table></div>`
      : `<p style="color:var(--i-muted)">Matrice vide — Industrie 5.0 → Matrice de compétences (évaluer chaque opérateur 0–4 par compétence).</p>`}</div></div>`;
}

/* ================= PALETTE Ctrl+K (inspiration Twenty) ================= */
$("#btn-palette").onclick = () => openPalette();
document.addEventListener("keydown", (e) => {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); openPalette(); }
  if (e.key === "Escape") { $("#palette").classList.add("hidden"); closeModal(); setSidebarOpen(false); }
});
function openPalette() {
  const wrap = $("#palette");
  wrap.classList.remove("hidden");
  const inp = $("#palette-input");
  inp.value = "";
  renderPalette("");
  inp.focus();
}
function renderPalette(q) {
  const entries = [["dashboard", "Command Center", "⚡", "Vue"],
    ["m/asset_operations_view", "Fiabilité actifs & ordres maintenance", "🛠️", "Équipements"],
    ["m/i5_development_view", "Parcours de formation & développement", "🎓", "Industrie 5.0"],
    ["m/daily_management_view", "Revue quotidienne SQCDP", "🧭", "Pilotage"],
    ["m/management_scorecard_view", "Scorecard stratégique Hoshin / OKR", "🎯", "Pilotage"]];
  for (const [name, spec] of Object.entries(state.models || {})) {
    entries.push([`m/${name}`, spec.label, spec.icon || "•", MODULE_LABELS[spec.module] || spec.module]);
  }
  entries.push(["theme", "Basculer thème clair/sombre", "◐", "Action"], ["backup", "Sauvegarde base de données", "💾", "Action"]);
  const res = entries.filter(([, label, , group]) => (label + group).toLowerCase().includes(q.toLowerCase())).slice(0, 12);
  $("#palette-results").innerHTML = res.map(([r, label, ico, group], i) =>
    `<div class="palette-item ${i === 0 ? "sel" : ""}" data-route="${r}"><span class="pi-ico">${ico}</span>${esc(label)}<span class="pi-hint">${esc(group)}</span></div>`).join("");
  $$(".palette-item").forEach((el) => (el.onclick = () => { paletteGo(el.dataset.route); }));
}
function paletteGo(r) {
  $("#palette").classList.add("hidden");
  if (r === "theme") { $("#btn-theme").click(); return; }
  if (r === "backup") { $("#dash-backup") ? $("#dash-backup").click() : (async () => { try { const x = await api("/admin/backup", { method: "POST" }); toast("Sauvegarde : " + x.path, "ok"); } catch (e) { toast(e.message, "err"); } })(); return; }
  location.hash = "#/" + r;
}
$("#palette").addEventListener("click", (e) => { if (e.target === $("#palette")) $("#palette").classList.add("hidden"); });
$("#palette-input").addEventListener("input", (e) => renderPalette(e.target.value));
$("#palette-input").addEventListener("keydown", (e) => {
  const first = $(".palette-item");
  if (e.key === "Enter" && first) paletteGo(first.dataset.route);
});

function debounce(fn, ms) { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; }

/* ================= FINANCE ================= */
function svgTornado(facteurs, resultatBase) {
  if (!facteurs || !facteurs.length) return "Aucun facteur";
  const maxAmp = Math.max(...facteurs.map((f) => f.amplitude)) || 1;
  const rows = facteurs.map((f) => {
    const wP = Math.abs(f.impact_plus) / maxAmp * 46;
    const wM = Math.abs(f.impact_moins) / maxAmp * 46;
    return `<div class="gantt-row"><span class="gantt-label" title="±${f.variation_pct} % sur ${esc(f.facteur)}">${esc(f.facteur)} <span style="color:var(--i-muted)">±${f.variation_pct} %</span></span>
      <div class="gantt-track" style="height:18px">
        <div class="gantt-bar" style="left:50%;width:${wP}%;background:var(--i-ok)"></div>
        <div class="gantt-bar" style="left:${50 - wM}%;width:${wM}%;background:var(--i-danger)"></div>
      </div>
      <span class="gantt-pct">${f.impact_plus >= 0 ? "+" : ""}${new Intl.NumberFormat("fr-DZ", { notation: "compact" }).format(f.impact_plus)} / ${f.impact_moins >= 0 ? "+" : ""}${new Intl.NumberFormat("fr-DZ", { notation: "compact" }).format(f.impact_moins)}</span></div>`;
  }).join("");
  return rows + `<p style="color:var(--i-muted);font-size:11px;margin-top:8px">Barre verte : facteur en hausse → effet sur le résultat · rouge : facteur en baisse · Résultat de base : <b>${fmtDA(resultatBase)}</b> · Lecture : le facteur le plus large est le plus critique (analyse de sensibilité one-at-a-time).</p>`;
}

async function renderFinance(c) {
  const [plan, mc, cf, kpis, be, tn] = await Promise.all([
    api("/finance/plan"),
    api("/compute/montecarlo", { method: "POST", body: { ca_base: 4800000, marge_pct: 25, resultat_net_base: -522000, iterations: 2000 } }).catch(() => null),
    api("/compute/cashflow?ca_mensuel=400000&marge_pct=25&charges_fixes=60000").catch(() => null),
    api("/finance/kpis").catch(() => null),
    api("/finance/breakeven").catch(() => null),
    api("/finance/tornado", { method: "POST", body: { ca: 4800000, taux_marge_pct: 25, charges_fixes: 720000 } }).catch(() => null),
  ]);
  const kpiRow = (k) => {
    const v = k.valeur === null || k.valeur === undefined ? "n/d" : (k.unite === "DA" ? fmtDA(k.valeur) : `${k.valeur} ${k.unite}`);
    const ecart = (k.cible !== null && k.cible !== undefined && k.valeur !== null && k.valeur !== undefined && k.unite === "%")
      ? `<span class="badge ${k.valeur >= k.cible ? "ok" : "warn"}">cible ${k.cible} %</span>` : "";
    return `<tr><td><b>${esc(k.kpi)}</b></td><td class="num">${v}</td><td>${ecart}</td><td style="color:var(--i-muted);font-size:11px">${esc(k.formule)}</td></tr>`;
  };
  c.innerHTML = `
    <div class="page-head"><h2>📈 Finance — pilotage, simulations, rentabilité</h2></div>
    <div class="dash-grid">
      ${kpis ? `<div class="card full"><h3>🎯 Tableau de bord de gestion ${kpis.annee} — indicateurs & formules</h3>
        <div class="table-wrap"><table><thead><tr><th>Indicateur</th><th>Valeur</th><th>Cible</th><th>Formule (auditable)</th></tr></thead>
        <tbody>${kpis.kpis.map(kpiRow).join("")}</tbody></table></div></div>` : ""}
      ${be ? `<div class="card"><h3>⚖️ Seuil de rentabilité (coût-volume-profit)</h3>
        <div class="kpi-grid">
          <div class="kpi"><div class="kpi-label">Seuil CA*</div><div class="kpi-value">${be.seuil_ca === null ? "n/d" : fmtDA(be.seuil_ca)}</div></div>
          <div class="kpi ${be.rentable ? "ok" : "bad"}"><div class="kpi-label">Position</div><div class="kpi-value" style="font-size:16px">${be.rentable ? "AU-DESSUS du seuil" : "SOUS le seuil"}</div></div>
          <div class="kpi"><div class="kpi-label">Marge de sécurité</div><div class="kpi-value">${be.marge_securite_pct} %</div></div>
        </div>
        <p style="color:var(--i-muted);font-size:11px;margin-top:8px">${esc(be.formule)} · TMSVC = ${be.tmsvc_pct} % · Hypothèses : CF ${fmtDA(be.charges_fixes)}, CA ${fmtDA(be.ca)}, CV ${fmtDA(be.couts_variables)} (plan financier — à affiner avec votre comptabilité réelle).</p></div>` : ""}
    <div class="dash-grid">
      <div class="card full"><h3>🏛️ Plan financier 2027-2031 (données initiales — hypothèses à valider)</h3>
        <div class="table-wrap"><table><thead><tr><th>Année</th><th>CA HT</th><th>EBITDA</th><th>Résultat net</th><th>Marge brute %</th><th>BEP mensuel</th><th>VAN cumulée</th><th>WACC %</th><th>TRI %</th></tr></thead>
        <tbody>${plan.plan.map((p) => `<tr><td><b>${p.annee}</b></td><td class="num">${fmtDA(p.ca_ht)}</td><td class="num">${fmtDA(p.ebitda)}</td><td class="num">${fmtDA(p.resultat_net)}</td><td class="num">${p.marge_brute_pct}</td><td class="num">${fmtDA(p.bep_mensuel)}</td><td class="num">${fmtDA(p.van_cumulee)}</td><td class="num">${p.wacc}</td><td class="num">${p.tri}</td></tr>`).join("")}</tbody></table></div></div>
      <div class="card full"><h3>🌪️ Sensibilité du résultat — diagramme Tornado (facteurs classés par criticité)</h3>
        ${svgTornado(tn && tn.facteurs, tn && tn.resultat_base)}</div>
      <div class="card"><h3>🎲 Monte Carlo — résultat net (P10 / P50 / P90)</h3>
        ${mc ? (mc.disponible ? `<div class="kpi-grid"><div class="kpi bad"><div class="kpi-label">P10 pessimiste</div><div class="kpi-value">${fmtDA(mc.p10)}</div></div>
          <div class="kpi"><div class="kpi-label">P50 médian</div><div class="kpi-value">${fmtDA(mc.p50)}</div></div>
          <div class="kpi ok"><div class="kpi-label">P90 optimiste</div><div class="kpi-value">${fmtDA(mc.p90)}</div></div></div>`
          : `<p class="error">${esc(mc.message)}</p>`) : "Calcul indisponible"}</div>
      <div class="card"><h3>💧 Cash-flow prévisionnel 12 mois (CA +2 %/mois, encaissement à 1 mois)</h3>
        <p style="color:var(--i-muted);font-size:11px;margin-bottom:8px">Hypothèse : aucun encaissement antérieur au début de la simulation (M1 = 0).</p>
        ${cf ? `<div class="table-wrap"><table><thead><tr><th>Mois</th><th>CA</th><th>Encaissement</th><th>Marge</th><th>Résultat</th></tr></thead>
        <tbody>${cf.map((m) => `<tr><td>M${m.mois}</td><td class="num">${fmtDA(m.ca)}</td><td class="num">${fmtDA(m.encaissement)}</td><td class="num">${fmtDA(m.marge)}</td><td class="num" style="color:${m.resultat >= 0 ? "var(--i-ok)" : "var(--i-danger)"}">${fmtDA(m.resultat)}</td></tr>`).join("")}</tbody></table></div>` : ""}</div>
      <div class="card full"><h3>📒 Journal comptable simplifié (écritures récentes)</h3>
        ${plan.journal.length ? `<div class="table-wrap"><table><thead><tr><th>Date</th><th>Compte</th><th>Libellé</th><th>Débit</th><th>Crédit</th></tr></thead>
        <tbody>${plan.journal.map((j) => `<tr><td>${esc(j.date_ecriture)}</td><td><span class="badge info">${esc(j.compte)}</span></td><td>${esc(j.libelle)}</td><td class="num">${fmtDA(j.debit)}</td><td class="num">${fmtDA(j.credit)}</td></tr>`).join("")}</tbody></table></div>` : `<p style="color:var(--i-muted)">Aucune écriture — les écritures se créent à l'émission des factures.</p>`}</div>
    </div>`;
}

/* démarrage */
(async () => {
  try { await boot(); }
  catch { showLogin(); }
})();

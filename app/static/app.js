/* ISSINDUST-SPI v8 SENTINEL — frontend SPA zéro-dépendance (hors-ligne) */
"use strict";

const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const fmtDA = (v) => new Intl.NumberFormat("fr-DZ", { maximumFractionDigits: 0 }).format(v || 0) + " DA";
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

const state = { me: null, models: null, theme: localStorage.getItem("theme") || "dark" };
document.body.dataset.theme = state.theme;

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
  gouvernance: "Gouvernance", qms: "Qualité ISO 9001", admin: "Administration",
};
const MODULE_ICONS = { dashboard: "⚡", ventes: "🧾", achats: "🤝", stocks: "📦", production: "🏭", equipements: "⚙️", finance: "📈", gouvernance: "🧭", qms: "🏅", admin: "🔐" };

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
    }
    for (const [name, spec] of items) {
      g.innerHTML += `<button class="nav-item" data-route="m/${name}"><span class="nav-ico">${spec.icon || "•"}</span>${esc(spec.label)}</button>`;
    }
    if (mod === "finance") {
      g.innerHTML += `<button class="nav-item" data-route="m/finance_view"><span class="nav-ico">📊</span>Plan & simulations</button>`;
    }
    nav.appendChild(g);
  }
  $$(".nav-item", nav).forEach((b) => (b.onclick = () => { location.hash = "#/" + b.dataset.route; }));
}

async function boot() {
  state.me = await api("/me").then((r) => { state.me = { ...state.me, ...r.user, permissions: r.permissions, settings: r.settings }; return state.me; });
  state.models = await api("/models");
  $("#side-version").textContent = `v${(await api("/health").catch(() => ({ version: "8.0" }))).version || ""}`;
  $("#topbar-user").textContent = `${state.me.nom || state.me.username} · ${state.me.role}`;
  buildNav();
  showMain();
  route();
}

window.addEventListener("hashchange", route);

async function route() {
  if (!state.me) return;
  $$(".nav-item").forEach((b) => b.classList.toggle("active", b.dataset.route === location.hash.replace(/^#\//, "")));
  const h = location.hash.replace(/^#\//, "");
  const c = $("#content");
  c.innerHTML = `<div class="card">Chargement…</div>`;
  try {
    if (!h || h === "dashboard") await renderDashboard(c);
    else if (h === "m/finance_view") await renderFinance(c);
    else if (h.startsWith("m/")) await renderModel(c, h.slice(2));
    else c.innerHTML = `<div class="card">Vue inconnue</div>`;
  } catch (e) { c.innerHTML = `<div class="card"><p class="error">${esc(e.message)}</p></div>`; }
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
  $("#dash-backup").onclick = async () => {
    try { const r = await api("/admin/backup", { method: "POST" }); toast("Sauvegarde : " + r.path, "ok"); }
    catch (e) { toast(e.message, "err"); }
  };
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
  const q = c._q || "";
  const data = await api(`/${model}?q=${encodeURIComponent(q)}`);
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
    </table></div>`;

  $("#m-export").onclick = () => downloadCsv(model);
  if ($("#m-new")) $("#m-new").onclick = () => formModal(model, null);
  $("#m-search").oninput = debounce((e) => { c._q = e.target.value; route(); }, 400);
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
  $("#modal").classList.remove("hidden");
}
function closeModal() { $("#modal").classList.add("hidden"); }
$("#modal-close").onclick = closeModal;
$("#modal").addEventListener("click", (e) => { if (e.target === $("#modal")) closeModal(); });

async function formModal(model, id) {
  const spec = state.models[model];
  const item = id ? await api(`/${model}/${id}`) : {};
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
    <td><button type="button" class="btn btn-ghost btn-sm" onclick="this.closest('tr').remove()">✕</button></td>
  </tr>`;
}

/* ================= PALETTE Ctrl+K (inspiration Twenty) ================= */
$("#btn-palette").onclick = () => openPalette();
document.addEventListener("keydown", (e) => {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); openPalette(); }
  if (e.key === "Escape") { $("#palette").classList.add("hidden"); closeModal(); }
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
  const entries = [["dashboard", "Command Center", "⚡", "Vue"]];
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
      ${kpis ? `<div class="card full"><h3>🎯 Tableau de bord de gestion ${kpis.annee} — indicateurs & formules (traçabilité ISO)</h3>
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
      <div class="card"><h3>💧 Cash-flow prévisionnel 12 mois (CA +2 %/mois)</h3>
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

# -*- coding: utf-8 -*-
"""API ISSINDUST-SPI v7 NEXUS : authentification, CRUD générique, moteurs, exports."""
from __future__ import annotations

import csv
import io
import os
import sqlite3
from datetime import date, datetime

from fastapi import APIRouter, HTTPException, Request, Response

from .config import Config
from .db import DB
from .engines import (MoteurABC, MoteurBATNA, MoteurBreakeven, MoteurCashflow,
                      MoteurEquipement, MoteurFinancier, MoteurKPI, MoteurPortfolio,
                      MoteurSensibilite, MoteurVerre, run_monte_carlo)
from .models import MODELS
from .security import Security, guard

router = APIRouter(prefix="/api")

MODULE_OF = {name: spec["module"] for name, spec in MODELS.items()}


# ---------- helpers ----------

def current_user(db: DB, request: Request) -> dict | None:
    token = request.cookies.get("issindust_session")
    if not token:
        return None
    rows = db.rows("SELECT s.username, s.expires_at, u.role, u.nom, u.must_change_pwd FROM sessions s JOIN utilisateurs u ON u.username=s.username WHERE s.token=? AND u.actif=1", (token,))
    if not rows:
        return None
    sess = rows[0]
    try:
        exp = datetime.fromisoformat(sess["expires_at"])
        if exp < datetime.utcnow():
            db.execute("DELETE FROM sessions WHERE token=?", (token,))
            return None
    except ValueError:
        return None
    return {"username": sess["username"], "role": sess["role"], "nom": sess["nom"],
            "must_change_pwd": bool(sess["must_change_pwd"])}


def require(db: DB, request: Request, module: str | None = None, perm: str = "can_view",
            allow_locked: bool = False) -> dict:
    user = current_user(db, request)
    if not user:
        raise HTTPException(401, "Non authentifié")
    if user["must_change_pwd"] and not allow_locked:
        raise HTTPException(403, "Changement de mot de passe requis avant toute autre action")
    if module is None or user["role"] == "ADMIN":
        return user
    rows = db.rows("SELECT can_view, can_create, can_edit, can_delete FROM user_permissions WHERE username=? AND module=?", (user["username"], module))
    if not rows or not rows[0][perm]:
        raise HTTPException(403, f"Accès refusé au module {module}")
    return user


def sanitize(model: str, data: dict) -> dict:
    fields = MODELS[model]["fields"]
    out = {}
    for name, spec in fields.items():
        if name not in data or spec["type"] == "password":
            continue
        val = data[name]
        if spec["type"] == "number" and val not in (None, ""):
            val = float(val)
        out[name] = val
    return out


# ---------- auth ----------

@router.post("/auth/login")
def login(payload: dict, response: Response, request: Request):
    db: DB = request.app.state.db
    username = (payload.get("username") or "").strip()
    password = payload.get("password") or ""
    remaining = guard.is_locked(username)
    if remaining:
        db.log(username or "?", "LOGIN_VERROUILLE", details=f"{remaining}s restantes")
        raise HTTPException(429, f"Compte temporairement verrouillé. Réessayez dans {remaining // 60 + 1} min.")
    rows = db.rows("SELECT username, password_hash, role, nom, must_change_pwd FROM utilisateurs WHERE username=? AND actif=1", (username,))
    if not rows or not Security.verify_password(password, rows[0]["password_hash"]):
        guard.record_failure(username)
        db.log(username or "?", "LOGIN_ECHEC")
        raise HTTPException(401, "Identifiants invalides")  # message unique : pas d'énumération de comptes
    guard.reset(username)
    u = rows[0]
    token = Security.new_session_token()
    expires = (datetime.utcnow().replace(microsecond=0).__str__())
    from datetime import timedelta
    expires = (datetime.utcnow() + timedelta(hours=Config.SESSION_TTL_HOURS)).isoformat()
    db.execute("INSERT INTO sessions (token, username, expires_at) VALUES (?,?,?)", (token, u["username"], expires))
    db.log(u["username"], "LOGIN_OK")
    response.set_cookie("issindust_session", token, httponly=True, samesite="lax")
    return {"username": u["username"], "role": u["role"], "nom": u["nom"], "must_change_pwd": bool(u["must_change_pwd"])}


@router.post("/auth/logout")
def logout(request: Request, response: Response):
    db: DB = request.app.state.db
    token = request.cookies.get("issindust_session")
    if token:
        db.execute("DELETE FROM sessions WHERE token=?", (token,))
    response.delete_cookie("issindust_session")
    return {"ok": True}


@router.get("/me")
def me(request: Request):
    db: DB = request.app.state.db
    user = require(db, request, allow_locked=True)
    perms = db.rows("SELECT module, can_view, can_create, can_edit, can_delete FROM user_permissions WHERE username=?", (user["username"],))
    settings = {r["key"]: r["value"] for r in db.rows("SELECT key, value FROM settings")}
    return {"user": user, "permissions": perms, "settings": settings, "version": Config.VERSION, "codename": Config.CODENAME}


@router.post("/auth/change-password")
def change_password(payload: dict, request: Request):
    db: DB = request.app.state.db
    user = require(db, request, allow_locked=True)
    new = payload.get("new_password") or ""
    err = Security.policy_error(new, user["username"])
    if err:
        raise HTTPException(400, err)
    rows = db.rows("SELECT password_hash FROM utilisateurs WHERE username=?", (user["username"],))
    if not Security.verify_password(payload.get("old_password") or "", rows[0]["password_hash"]):
        raise HTTPException(403, "Ancien mot de passe incorrect")
    db.execute("UPDATE utilisateurs SET password_hash=?, must_change_pwd=0 WHERE username=?",
               (Security.hash_password(new), user["username"]))
    db.log(user["username"], "CHANGE_PWD")
    return {"ok": True}


# ---------- registry ----------

@router.get("/models")
def models(request: Request):
    db: DB = request.app.state.db
    require(db, request)
    return MODELS


# ---------- finance ----------

@router.get("/finance/plan")
def finance_plan(request: Request):
    db: DB = request.app.state.db
    require(db, request, "finance")
    return {"plan": db.rows("SELECT * FROM plan_financier ORDER BY annee"),
            "journal": db.rows("SELECT * FROM journal_entries ORDER BY id DESC LIMIT 50")}


@router.get("/finance/kpis")
def finance_kpis(request: Request):
    """Tableau de bord de gestion (ratios standard, formules exposées pour audit ISO)."""
    db: DB = request.app.state.db
    require(db, request, "finance")
    ca = db.scalar("SELECT COALESCE(SUM(montant_ht),0) FROM factures WHERE statut NOT IN ('ANNULÉE','BROUILLON')") or 0
    encaisse = db.scalar("SELECT COALESCE(SUM(montant_paye),0) FROM factures") or 0
    creances = max(0.0, float(ca) - float(encaisse))
    dettes = db.scalar("SELECT COALESCE(SUM(solde_restant),0) FROM fournisseurs WHERE solde_restant>0") or 0
    valeur_stock = db.scalar("SELECT COALESCE(SUM(stock_actuel*prix_achat),0) FROM articles WHERE actif=1") or 0
    nb_articles = db.scalar("SELECT COUNT(*) FROM articles WHERE actif=1") or 0
    articles_ok = db.scalar("SELECT COUNT(*) FROM articles WHERE actif=1 AND (stock_min<=0 OR stock_actuel>stock_min)") or 0
    nc = db.scalar("SELECT COUNT(*) FROM quality_controls") or 0
    nc_ko = db.scalar("SELECT COUNT(*) FROM quality_controls WHERE resultat='NON_CONFORME'") or 0
    annee = date.today().year
    plan = db.rows("SELECT ca_ht, resultat_net FROM plan_financier WHERE annee=?", (annee,))
    ca_cible = float(plan[0]["ca_ht"]) if plan else 0.0
    kpis = [
        {"kpi": "CA facturé (HT)", "valeur": round(ca, 2), "unite": "DA", "cible": ca_cible,
         "formule": "Σ montant_ht factures (hors ANNULÉE/BROUILLON)"},
        {"kpi": "Taux de recouvrement", "valeur": MoteurKPI.taux_recouvrement(encaisse, ca), "unite": "%",
         "cible": 90.0, "formule": "Encaissé / CA facturé × 100"},
        {"kpi": "DSO (délai clients)", "valeur": MoteurKPI.dso(creances, ca), "unite": "jours",
         "cible": 45.0, "formule": "Créances / CA × 365"},
        {"kpi": "Créances clients", "valeur": round(creances, 2), "unite": "DA", "cible": 0.0,
         "formule": "CA facturé - Encaissé (≥ 0)"},
        {"kpi": "Dettes fournisseurs", "valeur": round(dettes, 2), "unite": "DA", "cible": None,
         "formule": "Σ solde_restant fournisseurs"},
        {"kpi": "BFR (approx.)", "valeur": MoteurKPI.bfr(creances, valeur_stock, dettes), "unite": "DA",
         "cible": None, "formule": "Créances + Stocks - Dettes fournisseurs"},
        {"kpi": "Valeur du stock", "valeur": round(valeur_stock, 2), "unite": "DA", "cible": None,
         "formule": "Σ stock_actuel × prix_achat (articles actifs)"},
        {"kpi": "Taux de service stock", "valeur": round(articles_ok / nb_articles * 100, 1) if nb_articles else None,
         "unite": "%", "cible": 95.0, "formule": "Articles au-dessus du minimum / articles actifs × 100"},
        {"kpi": "Taux de non-conformité", "valeur": round(nc_ko / nc * 100, 1) if nc else None,
         "unite": "%", "cible": 2.0, "formule": "CQ NON_CONFORME / contrôles × 100"},
    ]
    return {"annee": annee, "kpis": kpis}


@router.get("/finance/breakeven")
def finance_breakeven(request: Request, charges_fixes: float = 0, ca: float = 0, couts_variables: float = 0):
    """Seuil de rentabilité : CA* = CF / TMSVC. Valeurs par défaut = dernière année du plan."""
    db: DB = request.app.state.db
    require(db, request, "finance")
    if charges_fixes <= 0 or ca <= 0:
        row = db.rows("SELECT * FROM plan_financier ORDER BY annee DESC LIMIT 1")
        if not row:
            raise HTTPException(400, "Fournissez charges_fixes, ca et couts_variables (aucun plan financier disponible)")
        ebitda = float(row[0]["ebitda"] or 0)
        ca = ca or float(row[0]["ca_ht"] or 0)
        charges_fixes = charges_fixes or max(0.0, -ebitda) + (ebitda if ebitda > 0 else 0)
        charges_fixes = charges_fixes or 799000  # BEP annuel du plan (799 000 DA/an)
        couts_variables = couts_variables or round(ca * (1 - float(row[0]["marge_brute_pct"] or 72) / 100), 2)
    try:
        return MoteurBreakeven.seuil(charges_fixes, ca, couts_variables)
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.post("/finance/tornado")
def finance_tornado(payload: dict, request: Request):
    """Analyse de sensibilité (Tornado) : facteurs classés par impact sur le résultat."""
    db: DB = request.app.state.db
    require(db, request, "finance")
    ca = payload.get("ca")
    if ca is not None:
        ca = float(ca)
        if ca <= 0:
            raise HTTPException(400, "Le CA doit être strictement positif.")
    if not ca:
        row = db.rows("SELECT ca_ht FROM plan_financier ORDER BY annee LIMIT 1")
        ca = float(row[0]["ca_ht"]) if row else 0
    try:
        facteurs = MoteurSensibilite.tornado(ca, payload.get("taux_marge_pct", 25),
                                             payload.get("charges_fixes", 60000 * 12),
                                             payload.get("variations"))
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"ca": ca, "resultat_base": round(ca * payload.get("taux_marge_pct", 25) / 100 - payload.get("charges_fixes", 720000), 2),
            "facteurs": facteurs}


# ---------- dashboard ----------

@router.get("/dashboard/summary")
def dashboard(request: Request):
    db: DB = request.app.state.db
    user = require(db, request, "dashboard")
    ca = db.scalar("SELECT COALESCE(SUM(montant_ttc),0) FROM factures WHERE statut NOT IN ('ANNULÉE','BROUILLON')") or 0
    enc = db.scalar("SELECT COALESCE(SUM(montant_paye),0) FROM factures") or 0
    dettes = db.scalar("SELECT COALESCE(SUM(solde_restant),0) FROM fournisseurs WHERE solde_restant>0") or 0
    stocks_crit = db.scalar("SELECT COUNT(*) FROM articles WHERE actif=1 AND stock_min>0 AND stock_actuel<=stock_min") or 0
    risques_crit = db.scalar("SELECT COUNT(*) FROM risques WHERE score>=15 AND statut!='Clos'") or 0
    impayes = db.scalar("SELECT COUNT(*) FROM factures WHERE statut IN ('ÉMISE','PARTIELLEMENT_PAYÉE','EN_RETARD')") or 0
    of_ouverts = db.scalar("SELECT COUNT(*) FROM ordres_fabrication WHERE statut IN ('BROUILLON','LANCÉ','EN_COURS')") or 0
    nc_ouvertes = db.scalar("SELECT COUNT(*) FROM quality_controls WHERE resultat='NON_CONFORME'") or 0
    capa = db.rows("SELECT atelier, cap_nominale, hara_hachi_bu, unite FROM capacites_ateliers ORDER BY atelier")
    projets = db.rows("SELECT titre, date_debut, date_fin, progress_pct, statut FROM project_milestones ORDER BY date_debut")
    recent = db.rows("SELECT ts, user, action, entity, entity_id FROM logs ORDER BY id DESC LIMIT 12")
    j = db.rows("SELECT action, COUNT(*) n FROM logs WHERE ts >= date('now','-7 days') GROUP BY action ORDER BY n DESC LIMIT 6")
    return {"ca_facture": ca, "encaisse": enc, "creances": round(ca - enc, 2), "dettes_fournisseurs": dettes,
            "stocks_critiques": stocks_crit, "risques_critiques": risques_crit, "factures_impayees": impayes,
            "of_ouverts": of_ouverts, "non_conformites": nc_ouvertes, "capacites": capa,
            "jalons": projets, "activite_recente": recent, "activite_7j": j}


# ---------- moteurs / calculs ----------

@router.post("/compute/cutting")
def compute_cutting(payload: dict, request: Request):
    db: DB = request.app.state.db
    require(db, request, "production")
    return MoteurVerre.plan_stats(payload["largeur_feuille_mm"], payload["hauteur_feuille_mm"],
                                  payload["pieces"], payload.get("cout_m2", 0), payload.get("marge_pct", 35))


@router.post("/compute/equipment-score")
def compute_equipment_score(payload: dict, request: Request):
    db: DB = request.app.state.db
    require(db, request, "equipements")
    return MoteurEquipement.score_offres(payload.get("offres", []))


@router.post("/compute/batna")
def compute_batna(payload: dict, request: Request):
    db: DB = request.app.state.db
    require(db, request, "achats")
    s = MoteurBATNA.score(**{k: payload.get(k, 3) for k in MoteurBATNA.WEIGHTS})
    return {"score": s, "decision": MoteurBATNA.decision(s)}


@router.post("/compute/portfolio")
def compute_portfolio(payload: dict, request: Request):
    db: DB = request.app.state.db
    require(db, request, "finance")
    weights = MoteurPortfolio.optimiser(payload.get("fournisseurs", []))
    return [{"fournisseur": f.get("nom", f"F{i+1}"), "poids": round(w, 4)} for i, (f, w) in enumerate(zip(payload.get("fournisseurs", []), weights))]


@router.post("/compute/abc")
def compute_abc(request: Request):
    db: DB = request.app.state.db
    require(db, request, "stocks")
    rows = db.rows("SELECT id, stock_actuel, prix_achat FROM articles WHERE actif=1")
    classes = MoteurABC.classifier([(r["id"], float(r["stock_actuel"] or 0) * float(r["prix_achat"] or 0)) for r in rows])
    return {"classes": classes, "detail": [{"id": r["id"], "classe": classes.get(r["id"])} for r in rows]}


@router.post("/compute/montecarlo")
def compute_montecarlo(payload: dict, request: Request):
    db: DB = request.app.state.db
    require(db, request, "finance")
    try:
        res = run_monte_carlo(payload.get("ca_base", 0), payload.get("marge_pct", 25),
                              payload.get("resultat_net_base", 0), payload.get("iterations", 2000))
    except ValueError as e:
        raise HTTPException(400, str(e))
    if res is None:
        return {"disponible": False, "message": "numpy non installé (pip install numpy)"}
    import numpy as np
    return {"disponible": True, "p10": round(float(np.percentile(res, 10)), 2),
            "p50": round(float(np.percentile(res, 50)), 2), "p90": round(float(np.percentile(res, 90)), 2),
            "moyenne": round(float(res.mean()), 2)}


@router.get("/compute/cashflow")
def compute_cashflow(request: Request, ca_mensuel: float = 400000, marge_pct: float = 25, charges_fixes: float = 60000):
    db: DB = request.app.state.db
    require(db, request, "finance")
    return MoteurCashflow.previsionnel_12_mois(ca_mensuel, marge_pct, charges_fixes)


# ---------- exports ----------

@router.get("/exports/{model}.csv")
def export_csv(model: str, request: Request):
    db: DB = request.app.state.db
    if model not in MODELS:
        raise HTTPException(404, "Modèle inconnu")
    require(db, request, MODELS[model]["module"], "can_view")
    rows = db.rows(f"SELECT * FROM {model}")
    if not rows:
        raise HTTPException(404, "Aucune donnée")
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=list(rows[0].keys()))
    w.writeheader()
    w.writerows(rows)
    out = os.path.join(Config.PATHS.export_dir, f"{model}_{date.today().isoformat()}.csv")
    with open(out, "w", newline="", encoding="utf-8-sig") as f:
        f.write(buf.getvalue())
    db.log(current_user(db, request)["username"], "EXPORT", model)
    return Response(content=buf.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f"attachment; filename={model}.csv"})


# ---------- administration ----------

@router.post("/admin/backup")
def admin_backup(request: Request):
    db: DB = request.app.state.db
    require(db, request, "admin", "can_edit")
    return {"path": db.backup()}


@router.get("/admin/audit-verify")
def admin_audit_verify(request: Request):
    """Vérifie la chaîne de hachage du journal d'audit (preuve d'intégrité, pattern
    « evidence-first » — cf. SECURITY.md)."""
    db: DB = request.app.state.db
    require(db, request, "admin", "can_edit")
    return db.verify_audit_chain()


@router.get("/admin/permissions/{username}")
def get_permissions(username: str, request: Request):
    db: DB = request.app.state.db
    require(db, request, "admin")
    return db.rows("SELECT module, can_view, can_create, can_edit, can_delete FROM user_permissions WHERE username=?", (username,))


@router.post("/admin/permissions/{username}")
def set_permissions(username: str, payload: dict, request: Request):
    db: DB = request.app.state.db
    user = require(db, request, "admin", "can_edit")
    from .config import Config as C
    perms = payload.get("permissions", {})
    for module, p in perms.items():
        if module not in C.MODULES:
            continue
        db.execute("INSERT INTO user_permissions (username, module, can_view, can_create, can_edit, can_delete) VALUES (?,?,?,?,?,?) "
                   "ON CONFLICT(username, module) DO UPDATE SET can_view=excluded.can_view, can_create=excluded.can_create, can_edit=excluded.can_edit, can_delete=excluded.can_delete",
                   (username, module, int(p.get("can_view", 1)), int(p.get("can_create", 0)), int(p.get("can_edit", 0)), int(p.get("can_delete", 0))))
    db.log(user["username"], "PERMISSIONS", "utilisateurs", username)
    return {"ok": True}


@router.post("/admin/settings")
def set_settings(payload: dict, request: Request):
    db: DB = request.app.state.db
    user = require(db, request, "admin", "can_edit")
    for k, v in payload.items():
        db.execute("INSERT INTO settings (key, value) VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (k, str(v)))
    db.log(user["username"], "SETTINGS", details=str(list(payload.keys())))
    return {"ok": True}


@router.post("/admin/import-legacy")
def import_legacy(request: Request):
    db: DB = request.app.state.db
    user = require(db, request, "admin", "can_edit")
    src = Config.PATHS.legacy_db_path
    if not os.path.exists(src):
        raise HTTPException(404, f"Base v6.5.2 introuvable: {src}")
    conn = sqlite3.connect(src)
    conn.row_factory = sqlite3.Row
    imported = {}
    try:
        for table, cols_map in {
            "clients": {"raison_sociale": "raison_sociale", "type_client": "type_client", "contact": "contact",
                        "telephone": "telephone", "email": "email", "adresse": "adresse", "ville": "ville",
                        "nif": "nif", "nrc": "nrc", "conditions_paiement": "conditions_paiement"},
            "fournisseurs": {"nom": "nom_fournisseur", "types_produits": "types_produits", "contact_service": "contact_service",
                             "email_service": "email_service", "adresse": "adresse", "pays": "pays", "nif": "nif",
                             "nrc": "nrc", "statut_paiement": "statut_paiement", "montant_total": "montant_total",
                             "montant_paye": "montant_paye", "solde_restant": "solde_restant"},
            "articles": {"designation": "designation", "categorie": "categorie", "unite": "unite",
                         "prix_achat": "prix_achat", "prix_vente": "prix_vente", "stock_actuel": "stock_actuel",
                         "stock_min": "stock_min", "emplacement": "emplacement"},
            "factures": {"client_id": "client_id", "date_facture": "date_facture", "statut": "statut",
                         "montant_ht": "montant_ht", "montant_tva": "montant_tva", "montant_ttc": "montant_ttc",
                         "montant_paye": "montant_paye", "mode_paiement": "mode_paiement"},
        }.items():
            try:
                src_rows = conn.execute(f"SELECT * FROM {table}").fetchall()
            except sqlite3.OperationalError:
                continue
            n = 0
            for r in src_rows:
                if db.scalar(f"SELECT COUNT(*) FROM {table} WHERE id=?", (r["id"],)):
                    continue
                values = {dst: r[orig] for dst, orig in cols_map.items() if orig in r.keys()}
                if not values:
                    continue
                cols = list(values.keys())
                db.execute(f"INSERT INTO {table} (id, {', '.join(cols)}) VALUES (?{', ?' * len(cols)})",
                           (r["id"], *values.values()))
                n += 1
            imported[table] = n
        db.log(user["username"], "IMPORT_LEGACY", details=str(imported))
    finally:
        conn.close()
    return {"imported": imported, "source": src}
# ---------- generic CRUD ----------

@router.get("/{model}")
def list_model(model: str, request: Request, q: str = "", limit: int = 200, offset: int = 0, order_by: str = "id"):
    db: DB = request.app.state.db
    if model not in MODELS:
        raise HTTPException(404, f"Modèle inconnu: {model}")
    require(db, request, MODELS[model]["module"], "can_view")
    where, params = "1=1", []
    if q:
        title = MODELS[model].get("title_field", "id")
        where = f"{title} LIKE ? OR id LIKE ?"
        params = [f"%{q}%", f"%{q}%"]
    if order_by not in MODELS[model]["fields"] and order_by != "id":
        order_by = "id"
    rows = db.rows(f"SELECT * FROM {model} WHERE {where} ORDER BY {order_by} DESC LIMIT ? OFFSET ?", (*params, limit, offset))
    total = db.scalar(f"SELECT COUNT(*) FROM {model} WHERE {where}", tuple(params))
    return {"items": rows, "total": total}


@router.get("/{model}/{item_id}")
def get_item(model: str, item_id: str, request: Request):
    db: DB = request.app.state.db
    if model not in MODELS:
        raise HTTPException(404, "Modèle inconnu")
    require(db, request, MODELS[model]["module"], "can_view")
    rows = db.rows(f"SELECT * FROM {model} WHERE id=?", (item_id,))
    if not rows:
        raise HTTPException(404, "Introuvable")
    item = rows[0]
    lines_spec = MODELS[model].get("lines")
    item["lines"] = db.rows(f"SELECT * FROM {lines_spec['table']} WHERE {lines_spec['fk']}=?", (item_id,)) if lines_spec else []
    return item


def _after_write(db: DB, model: str, item_id: str, data: dict, user: dict) -> None:
    if model == "mouvements_stock":
        sign = {"ENTRÉE": +1, "RETOUR": +1, "AJUSTEMENT+": +1, "SORTIE": -1, "AJUSTEMENT-": -1}.get(data.get("type_mouvement"), 0)
        if sign and "quantite" in data:
            db.execute("UPDATE articles SET stock_actuel = COALESCE(stock_actuel,0) + ? WHERE id=?",
                       (sign * float(data["quantite"]), data.get("article_id")))
    if model == "factures":
        statut = data.get("statut")
        if statut in ("ÉMISE", "PARTIELLEMENT_PAYÉE", "PAYÉE", "EN_RETARD"):
            has = db.scalar("SELECT COUNT(*) FROM journal_entries WHERE ref_type='facture' AND ref_id=?", (item_id,))
            if not has:
                # v8 : les montants viennent TOUJOURS de la base (le payload peut ne
                # contenir que le statut) — corrige les écritures à 0 DA de v7.
                fr = db.rows("SELECT client_id, montant_ht, montant_tva, montant_ttc FROM factures WHERE id=?", (item_id,))
                if fr:
                    montant_ht, montant_tva, montant_ttc = float(fr[0]["montant_ht"] or 0), float(fr[0]["montant_tva"] or 0), float(fr[0]["montant_ttc"] or 0)
                else:
                    montant_ht, montant_tva, montant_ttc = float(data.get("montant_ht", 0)), float(data.get("montant_tva", 0)), float(data.get("montant_ttc", 0))
                client = db.rows("SELECT raison_sociale FROM clients WHERE id=?", ((fr[0]["client_id"] if fr else data.get("client_id")),))
                lib = f"Facture {item_id} - {client[0]['raison_sociale'] if client else '?'}"
                for compte, debit, credit in (("411", montant_ttc, 0), ("44571", 0, montant_tva), ("70x", 0, montant_ht)):
                    db.execute("INSERT INTO journal_entries (compte, libelle, debit, credit, ref_type, ref_id, user) VALUES (?,?,?,?,?,?,?)",
                               (compte, lib, debit, credit, "facture", item_id, user["username"]))
    if model == "risques":
        p, i = float(data.get("probabilite", 3)), float(data.get("impact", 3))
        db.execute("UPDATE risques SET score=? WHERE id=?", (p * i, item_id))


@router.post("/{model}")
def create_item(model: str, payload: dict, request: Request):
    db: DB = request.app.state.db
    if model not in MODELS:
        raise HTTPException(404, "Modèle inconnu")
    spec = MODELS[model]
    user = require(db, request, spec["module"], "can_create")
    if spec.get("read_only"):
        raise HTTPException(403, "Modèle en lecture seule")
    data = sanitize(model, payload)
    missing = [f for f, s in spec["fields"].items() if s["required"] and not data.get(f)]
    if missing:
        raise HTTPException(400, f"Champs obligatoires manquants: {', '.join(missing)}")
    if model == "utilisateurs":
        pwd = payload.get("password") or ""
        err = Security.policy_error(pwd, str(data.get("username") or ""))
        if err:
            raise HTTPException(400, err)
        data["password_hash"] = Security.hash_password(pwd)
    if model == "utilisateurs":
        cols = list(data.keys())
        db.execute(f"INSERT INTO {model} ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})", tuple(data.values()))
        item_id = db.scalar("SELECT last_insert_rowid()")
    else:
        item_id = payload.get("id") or db.next_num(spec["naming"], model)
        cols = list(data.keys())
        db.execute(f"INSERT INTO {model} (id, {', '.join(cols)}) VALUES (?{', ?' * len(cols)})", (item_id, *data.values()))
    db.log(user["username"], "CREATE", model, str(item_id))
    _after_write(db, model, str(item_id), data, user)
    return {"id": item_id}


@router.patch("/{model}/{item_id}")
def update_item(model: str, item_id: str, payload: dict, request: Request):
    db: DB = request.app.state.db
    if model == "utilisateurs" and str(item_id).isdigit():
        item_id = int(item_id)
    if model not in MODELS:
        raise HTTPException(404, "Modèle inconnu")
    spec = MODELS[model]
    user = require(db, request, spec["module"], "can_edit")
    if spec.get("read_only"):
        raise HTTPException(403, "Modèle en lecture seule")
    data = sanitize(model, payload)
    if model == "utilisateurs":
        if payload.get("password"):
            err = Security.policy_error(payload["password"])
            if err:
                raise HTTPException(400, err)
            data["password_hash"] = Security.hash_password(payload["password"])
        data.pop("id", None)
    if not data:
        raise HTTPException(400, "Aucune donnée à mettre à jour")
    sets = ", ".join(f"{k}=?" for k in data)
    db.execute(f"UPDATE {model} SET {sets}, updated_at=CURRENT_TIMESTAMP WHERE id=?", (*data.values(), item_id))
    db.log(user["username"], "UPDATE", model, item_id, str(list(data.keys())))
    _after_write(db, model, item_id, data, user)
    return {"id": item_id, "updated": list(data.keys())}


@router.delete("/{model}/{item_id}")
def delete_item(model: str, item_id: str, request: Request):
    db: DB = request.app.state.db
    if model == "utilisateurs" and str(item_id).isdigit():
        item_id = int(item_id)
    if model not in MODELS:
        raise HTTPException(404, "Modèle inconnu")
    spec = MODELS[model]
    user = require(db, request, spec["module"], "can_delete")
    if spec.get("read_only"):
        raise HTTPException(403, "Modèle en lecture seule")
    lines = spec.get("lines")
    if lines:
        db.execute(f"DELETE FROM {lines['table']} WHERE {lines['fk']}=?", (item_id,))
    db.execute(f"DELETE FROM {model} WHERE id=?", (item_id,))
    db.log(user["username"], "DELETE", model, item_id)
    return {"ok": True}


# ---------- lignes de documents ----------

@router.post("/{model}/{item_id}/lines")
def set_lines(model: str, item_id: str, payload: dict, request: Request):
    db: DB = request.app.state.db
    if model not in MODELS or not MODELS[model].get("lines"):
        raise HTTPException(404, "Modèle sans lignes")
    user = require(db, request, MODELS[model]["module"], "can_edit")
    lines = payload.get("lines") or []
    lines_spec = MODELS[model]["lines"]
    fk = lines_spec["fk"]
    db.execute(f"DELETE FROM {lines_spec['table']} WHERE {fk}=?", (item_id,))
    totals = MoteurFinancier.totaux_document(lines)
    for l in lines:
        db.execute(
            f"INSERT INTO {lines_spec['table']} ({fk}, designation, quantite, prix_unitaire, remise_pct, tva_taux, total_ht) VALUES (?,?,?,?,?,?,?)",
            (item_id, l.get("designation", ""), float(l.get("quantite", 0) or 0), float(l.get("prix_unitaire", 0) or 0),
             float(l.get("remise_pct", 0) or 0), float(l.get("tva_taux", 0.19) or 0),
             MoteurFinancier.ligne_ht(l.get("quantite", 0), l.get("prix_unitaire", 0), l.get("remise_pct", 0))))
    db.execute(f"UPDATE {model} SET montant_ht=?, montant_tva=?, montant_ttc=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
               (totals["montant_ht"], totals["montant_tva"], totals["montant_ttc"], item_id))
    db.log(user["username"], "LINES", model, item_id, f"{len(lines)} lignes")
    return totals



# -*- coding: utf-8 -*-
"""API ISSINDUST-SPI v7 NEXUS : authentification, CRUD générique, moteurs, exports."""
from __future__ import annotations

import csv
import io
import math
import os
import sqlite3
from datetime import date, datetime

from fastapi import APIRouter, HTTPException, Request, Response

from .config import Config
from .db import DB
from .engines import (MoteurABC, MoteurAsset, MoteurBATNA, MoteurBreakeven, MoteurCarbone,
                      MoteurCashflow, MoteurEquipement, MoteurFinancier, MoteurKPI,
                      MoteurOEE, MoteurPortfolio, MoteurSensibilite, MoteurTakt, MoteurVerre,
                      run_monte_carlo)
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
    """Whitelist des champs du registre + typage stricte (v9.1 : rejet explicite 400 des
    valeurs non numériques, non finies (nan/inf) et des dates invalides — tests stress)."""
    fields = MODELS[model]["fields"]
    out = {}
    for name, spec in fields.items():
        if name not in data or spec["type"] == "password":
            continue
        val = data[name]
        if spec["type"] == "number" and val not in (None, ""):
            try:
                val = float(val)
            except (TypeError, ValueError):
                raise HTTPException(400, f"Valeur numérique invalide pour « {name} » : {val!r}")
            if not math.isfinite(val):
                raise HTTPException(400, f"Valeur non finie (nan/infini) interdite pour « {name} »")
        if spec["type"] == "date" and val not in (None, ""):
            try:
                datetime.fromisoformat(str(val))
            except ValueError:
                raise HTTPException(400, f"Date invalide pour « {name} » (format attendu AAAA-MM-JJ) : {val!r}")
        out[name] = val
    return out


def _jours_fenetre(jours: int) -> int:
    """Fenêtre d'analyse bornée : 1..3650 jours (rejet des valeurs non exploitables)."""
    j = int(jours or 0)
    if j < 1 or j > 3650:
        raise HTTPException(400, "Paramètre « jours » invalide : fournir une valeur entre 1 et 3650.")
    return j


def _oee_garde(db: DB, model: str, item_id, data: dict) -> None:
    """v9.1 : validation métier des relevés OEE À L'ÉCRITURE (create/update).
    Auparavant, un relevé incohérent (arrêts > temps ouvert, pièces négatives) était
    accepté silencieusement avec un OEE NULL — faussant les moyennes d'atelier."""
    if model != "oee_logs":
        return
    keys = ("temps_ouvert_min", "temps_arret_min", "takt_theorique_min", "pieces_bonnes", "pieces_rebut")
    cur = db.rows("SELECT * FROM oee_logs WHERE id=?", (str(item_id),)) if item_id else []
    base = cur[0] if cur else {}
    vals = [data.get(k, base.get(k)) for k in keys]
    if any(v is None or v == "" for v in vals):
        return  # saisie incomplète : le calcul auto sera tenté en _after_write
    try:
        MoteurOEE.from_log(*vals)
    except ValueError as e:
        raise HTTPException(400, f"Relevé OEE refusé : {e}")


def _energy_garde(model: str, data: dict) -> None:
    """v9.1 : relevés d'énergie négatifs refusés à l'écriture (kwh/gaz/m² ≥ 0) —
    une consommation négative fausse l'intensité carbone et le bilan Industrie 5.0."""
    if model != "energy_readings":
        return
    for k in ("kwh", "m2_produits", "gaz_m3"):
        v = data.get(k)
        if v is not None and v != "" and float(v) < 0:
            raise HTTPException(400, f"Relevé d'énergie refusé : « {k} » doit être positif ou nul.")


def _delete_garde(db: DB, model: str, item_id: str) -> None:
    """v9.1 : intégrité comptable & preuve ISO — refus de suppression :
    • d'une facture déjà comptabilisée (utiliser le statut ANNULÉE, traçabilité §8.7) ;
    • d'une contre-mesure rattachée à une non-conformité close (preuve d'action)."""
    if model == "factures":
        n = db.scalar("SELECT COUNT(*) FROM journal_entries WHERE ref_type='facture' AND ref_id=?", (item_id,))
        if n:
            raise HTTPException(409, "Facture comptabilisée : suppression interdite (traçabilité ISO 9001 §8.7). Passez son statut à ANNULÉE.")
    if model == "countermeasures" and item_id:
        rows = db.rows("SELECT ref_origine FROM countermeasures WHERE id=?", (item_id,))
        if rows:
            nc = db.rows("SELECT statut, resultat FROM quality_controls WHERE id=?", (str(rows[0]["ref_origine"]),))
            if nc and nc[0]["statut"] == "CLOS" and nc[0]["resultat"] == "NON_CONFORME":
                raise HTTPException(409, "Contre-mesure rattachée à une non-conformité close : suppression interdite (preuve d'action).")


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
        try:
            ca = float(ca)
        except (TypeError, ValueError):
            raise HTTPException(400, "CA numérique attendu.")
        if ca <= 0:
            raise HTTPException(400, "Le CA doit être strictement positif.")
    if not ca:
        row = db.rows("SELECT ca_ht FROM plan_financier ORDER BY annee LIMIT 1")
        ca = float(row[0]["ca_ht"]) if row else 0
    tm = payload.get("taux_marge_pct")
    tm = 25 if tm is None else tm
    cf = payload.get("charges_fixes")
    cf = 60000 * 12 if cf is None else cf
    try:
        facteurs = MoteurSensibilite.tornado(ca, tm, cf, payload.get("variations"))
    except (ValueError, TypeError) as e:
        raise HTTPException(400, f"Paramètres Tornado invalides : {e}")
    return {"ca": ca, "resultat_base": round(ca * tm / 100 - cf, 2),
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
    andon_rouges = db.scalar("SELECT COUNT(*) FROM andon_signals WHERE niveau='ROUGE' AND COALESCE(statut,'OUVERT') != 'RESOLU'") or 0
    oee_moyen = db.scalar("SELECT AVG(oee_pct) FROM oee_logs WHERE date_releve >= date('now','-30 days')")
    capa = db.rows("SELECT atelier, cap_nominale, hara_hachi_bu, unite FROM capacites_ateliers ORDER BY atelier")
    projets = db.rows("SELECT titre, date_debut, date_fin, progress_pct, statut FROM project_milestones ORDER BY date_debut")
    recent = db.rows("SELECT ts, user, action, entity, entity_id FROM logs ORDER BY id DESC LIMIT 12")
    j = db.rows("SELECT action, COUNT(*) n FROM logs WHERE ts >= date('now','-7 days') GROUP BY action ORDER BY n DESC LIMIT 6")
    return {"ca_facture": ca, "encaisse": enc, "creances": round(ca - enc, 2), "dettes_fournisseurs": dettes,
            "stocks_critiques": stocks_crit, "risques_critiques": risques_crit, "factures_impayees": impayes,
            "of_ouverts": of_ouverts, "non_conformites": nc_ouvertes, "capacites": capa,
            "andon_rouges": andon_rouges,
            "oee_moyen_30j": round(oee_moyen, 1) if oee_moyen is not None else None,
            "jalons": projets, "activite_recente": recent, "activite_7j": j}


# ---------- moteurs / calculs ----------

@router.post("/compute/cutting")
def compute_cutting(payload: dict, request: Request):
    db: DB = request.app.state.db
    require(db, request, "production")
    try:
        return MoteurVerre.plan_stats(payload.get("largeur_feuille_mm", 0), payload.get("hauteur_feuille_mm", 0),
                                      payload.get("pieces") or [], payload.get("cout_m2", 0), payload.get("marge_pct", 35))
    except (ValueError, TypeError, KeyError) as e:
        raise HTTPException(400, f"Plan de découpe invalide : {e}")


@router.post("/compute/equipment-score")
def compute_equipment_score(payload: dict, request: Request):
    db: DB = request.app.state.db
    require(db, request, "equipements")
    return MoteurEquipement.score_offres(payload.get("offres", []))


@router.post("/compute/batna")
def compute_batna(payload: dict, request: Request):
    db: DB = request.app.state.db
    require(db, request, "achats")
    # v9.1 : rejet explicite des valeurs nulles/non numériques/hors échelle (0..5)
    critères = {}
    for k in MoteurBATNA.WEIGHTS:
        v = payload.get(k, 3)
        try:
            v = float(v)
        except (TypeError, ValueError):
            raise HTTPException(400, f"Critère BATNA « {k} » : valeur numérique attendue (échelle 0-5).")
        if not (0 <= v <= 5):
            raise HTTPException(400, f"Critère BATNA « {k} » : {v} hors échelle (0-5).")
        critères[k] = v
    s = MoteurBATNA.score(**critères)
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
    # v9.1 : bornage des itérations (protection mémoire/proc — la machine cible est un HP 340 G1)
    try:
        it = int(payload.get("iterations", 2000) or 2000)
    except (TypeError, ValueError):
        raise HTTPException(400, "« iterations » doit être un entier.")
    if not (100 <= it <= 500_000):
        raise HTTPException(400, "« iterations » doit être compris entre 100 et 500 000.")
    try:
        res = run_monte_carlo(payload.get("ca_base", 0), payload.get("marge_pct", 25),
                              payload.get("resultat_net_base", 0), it)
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


# ---------- MES lean / Industrie 5.0 (v9 TAKT) ----------

@router.get("/mes/andon")
def mes_andon(request: Request):
    """Board Andon : signaux actifs par atelier (pattern lean — le fil rouge de la ligne)."""
    db: DB = request.app.state.db
    require(db, request, "production")
    actifs = db.rows("SELECT * FROM andon_signals WHERE COALESCE(statut,'OUVERT') != 'RESOLU' ORDER BY date_signal DESC, id DESC")
    resolus = db.rows("SELECT COUNT(*) n, AVG(julianday(date_resolution) - julianday(date_signal)) delai_moyen_j FROM andon_signals WHERE statut='RESOLU' AND date_resolution IS NOT NULL")
    par_atelier = {}
    for s in actifs:
        par_atelier.setdefault(s["atelier"], []).append(s)
    comptes = {"ROUGE": 0, "ORANGE": 0, "JAUNE": 0, "VERT": 0}
    for s in actifs:
        comptes[s["niveau"]] = comptes.get(s["niveau"], 0) + 1
    return {"actifs": actifs, "par_atelier": par_atelier, "comptes": comptes,
            "delai_resolution_moyen_j": round(resolus[0]["delai_moyen_j"], 1) if resolus and resolus[0]["delai_moyen_j"] else None}


@router.get("/mes/oee")
def mes_oee(request: Request, jours: int = 30):
    """OEE/TRS par atelier + tendance globale (définition standard Dispo × Perf × Qual)."""
    db: DB = request.app.state.db
    require(db, request, "production")
    jours = _jours_fenetre(jours)
    par_atelier = db.rows(
        "SELECT atelier, COUNT(*) n_releves, AVG(dispo_pct) dispo, AVG(perf_pct) perf, AVG(qual_pct) qual, AVG(oee_pct) oee "
        "FROM oee_logs WHERE date_releve >= date('now', ?) GROUP BY atelier ORDER BY atelier", (f"-{int(jours)} days",))
    tendance = db.rows(
        "SELECT date_releve, AVG(oee_pct) oee FROM oee_logs WHERE date_releve >= date('now', ?) "
        "GROUP BY date_releve ORDER BY date_releve", (f"-{int(jours)} days",))
    motifs = db.rows(
        "SELECT arret_motif, SUM(temps_arret_min) total_min FROM oee_logs WHERE date_releve >= date('now', ?) "
        "AND temps_arret_min > 0 GROUP BY arret_motif ORDER BY total_min DESC", (f"-{int(jours)} days",))
    oee_moyen = round(sum((a["oee"] or 0) for a in par_atelier) / len(par_atelier), 1) if par_atelier else None
    return {"jours": jours, "par_atelier": par_atelier, "tendance": tendance,
            "pertes_par_motif": motifs, "oee_moyen": oee_moyen,
            "cible_world_class": 85.0}


@router.get("/mes/assets")
def mes_assets(request: Request):
    """Santé des équipements : MTBF, MTTR, score (pattern AssetOpsBench — preuve → action)."""
    db: DB = request.app.state.db
    require(db, request, "equipements")
    equipements = db.rows("SELECT id, designation AS nom, etat AS statut FROM equipements")
    out = []
    for e in equipements:
        mnts = db.rows("SELECT type_operation, duree_arret_heures, date_operation FROM maintenances_equipements WHERE equipement_id=? ORDER BY date_operation", (e["id"],))
        correctives = []
        for m in mnts:
            if m["type_operation"] != "CORRECTIVE":
                continue
            # v9.1 : dates invalides/legacy ignorées au lieu de faire planter /mes/assets
            try:
                datetime.fromisoformat(str(m["date_operation"]))
            except (TypeError, ValueError):
                continue
            correctives.append(m)
        nb = len(correctives)
        mttr = round(sum(float(m["duree_arret_heures"] or 0) for m in correctives) / nb, 1) if nb else 0.0
        mtbf = 0.0
        if nb >= 2:
            span = (datetime.fromisoformat(correctives[-1]["date_operation"]) - datetime.fromisoformat(correctives[0]["date_operation"])).days
            mtbf = round(max(span, 0) / (nb - 1), 1)
        sante = MoteurAsset.sante(nb, mtbf, mttr)
        out.append({"equipement_id": e["id"], "nom": e["nom"], "nb_pannes": nb, "mtbf_jours": mtbf or None,
                    "mttr_heures": mttr or None, **sante})
    out.sort(key=lambda x: x["score_sante"])
    return {"equipements": out, "urgents": [e for e in out if e["statut"] == "URGENT"]}


@router.get("/i5/carbon")
def i5_carbon(request: Request, jours: int = 90):
    """Énergie & carbone par atelier (Industrie 5.0 — durabilité). Facteur CO2 paramétrable
    dans Administration → Paramètres (clé facteur_co2_kg_kwh)."""
    db: DB = request.app.state.db
    require(db, request, "i5")
    jours = _jours_fenetre(jours)
    facteur = float(db.scalar("SELECT value FROM settings WHERE key='facteur_co2_kg_kwh'") or 0.5)
    rows = db.rows(
        "SELECT atelier, SUM(kwh) kwh, SUM(m2_produits) m2, SUM(gaz_m3) gaz FROM energy_readings "
        "WHERE date_releve >= date('now', ?) GROUP BY atelier ORDER BY atelier", (f"-{int(jours)} days",))
    out = []
    for r in rows:
        # v9.1 : bornage défensif (des données legacy négatives ne doivent pas faire planter le module)
        kwh = max(0.0, float(r["kwh"] or 0))
        gaz = max(0.0, float(r["gaz"] or 0))
        m2 = max(0.0, float(r["m2"] or 0))
        co2 = MoteurCarbone.emissions(kwh, max(0.0, facteur), gaz)
        intensite = round(co2["co2_total_kg"] / m2, 3) if m2 else None
        out.append({"atelier": r["atelier"], "kwh": round(kwh, 1), "m2": round(m2, 2),
                    **co2, "co2_par_m2_kg": intensite})
    total_co2 = sum(o["co2_total_kg"] for o in out)
    total_m2 = sum(o["m2"] for o in out)
    return {"jours": jours, "facteur_co2_kg_kwh": facteur, "ateliers": out,
            "co2_total_kg": round(total_co2, 1),
            "intensite_globale_kg_m2": round(total_co2 / total_m2, 3) if total_m2 else None,
            "note": "Facteur CO2 = ordre de grandeur par défaut (0,5 kgCO2e/kWh) — à faire valider par le régisseur (Base Carbone ADEME)."}


@router.get("/i5/skills")
def i5_skills(request: Request):
    """Matrice de compétences (Industrie 5.0 — human-centric) : polyvalence et couverture."""
    db: DB = request.app.state.db
    require(db, request, "i5")
    rows = db.rows("SELECT * FROM skills_matrix ORDER BY atelier, operateur, competence")
    operateurs = sorted({r["operateur"] for r in rows})
    polyvalents = sum(1 for o in operateurs if sum(1 for r in rows if r["operateur"] == o and r["niveau"] in ("2_AUTONOME", "3_REFERENT", "4_FORMATEUR")) >= 3)
    besoins = [r for r in rows if r["besoin_formation"]]
    par_niveau = {}
    for r in rows:
        par_niveau[r["niveau"]] = par_niveau.get(r["niveau"], 0) + 1
    return {"matrice": rows, "nb_operateurs": len(operateurs),
            "polyvalents_ge3_competences": polyvalents,
            "taux_polyvalence_pct": round(polyvalents / len(operateurs) * 100, 1) if operateurs else None,
            "besoins_formation": besoins, "repartition_niveaux": par_niveau}


@router.post("/mes/takt")
def mes_takt(payload: dict, request: Request):
    db: DB = request.app.state.db
    require(db, request, "production")
    try:
        return MoteurTakt.takt(payload.get("temps_ouvert_min", 0), payload.get("demande_pieces", 0))
    except ValueError as e:
        raise HTTPException(400, str(e))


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
    # v9.1 : neutralisation de l'injection de formules CSV (OWASPS) — une cellule
    # texte commençant par = + @ ou tab est préfixée d'une apostrophe.
    def _safe_cell(v):
        if isinstance(v, str) and v[:1] in ("=", "+", "@", "\t"):
            return "'" + v
        if isinstance(v, str) and v[:1] == "-" and len(v) > 1 and not v[1].isdigit() and v[1] != ".":
            return "'" + v
        return v
    w.writerows([{k: _safe_cell(v) for k, v in r.items()} for r in rows])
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


def _nc_close_garde(db: DB, model: str, item_id: str, data: dict) -> None:
    """Pattern Andon (PrimeFoldTools) : « pas de terminé sans preuve » — une non-conformité
    ne peut pas être close sans contre-mesure permanente enregistrée."""
    if model != "quality_controls" or data.get("statut") != "CLOS":
        return
    rows = db.rows("SELECT resultat FROM quality_controls WHERE id=?", (item_id,))
    resultat = rows[0]["resultat"] if rows else data.get("resultat")
    if resultat != "NON_CONFORME":
        return
    cm = db.scalar("SELECT COUNT(*) FROM countermeasures WHERE ref_origine=?", (str(item_id),))
    if not cm:
        raise HTTPException(400, "Clôture refusée : enregistrer d'abord une contre-mesure permanente (module Qualité → Contre-mesures, réf. origine = " + str(item_id) + ")")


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
    if model == "oee_logs":
        # v9 TAKT : calcul automatique OEE = Dispo × Perf × Qual (pattern MES — aucune saisie manuelle du résultat)
        row = db.rows("SELECT temps_ouvert_min, temps_arret_min, takt_theorique_min, pieces_bonnes, pieces_rebut FROM oee_logs WHERE id=?", (item_id,))
        if row:
            try:
                o = MoteurOEE.from_log(row[0]["temps_ouvert_min"], row[0]["temps_arret_min"], row[0]["takt_theorique_min"],
                                       row[0]["pieces_bonnes"], row[0]["pieces_rebut"])
                db.execute("UPDATE oee_logs SET dispo_pct=?, perf_pct=?, qual_pct=?, oee_pct=? WHERE id=?",
                           (o["dispo_pct"], o["perf_pct"], o["qual_pct"], o["oee_pct"], item_id))
            except ValueError:
                pass
    if model == "andon_signals" and data.get("statut") == "RESOLU":
        db.execute("UPDATE andon_signals SET date_resolution=COALESCE(date_resolution, date('now')) WHERE id=?", (item_id,))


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
    # v9 : valeurs par défaut du registre appliquées serveur (ERPNext-like) —
    # évite les statuts NULL lors des créations via API.
    for fname, fspec in spec["fields"].items():
        if fname not in data and fspec.get("default") is not None and fspec["type"] != "password":
            data[fname] = fspec["default"]
    # v9.1 : identifiant candidat calculé AVANT les gardes (validation OEE en création)
    item_id = payload.get("id") or ("" if model == "utilisateurs" else db.next_num(spec["naming"], model))
    _oee_garde(db, model, item_id, data)
    _energy_garde(model, data)
    _nc_close_garde(db, model, payload.get("id") or "", data)
    # v9.1 : 0 est une valeur valide (pièces_bonnes=0, kwh=0…) — seuls None/chaîne vide manquent
    missing = [f for f, s in spec["fields"].items()
               if s["required"] and (data.get(f) is None or (isinstance(data.get(f), str) and not data.get(f).strip()))]
    if missing:
        raise HTTPException(400, f"Champs obligatoires manquants: {', '.join(missing)}")
    if model == "utilisateurs":
        if data.get("role") and data["role"] not in Config.ROLES:
            raise HTTPException(400, f"Rôle invalide : {data['role']}. Rôles admis : {', '.join(Config.ROLES)}.")
        pwd = payload.get("password") or ""
        err = Security.policy_error(pwd, str(data.get("username") or ""))
        if err:
            raise HTTPException(400, err)
        data["password_hash"] = Security.hash_password(pwd)
    try:
        if model == "utilisateurs":
            cols = list(data.keys())
            db.execute(f"INSERT INTO {model} ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})", tuple(data.values()))
            item_id = db.scalar("SELECT last_insert_rowid()")
        else:
            cols = list(data.keys())
            db.execute(f"INSERT INTO {model} (id, {', '.join(cols)}) VALUES (?{', ?' * len(cols)})", (item_id, *data.values()))
    except sqlite3.IntegrityError:
        raise HTTPException(409, f"Identifiant déjà existant : {item_id}")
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
    _oee_garde(db, model, item_id, data)
    _energy_garde(model, data)
    _nc_close_garde(db, model, item_id, data)
    if model == "utilisateurs":
        if data.get("role") and data["role"] not in Config.ROLES:
            raise HTTPException(400, f"Rôle invalide : {data['role']}. Rôles admis : {', '.join(Config.ROLES)}.")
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
    _delete_garde(db, model, str(item_id))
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
    # v9.1 : validation stricte des lignes (types numériques, quantités/prix ≥ 0,
    # remise 0-100 %, taux TVA 0-1) — avant toute écriture, aucun état partiel.
    clean = []
    for l in lines:
        try:
            q = float(l.get("quantite", 0) or 0)
            pu = float(l.get("prix_unitaire", 0) or 0)
            rp = float(l.get("remise_pct", 0) or 0)
            tv = float(l.get("tva_taux", 0.19) or 0)
        except (TypeError, ValueError):
            raise HTTPException(400, "Ligne invalide : quantité, prix unitaire, remise et taux TVA doivent être numériques.")
        if not (math.isfinite(q) and math.isfinite(pu) and math.isfinite(rp) and math.isfinite(tv)):
            raise HTTPException(400, "Ligne invalide : valeurs non finies (nan/infini) interdites.")
        if q < 0 or pu < 0:
            raise HTTPException(400, "Ligne invalide : quantités et prix unitaires négatifs interdits.")
        if not (0 <= rp <= 100):
            raise HTTPException(400, "Ligne invalide : la remise doit être comprise entre 0 et 100 %.")
        if not (0 <= tv <= 1):
            raise HTTPException(400, "Ligne invalide : le taux de TVA doit être un taux décimal (ex. 0.19 ou 0.09).")
        clean.append({"designation": l.get("designation", ""), "q": q, "pu": pu, "rp": rp, "tv": tv})
    db.execute(f"DELETE FROM {lines_spec['table']} WHERE {fk}=?", (item_id,))
    totals = MoteurFinancier.totaux_document(lines)
    for l in clean:
        db.execute(
            f"INSERT INTO {lines_spec['table']} ({fk}, designation, quantite, prix_unitaire, remise_pct, tva_taux, total_ht) VALUES (?,?,?,?,?,?,?)",
            (item_id, l["designation"], l["q"], l["pu"], l["rp"], l["tv"],
             MoteurFinancier.ligne_ht(l["q"], l["pu"], l["rp"])))
    db.execute(f"UPDATE {model} SET montant_ht=?, montant_tva=?, montant_ttc=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
               (totals["montant_ht"], totals["montant_tva"], totals["montant_ttc"], item_id))
    db.log(user["username"], "LINES", model, item_id, f"{len(lines)} lignes")
    return totals



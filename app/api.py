# -*- coding: utf-8 -*-
"""API ISSINDUST-SPI v9.4.0 TAKT : authentification, pilotage, CRUD, moteurs, exports."""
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
from .roles import ROLE_MATRIX, apply_role_profile, describe as describe_role_profiles  # v10.2.0 HABILITATION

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
                date.fromisoformat(str(val))
            except (TypeError, ValueError):
                raise HTTPException(400, f"Date invalide pour « {name} » (format attendu AAAA-MM-JJ) : {val!r}")
        if spec["type"] == "bool" and val not in (None, ""):
            if val in (True, 1, "1", "true", "True"):
                val = 1
            elif val in (False, 0, "0", "false", "False"):
                val = 0
            else:
                raise HTTPException(400, f"Valeur booléenne invalide pour « {name} » : utiliser 0 ou 1.")
        if spec["type"] == "combo" and val not in (None, "") and spec.get("options"):
            if str(val) not in {str(option) for option in spec["options"]}:
                raise HTTPException(400, f"Valeur invalide pour « {name} » : choix admis {', '.join(map(str, spec['options']))}.")
        out[name] = val
    return out


def validate_references(db: DB, model: str, data: dict) -> None:
    """Vérifie les références déclarées avant écriture (SQLite ne les contraint pas)."""
    for name, spec in MODELS[model]["fields"].items():
        value = data.get(name)
        target = spec.get("ref_model")
        if spec.get("type") != "ref" or not target or value in (None, ""):
            continue
        if db.scalar(f"SELECT COUNT(*) FROM {target} WHERE id=?", (str(value),)) == 0:
            raise HTTPException(400, f"Référence invalide pour « {name} » : {value!r} n'existe pas dans {target}.")


def _jours_fenetre(jours: int) -> int:
    """Fenêtre d'analyse bornée : 1..3650 jours (rejet des valeurs non exploitables)."""
    j = int(jours or 0)
    if j < 1 or j > 3650:
        raise HTTPException(400, "Paramètre « jours » invalide : fournir une valeur entre 1 et 3650.")
    return j


def _finite_number(value, label: str) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise HTTPException(400, f"{label} doit être numérique.")
    if not math.isfinite(number):
        raise HTTPException(400, f"{label} doit être une valeur finie.")
    return number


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
    """Relevés d'énergie négatifs refusés à l'écriture (kwh/gaz/m² ≥ 0)."""
    if model != "energy_readings":
        return
    for k in ("kwh", "m2_produits", "gaz_m3"):
        v = data.get(k)
        if v is not None and v != "" and float(v) < 0:
            raise HTTPException(400, f"Relevé d'énergie refusé : « {k} » doit être positif ou nul.")


def _stock_garde(db: DB, model: str, data: dict) -> None:
    """Empêche les mouvements négatifs et les sorties qui créeraient un stock négatif."""
    if model != "mouvements_stock":
        return
    quantity = float(data.get("quantite", 0) or 0)
    if quantity < 0:
        raise HTTPException(400, "Mouvement de stock refusé : la quantité doit être positive ou nulle.")
    kind = data.get("type_mouvement")
    if kind in ("SORTIE", "AJUSTEMENT-"):
        article_id = data.get("article_id")
        if not article_id:
            return
        current = float(db.scalar("SELECT COALESCE(stock_actuel,0) FROM articles WHERE id=?", (str(article_id),)) or 0)
        if quantity > current:
            raise HTTPException(409, f"Stock insuffisant : disponible {current:g}, sortie demandée {quantity:g}.")


def _invoice_totals_garde(db: DB, item_id: str, data: dict, *, creating: bool = False) -> None:
    """Les trois montants d'une facture doivent être cohérents avant publication."""
    keys = ("montant_ht", "montant_tva", "montant_ttc")
    base = {}
    if not creating:
        rows = db.rows("SELECT montant_ht, montant_tva, montant_ttc, statut FROM factures WHERE id=?", (item_id,))
        if rows:
            base = rows[0]
    values = {key: data.get(key, base.get(key)) for key in keys}
    present = [v is not None and v != "" for v in values.values()]
    status = data.get("statut", base.get("statut"))
    posted = status in ("ÉMISE", "PARTIELLEMENT_PAYÉE", "PAYÉE", "EN_RETARD")
    if any(present) and not all(present):
        raise HTTPException(400, "Facture : fournir les trois montants HT, TVA et TTC ensemble.")
    if posted and not all(present):
        raise HTTPException(400, "Émission refusée : renseigner les montants ou les lignes de facture avant comptabilisation.")
    if all(present):
        ht, tva, ttc = (float(values[key]) for key in keys)
        if not math.isclose(round(ht + tva, 2), round(ttc, 2), abs_tol=0.01):
            raise HTTPException(400, "Facture incohérente : le montant TTC doit être égal à HT + TVA.")


def _invoice_transition_garde(db: DB, item_id: str, data: dict) -> None:
    """Les factures comptabilisées s'annulent par contrepassation, jamais par retour en brouillon."""
    next_status = data.get("statut")
    row = db.rows("SELECT statut FROM factures WHERE id=?", (item_id,))
    if not row:
        return
    posted = ("ÉMISE", "PARTIELLEMENT_PAYÉE", "PAYÉE", "EN_RETARD")
    current = row[0]["statut"]
    if current == "ANNULÉE" and any(k not in ("observations", "statut") for k in data):
        raise HTTPException(409, "Facture annulée : données comptables figées; seule une note peut être modifiée.")
    if next_status is None:
        return
    if current in posted and next_status not in posted and next_status != "ANNULÉE":
        raise HTTPException(409, "Facture comptabilisée : retour en brouillon interdit. Utilisez ANNULÉE pour conserver une contrepassation.")
    if current == "ANNULÉE" and next_status in posted:
        raise HTTPException(409, "Facture annulée irréversible : créez une nouvelle facture plutôt que de réactiver l'écriture.")


def _training_action_close_garde(db: DB, model: str, item_id: str, data: dict) -> None:
    """Une formation réalisée doit conserver date et évaluation humaine, sans promotion automatique."""
    if model != "training_actions":
        return
    current = db.rows("SELECT * FROM training_actions WHERE id=?", (str(item_id),)) if item_id else []
    previous_status = current[0].get("statut") if current else None
    next_status = data.get("statut", previous_status)
    if previous_status == "TERMINE" and next_status != "TERMINE":
        raise HTTPException(409, "Action de formation terminée immuable; créez une action de suivi pour compléter le parcours.")
    if next_status != "TERMINE":
        return
    merged = {**(current[0] if current else {}), **data}
    if not str(merged.get("date_realisee") or "").strip() or not str(merged.get("preuve") or "").strip():
        raise HTTPException(400, "Clôture refusée : renseigner la date réalisée et une preuve d'évaluation.")
    if merged.get("resultat") in (None, "", "A_EVALUER"):
        raise HTTPException(400, "Clôture refusée : saisir le résultat de l'évaluation humaine.")


def _bl_stock_garde(db: DB, model: str, item_id, data: dict) -> None:
    """v9.5.0 : un bon de livraison ne peut pas être marqué LIVRÉE si le stock disponible
    ne couvre pas les quantités à livrer (mêmes lignes déjà tracées exceptées)."""
    if model != "bons_livraison" or data.get("statut") != "LIVRÉE" or not item_id:
        return
    lines = db.rows("SELECT * FROM bon_livraison_lines WHERE bon_livraison_id=?", (str(item_id),))
    for l in lines:
        art, qty = l["article_id"], float(l["quantite_livree"] or 0)
        if not art or qty <= 0:
            continue
        ref = f"BL:{item_id}:{l['id']}"
        if db.scalar("SELECT COUNT(*) FROM mouvements_stock WHERE reference=?", (ref,)):
            continue
        avail = float(db.scalar("SELECT COALESCE(stock_actuel,0) FROM articles WHERE id=?", (art,)) or 0)
        if qty > avail:
            raise HTTPException(409, f"Livraison refusée : stock insuffisant pour « {art} » (disponible {avail:g}, demandé {qty:g}).")


def _recompute_facture_paye(db: DB, facture_id) -> None:
    """v9.5.0 : montant payé d'une facture = somme des bons de versement VERSÉ/COMPTABILISÉ
    + paiements enregistrés. Recalcul intégral à chaque écriture => idempotent par nature.
    Le statut bascule vers PAYÉE / PARTIELLEMENT_PAYÉE sans jamais écraser ANNULÉE."""
    if not facture_id:
        return
    facture_id = str(facture_id)
    bv = float(db.scalar("SELECT COALESCE(SUM(montant),0) FROM bons_versement WHERE facture_id=? AND statut IN ('VERSÉ','COMPTABILISÉ')", (facture_id,)) or 0)
    pa = float(db.scalar("SELECT COALESCE(SUM(montant),0) FROM paiements WHERE facture_id=?", (facture_id,)) or 0)
    total = round(bv + pa, 2)
    db.execute("UPDATE factures SET montant_paye=? WHERE id=?", (total, facture_id))
    row = db.rows("SELECT statut, montant_ttc FROM factures WHERE id=?", (facture_id,))
    if not row:
        return
    statut, ttc = row[0]["statut"], float(row[0]["montant_ttc"] or 0)
    if statut == "ANNULÉE":
        return
    if ttc > 0 and total >= ttc and statut != "PAYÉE":
        db.execute("UPDATE factures SET statut='PAYÉE' WHERE id=?", (facture_id,))
    elif 0 < total < ttc and statut in ("BROUILLON", "ÉMISE", "EN_RETARD", "PAYÉE"):
        # un versement supprimé fait redescendre PAYÉE vers PARTIELLEMENT_PAYÉE
        db.execute("UPDATE factures SET statut='PARTIELLEMENT_PAYÉE' WHERE id=?", (facture_id,))


def _opportunite_garde(db: DB, model: str, data: dict) -> None:
    """v9.5.0 : probabilité bornée 0-100 % et montant estimé >= 0 (pipeline pondéré fiable)."""
    if model != "opportunites":
        return
    prob = data.get("probabilite_pct")
    if prob is not None and prob != "" and not (0 <= float(prob) <= 100):
        raise HTTPException(400, "Opportunité : la probabilité doit être comprise entre 0 et 100 %.")
    montant = data.get("montant_estime")
    if montant is not None and montant != "" and float(montant) < 0:
        raise HTTPException(400, "Opportunité : le montant estimé doit être positif ou nul.")


def _referential_delete_garde(db: DB, model: str, item_id: str) -> None:
    """v10.1 (audit P1-4) : intégrité référentielle générique. Une fiche référencée par
    au moins une autre fiche (champ ref_model du registre) ne peut pas être supprimée —
    on la désactive (champ actif) plutôt que de casser les documents liés (facture avec
    client orphelin, etc.). L'examen porte sur les 44 modèles du registre."""
    for other, spec in MODELS.items():
        if other == model:
            continue
        for fname, fspec in spec["fields"].items():
            if fspec.get("ref_model") != model:
                continue
            try:
                n = db.scalar(f"SELECT COUNT(*) FROM {other} WHERE {fname}=?", (str(item_id),))
            except sqlite3.OperationalError:
                continue  # table non créée (modèle sans colonnes SQL)
            if n:
                raise HTTPException(409, f"Suppression refusée : {n} fiche(s) « {spec['label']} » "
                                         f"référencent cet élément via « {fspec['label']} ». "
                                         "Désactivez-le (champ actif) plutôt que de le supprimer.")


def _delete_garde(db: DB, model: str, item_id: str) -> None:
    """Préserve la traçabilité comptable, stock et maintenance."""
    _referential_delete_garde(db, model, item_id)
    if model == "maintenance_work_orders":
        raise HTTPException(409, "Ordre de travail tracé : suppression interdite. Annulez-le et ajoutez une note de justification.")
    if model == "training_actions" and db.scalar("SELECT statut FROM training_actions WHERE id=?", (str(item_id),)) == "TERMINE":
        raise HTTPException(409, "Action de formation réalisée : suppression interdite pour préserver la preuve et l'historique.")
    if model == "factures":
        n = db.scalar("SELECT COUNT(*) FROM journal_entries WHERE ref_type='facture' AND ref_id=?", (item_id,))
        if n:
            raise HTTPException(409, "Facture comptabilisée : suppression interdite pour préserver le journal. Passez son statut à ANNULÉE.")
    if model == "mouvements_stock":
        raise HTTPException(409, "Mouvement de stock tracé : suppression interdite. Enregistrez un mouvement inverse pour corriger le stock.")
    if model == "telemetry_readings":
        raise HTTPException(409, "Relevé de télémétrie tracé : suppression interdite (historique machine).")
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
    response.set_cookie("issindust_session", token, httponly=True, samesite="strict")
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
    return {"user": user, "permissions": perms, "settings": settings, "entreprise": Config.ENTREPRISE,
            "version": Config.VERSION, "codename": Config.CODENAME}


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


@router.get("/management/daily")
def management_daily(request: Request):
    """Revue quotidienne SQCDP: alertes factuelles, priorité, responsable suggéré et lien d'action.

    Les seuils sont des règles d'exploitation explicites; ce n'est pas une certification,
    ni un diagnostic prédictif. Les éléments sans saisie sont signalés comme données manquantes.
    """
    db: DB = request.app.state.db
    require(db, request, "dashboard")
    active_andons = db.rows("SELECT id, atelier, niveau, motif, date_signal, signal_par FROM andon_signals "
                            "WHERE COALESCE(statut,'OUVERT')!='RESOLU' ORDER BY "
                            "CASE niveau WHEN 'ROUGE' THEN 4 WHEN 'ORANGE' THEN 3 WHEN 'JAUNE' THEN 2 ELSE 1 END DESC, date_signal")
    stock_low = db.rows("SELECT id, designation, stock_actuel, stock_min, unite FROM articles "
                        "WHERE actif=1 AND stock_min>0 AND COALESCE(stock_actuel,0)<=stock_min ORDER BY stock_actuel-stock_min")
    nc_open = db.rows("SELECT id, reference, atelier, defaut, statut, date_controle FROM quality_controls "
                      "WHERE resultat='NON_CONFORME' AND COALESCE(statut,'OUVERT')!='CLOS' ORDER BY date_controle")
    hse_open = db.rows("SELECT id, date_event, atelier, type_event, gravite, description, mesure_immediate, responsable "
                       "FROM safety_events WHERE COALESCE(statut,'OUVERT')!='CLOS' ORDER BY "
                       "CASE gravite WHEN 'CRITIQUE' THEN 4 WHEN 'GRAVE' THEN 3 WHEN 'MODÉRÉE' THEN 2 ELSE 1 END DESC, date_event")
    kaizen_losses = db.rows("SELECT id, categorie_perte, description, cout_estime, responsable FROM l99_actions "
                            "WHERE COALESCE(statut,'OUVERT')!='CLOS' AND COALESCE(cout_estime,0)>0 ORDER BY cout_estime DESC")
    late_of = db.rows("SELECT id, designation, atelier, date_livraison_prevue, statut FROM ordres_fabrication "
                      "WHERE date_livraison_prevue < date('now') AND statut!='TERMINÉ' ORDER BY date_livraison_prevue")
    high_risks = db.rows("SELECT id, description, score, plan_mitigation FROM risques WHERE score>=15 AND statut!='Clos' ORDER BY score DESC")
    training_overdue = db.rows("SELECT id, operateur, atelier, competence, date_prevue, responsable "
                               "FROM training_actions WHERE statut IN ('PLANIFIE','EN_COURS') AND date_prevue<date('now') "
                               "ORDER BY date_prevue, atelier, operateur")
    maintenance_attention = db.rows("SELECT w.id, w.equipement_id, w.priorite, w.date_prevue, w.statut, w.symptome, e.designation "
                                     "FROM maintenance_work_orders w JOIN equipements e ON e.id=w.equipement_id "
                                     "WHERE w.statut NOT IN ('TERMINE','ANNULE') AND (w.priorite='P1' OR w.date_prevue<date('now')) "
                                     "ORDER BY CASE w.priorite WHEN 'P1' THEN 1 WHEN 'P2' THEN 2 ELSE 3 END, w.date_prevue")
    oee = db.scalar("SELECT AVG(oee_pct) FROM oee_logs WHERE date_releve>=date('now','-30 days')")
    open_of = db.scalar("SELECT COUNT(*) FROM ordres_fabrication WHERE statut IN ('BROUILLON','LANCÉ','EN_COURS')") or 0
    invoice_receivables = db.scalar("SELECT COALESCE(SUM(MAX(0,montant_ttc-COALESCE(montant_paye,0))),0) FROM factures "
                                    "WHERE statut IN ('ÉMISE','PARTIELLEMENT_PAYÉE','EN_RETARD')") or 0
    actions = []
    if active_andons:
        for signal in active_andons:
            actions.append({"priorite": "P1" if signal["niveau"] == "ROUGE" else "P2" if signal["niveau"] == "ORANGE" else "P3",
                            "categorie": "SÉCURITÉ / QUALITÉ / DÉLAI", "titre": f"Andon {signal['niveau']} — {signal['atelier']}",
                            "detail": signal["motif"], "prochaine_action": "Affecter un responsable, sécuriser le poste et consigner la contre-mesure.",
                            "responsable": signal["signal_par"], "route": "m/andon_signals", "id": signal["id"]})
    if nc_open:
        for nc in nc_open:
            actions.append({"priorite": "P1", "categorie": "QUALITÉ", "titre": f"NC ouverte — {nc['reference'] or nc['id']}",
                            "detail": nc["defaut"] or f"Atelier {nc['atelier'] or 'non renseigné'} · statut {nc['statut'] or 'OUVERT'}",
                            "prochaine_action": "Documenter cause racine et contre-mesure; clôture soumise à preuve.",
                            "responsable": None, "route": "m/quality_controls", "id": nc["id"]})
    if hse_open:
        for event in hse_open:
            priority = "P1" if event["gravite"] in ("CRITIQUE", "GRAVE") else "P2"
            actions.append({"priorite": priority, "categorie": "SÉCURITÉ / HSE",
                            "titre": f"Événement {event['type_event']} — {event['gravite']}",
                            "detail": f"{event['atelier'] or 'Atelier non précisé'} · {event['description']} · mesure immédiate : {event['mesure_immediate'] or 'à renseigner'}",
                            "prochaine_action": "Confirmer la mise en sécurité sur le terrain, affecter le suivi et documenter la prévention.",
                            "responsable": event["responsable"], "route": "m/safety_events", "id": event["id"]})
    if kaizen_losses:
        for loss in kaizen_losses:
            actions.append({"priorite": "P2", "categorie": "KAIZEN / PERTES",
                            "titre": loss["description"] or "Perte à analyser",
                            "detail": f"Coût estimé {loss['cout_estime']} DZD · catégorie {loss['categorie_perte'] or 'à qualifier'}",
                            "prochaine_action": "Valider l'estimation, rechercher la cause racine et définir une contre-mesure mesurable.",
                            "responsable": loss["responsable"], "route": "m/l99_actions", "id": loss["id"]})
    if late_of:
        for order in late_of:
            actions.append({"priorite": "P1", "categorie": "DÉLAI CLIENT", "titre": f"OF en retard — {order['id']}",
                            "detail": f"Échéance {order['date_livraison_prevue']} · {order['designation'] or ''}",
                            "prochaine_action": "Replanifier la capacité, identifier le goulot et informer le commercial.",
                            "responsable": None, "route": "m/ordres_fabrication", "id": order["id"]})
    if stock_low:
        for item in stock_low:
            actions.append({"priorite": "P1" if float(item["stock_actuel"] or 0) <= 0 else "P2", "categorie": "APPROVISIONNEMENT",
                            "titre": f"Stock sous seuil — {item['designation']}",
                            "detail": f"Disponible {item['stock_actuel'] or 0:g} {item['unite'] or ''} · mini {item['stock_min']:g}",
                            "prochaine_action": "Vérifier les besoins OF et déclencher une revue de réapprovisionnement.",
                            "responsable": None, "route": "m/articles", "id": item["id"]})
    if high_risks:
        for risk in high_risks:
            actions.append({"priorite": "P2", "categorie": "RISQUE", "titre": f"Risque élevé — {risk['description']}",
                            "detail": f"Score P×I {risk['score']}", "prochaine_action": risk["plan_mitigation"] or "Nommer un propriétaire et définir une mitigation mesurable.",
                            "responsable": None, "route": "m/risques", "id": risk["id"]})
    if maintenance_attention:
        for order in maintenance_attention:
            actions.append({"priorite": "P1" if order["priorite"] == "P1" else "P2",
                            "categorie": "MAINTENANCE", "titre": f"OT maintenance en retard — {order['id']}",
                            "detail": f"{order['designation']} · {order['symptome']} · échéance {order['date_prevue']}",
                            "prochaine_action": "Confirmer l'état machine, le risque d'impact et la nouvelle date avec le responsable maintenance.",
                            "responsable": None, "route": "m/maintenance_work_orders", "id": order["id"]})
    if training_overdue:
        for training in training_overdue:
            actions.append({"priorite": "P3", "categorie": "PERSONNES / FORMATION",
                            "titre": f"Action de formation échue — {training['competence']}",
                            "detail": f"{training['operateur']} · {training['atelier'] or 'atelier non précisé'} · échéance {training['date_prevue']}",
                            "prochaine_action": "Replanifier avec la personne et son tuteur; ne pas conclure à une compétence acquise sans évaluation.",
                            "responsable": training["responsable"], "route": "m/training_actions", "id": training["id"]})
    priority_order = {"P1": 1, "P2": 2, "P3": 3}
    actions.sort(key=lambda action: priority_order[action["priorite"]])
    data_gaps = []
    if oee is None:
        data_gaps.append({"domaine": "Production", "message": "Aucun relevé OEE sur 30 jours.", "route": "m/oee_logs"})
    if db.scalar("SELECT COUNT(*) FROM energy_readings WHERE date_releve>=date('now','-30 days')") == 0:
        data_gaps.append({"domaine": "Énergie", "message": "Aucun relevé énergétique sur 30 jours.", "route": "m/energy_readings"})
    if db.scalar("SELECT COUNT(*) FROM skills_matrix") == 0:
        data_gaps.append({"domaine": "Compétences", "message": "Matrice opérateurs non renseignée.", "route": "m/skills_matrix"})
    summary = {"andon_actifs": len(active_andons), "nc_ouvertes": len(nc_open), "evenements_hse_ouverts": len(hse_open),
               "pertes_kaizen_ouvertes": len(kaizen_losses), "ordres_maintenance_a_traiter": len(maintenance_attention),
               "formations_en_retard": len(training_overdue),
               "of_en_retard": len(late_of),
               "stocks_sous_seuil": len(stock_low), "risques_eleves": len(high_risks), "of_ouverts": open_of,
               "creances_dzd": round(float(invoice_receivables), 2), "oee_30j_pct": round(oee, 1) if oee is not None else None}
    return {"date": datetime.now().astimezone().isoformat(timespec="minutes"), "cadence": "REVUE QUOTIDIENNE",
            "summary": summary, "actions": actions, "lacunes_de_donnees": data_gaps,
            "note": "Aide au pilotage basée sur les enregistrements présents; vérifier la source avant décision opérationnelle."}


@router.get("/management/scorecard")
def management_scorecard(request: Request, jours: int = 30):
    """Carte de performance équilibrée: finance, flux industriel, qualité, humain, durabilité, OKR."""
    db: DB = request.app.state.db
    require(db, request, "dashboard")
    jours = _jours_fenetre(jours)
    invoice_period = (f"-{jours} days",)
    ca = float(db.scalar("SELECT COALESCE(SUM(montant_ht),0) FROM factures "
                         "WHERE statut NOT IN ('ANNULÉE','BROUILLON') AND date_facture>=date('now', ?) AND date_facture<=date('now')",
                         invoice_period) or 0)
    ca_ttc = float(db.scalar("SELECT COALESCE(SUM(montant_ttc),0) FROM factures "
                             "WHERE statut NOT IN ('ANNULÉE','BROUILLON') AND date_facture>=date('now', ?) AND date_facture<=date('now')",
                             invoice_period) or 0)
    encaisse = float(db.scalar("SELECT COALESCE(SUM(montant_paye),0) FROM factures "
                               "WHERE statut NOT IN ('ANNULÉE','BROUILLON') AND date_facture>=date('now', ?) AND date_facture<=date('now')",
                               invoice_period) or 0)
    recouvrement = round(encaisse / ca_ttc * 100, 1) if ca_ttc > 0 else None
    oee_rows = db.rows("SELECT atelier, COUNT(*) n, AVG(oee_pct) valeur FROM oee_logs "
                       "WHERE date_releve>=date('now', ?) GROUP BY atelier ORDER BY atelier", (f"-{jours} days",))
    oee_total_n = sum(int(row["n"] or 0) for row in oee_rows)
    oee_avg = (sum(float(row["valeur"] or 0) * int(row["n"] or 0) for row in oee_rows) / oee_total_n) if oee_total_n else None
    ncs = int(db.scalar("SELECT COUNT(*) FROM quality_controls WHERE date_controle>=date('now', ?)", (f"-{jours} days",)) or 0)
    nc_bad = int(db.scalar("SELECT COUNT(*) FROM quality_controls WHERE date_controle>=date('now', ?) AND resultat='NON_CONFORME'", (f"-{jours} days",)) or 0)
    nc_pct = round(nc_bad / ncs * 100, 1) if ncs else None
    people = int(db.scalar("SELECT COUNT(DISTINCT operateur) FROM skills_matrix") or 0)
    training = int(db.scalar("SELECT COUNT(*) FROM skills_matrix WHERE besoin_formation=1") or 0)
    factor = _finite_number(db.scalar("SELECT value FROM settings WHERE key='facteur_co2_kg_kwh'") or 0.5, "facteur_co2_kg_kwh")
    energy_rows = db.rows("SELECT COALESCE(SUM(kwh),0) kwh, COALESCE(SUM(gaz_m3),0) gaz, COALESCE(SUM(m2_produits),0) m2 "
                          "FROM energy_readings WHERE date_releve>=date('now', ?)", (f"-{jours} days",))
    energy = energy_rows[0]
    co2 = MoteurCarbone.emissions(max(0, float(energy["kwh"] or 0)), max(0, factor), max(0, float(energy["gaz"] or 0)))
    intensity = round(co2["co2_total_kg"] / float(energy["m2"]), 3) if float(energy["m2"] or 0) > 0 else None
    metrics = [
        {"axe": "FINANCE", "indicateur": f"CA facturé HT ({jours} j)", "valeur": round(ca, 2), "unite": "DZD", "cible": None,
         "formule": "Σ HT des factures datées dans la fenêtre, hors brouillon/annulées", "source": "Date facture", "etat": "MESURÉ"},
        {"axe": "FINANCE", "indicateur": "Recouvrement enregistré — factures période", "valeur": recouvrement, "unite": "%", "cible": None,
         "formule": "Montant payé saisi / TTC des factures émises dans la fenêtre × 100; date de paiement distincte non disponible",
         "source": "Factures de la période", "etat": "MESURÉ" if recouvrement is not None else "DONNÉE INSUFFISANTE"},
        {"axe": "FLUX INDUSTRIEL", "indicateur": f"OEE / TRS ({jours} j)", "valeur": round(oee_avg, 1) if oee_avg is not None else None,
         "unite": "%", "cible": 85.0, "formule": "Disponibilité × Performance × Qualité; référence usuelle, pas une garantie universelle",
         "source": "Relevés OEE", "etat": "MESURÉ" if oee_avg is not None else "DONNÉE INSUFFISANTE"},
        {"axe": "QUALITÉ", "indicateur": "Taux de NC", "valeur": nc_pct, "unite": "%", "cible": None,
         "formule": "Contrôles NON_CONFORME / contrôles enregistrés × 100", "source": "Contrôles qualité", "etat": "MESURÉ" if nc_pct is not None else "DONNÉE INSUFFISANTE"},
        {"axe": "HUMAIN", "indicateur": "Opérateurs cartographiés", "valeur": people, "unite": "personnes", "cible": None,
         "formule": "Nombre distinct dans la matrice de compétences", "source": "Matrice compétences", "etat": "MESURÉ" if people else "DONNÉE INSUFFISANTE"},
        {"axe": "HUMAIN", "indicateur": "Besoins de formation déclarés", "valeur": training, "unite": "compétences", "cible": None,
         "formule": "Lignes avec besoin_formation=1", "source": "Matrice compétences", "etat": "MESURÉ"},
        {"axe": "DURABILITÉ", "indicateur": "Intensité carbone énergie", "valeur": intensity, "unite": "kgCO₂e/m²", "cible": None,
         "formule": "(kWh × facteur paramétré + gaz × facteur gaz) / m²", "source": f"Énergie; facteur réseau {factor:g} kgCO₂e/kWh (à valider)",
         "etat": "MESURÉ" if intensity is not None else "DONNÉE INSUFFISANTE"},
    ]
    objectives = db.rows("SELECT id, axe, objectif, indicateur, valeur_initiale, valeur_cible, valeur_actuelle, unite, date_echeance, responsable, cadence_revue, statut, preuve "
                         "FROM strategic_objectives WHERE COALESCE(statut,'') NOT IN ('ATTEINT','ABANDONNÉ') ORDER BY date_echeance, id")
    for goal in objectives:
        start, target, actual = goal["valeur_initiale"], goal["valeur_cible"], goal["valeur_actuelle"]
        progress = None
        if start is not None and target is not None and actual is not None and float(target) != float(start):
            progress = round((float(actual) - float(start)) / (float(target) - float(start)) * 100, 1)
        goal["progression_pct"] = progress
        goal["source_valeur_actuelle"] = "Saisie responsable — à vérifier contre la preuve" if actual is not None else "Valeur actuelle à renseigner"
    return {"periode_jours": jours, "metrics": metrics, "objectifs_actifs": objectives,
            "objectifs_en_retard": sum(1 for g in objectives if g["date_echeance"] and g["date_echeance"] < date.today().isoformat() and g["statut"] != "ABANDONNÉ"),
            "principes": ["Aucun objectif d'entreprise n'est présumé: définir les cibles avec les responsables.",
                          "OEE 85 % est une référence industrielle usuelle, à contextualiser par atelier et mix produit.",
                          "Les KPI reflètent les données saisies; ils ne constituent ni certification, ni avis comptable/fiscal."]}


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
    except (ValueError, TypeError) as e:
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
    ca_mensuel = _finite_number(ca_mensuel, "ca_mensuel")
    marge_pct = _finite_number(marge_pct, "marge_pct")
    charges_fixes = _finite_number(charges_fixes, "charges_fixes")
    try:
        return MoteurCashflow.previsionnel_12_mois(ca_mensuel, marge_pct, charges_fixes)
    except ValueError as e:
        raise HTTPException(400, str(e))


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
    total_rows = sum(int(row["n_releves"] or 0) for row in par_atelier)
    oee_moyen = (round(sum(float(row["oee"] or 0) * int(row["n_releves"] or 0) for row in par_atelier) / total_rows, 1)
                 if total_rows else None)
    return {"jours": jours, "par_atelier": par_atelier, "tendance": tendance,
            "pertes_par_motif": motifs, "oee_moyen": oee_moyen,
            "repere_indicatif_pct": 85.0,
            "note": "Le repère de 85 % est indicatif, non universel; définir une cible par atelier et contexte."}


@router.get("/mes/asset-operations")
def mes_asset_operations(request: Request):
    """Reliability board: work-order backlog, traceable history and explicit evidence-based cues.

    This is a deterministic triage, not predictive maintenance: no machine telemetry or
    failure probability is inferred where sensors and calibrated history are absent.
    """
    db: DB = request.app.state.db
    require(db, request, "equipements")
    assets = db.rows("SELECT id, designation, atelier, etat, criticite FROM equipements ORDER BY criticite DESC, designation")
    open_orders = db.rows("SELECT id, equipement_id, andon_id, type_ordre, priorite, date_ouverture, date_prevue, statut, symptome, technicien "
                          "FROM maintenance_work_orders WHERE statut NOT IN ('TERMINE','ANNULE') "
                          "ORDER BY CASE priorite WHEN 'P1' THEN 1 WHEN 'P2' THEN 2 ELSE 3 END, COALESCE(date_prevue,'9999-12-31'), id")
    today = date.today().isoformat()
    by_asset = {}
    for order in open_orders:
        by_asset.setdefault(order["equipement_id"], []).append(order)
    result = []
    cues = []
    for asset in assets:
        history = db.rows("SELECT type_operation, date_operation, duree_arret_heures, cout, observations "
                          "FROM maintenances_equipements WHERE equipement_id=? ORDER BY date_operation DESC, id DESC", (asset["id"],))
        correctives = [h for h in history if h["type_operation"] == "CORRECTIVE"]
        durations = []
        for row in correctives:
            try:
                hours = float(row["duree_arret_heures"] or 0)
                if math.isfinite(hours) and hours > 0:
                    durations.append(hours)
            except (TypeError, ValueError):
                continue
        mttr = round(sum(durations) / len(durations), 1) if durations else None
        age_since_corrective = None
        if correctives and correctives[0]["date_operation"]:
            try:
                age_since_corrective = max(0, (date.today() - date.fromisoformat(str(correctives[0]["date_operation"]))).days)
            except ValueError:
                pass
        reliability = MoteurAsset.sante(len(correctives), 0, mttr or 0)
        asset_orders = by_asset.get(asset["id"], [])
        asset_signals = []
        if asset["etat"] == "EN_PANNE":
            asset_signals.append({"priorite": "P1", "motif": "Équipement déclaré EN_PANNE", "preuve": "Fiche équipement", "action": "Sécuriser selon procédure locale et ouvrir/affecter un ordre correctif."})
        if reliability["statut"] == "URGENT":
            asset_signals.append({"priorite": "P1", "motif": "Historique correctif à examiner", "preuve": f"{len(correctives)} intervention(s) corrective(s); MTTR observé {mttr if mttr is not None else 'n/d'} h", "action": "Vérifier le dossier terrain et définir une action de fiabilisation."})
        elif reliability["statut"] == "SURVEILLER":
            asset_signals.append({"priorite": "P2", "motif": "Tendance de maintenance à surveiller", "preuve": f"{len(correctives)} intervention(s) corrective(s); MTTR observé {mttr if mttr is not None else 'n/d'} h", "action": "Revoir le plan préventif avec le technicien."})
        for order in asset_orders:
            overdue = bool(order["date_prevue"] and order["date_prevue"] < today)
            if overdue or order["priorite"] == "P1":
                asset_signals.append({"priorite": "P1" if order["priorite"] == "P1" else "P2",
                                      "motif": f"OT {order['id']} {order['statut']}" + (" — échéance dépassée" if overdue else ""),
                                      "preuve": f"Échéance {order['date_prevue'] or 'non définie'} · {order['symptome']}",
                                      "action": "Réaffecter, confirmer les pièces et replanifier en revue atelier."})
        result.append({**asset, "criticite": asset["criticite"], "nb_correctives": len(correctives),
                       "mttr_heures": mttr, "dernier_correctif": correctives[0]["date_operation"] if correctives else None,
                       "jours_depuis_correctif": age_since_corrective, "score_sante_heuristique": reliability["score_sante"],
                       "etat_fiabilite": reliability["statut"], "ordres_ouverts": asset_orders, "alertes": asset_signals})
        for cue in asset_signals:
            cues.append({**cue, "equipement_id": asset["id"], "equipement": asset["designation"], "atelier": asset["atelier"]})
    cues.sort(key=lambda cue: (0 if cue["priorite"] == "P1" else 1, cue["equipement"]))
    return {"date": today, "equipements": result, "ordres_ouverts": open_orders, "alertes": cues,
            "methodologie": "Règles explicites sur état déclaré, ordres ouverts et historique correctif. Score heuristique non calibré, non prédictif; confirmer chaque alerte sur le terrain. Aucun seuil d'échéance automatique n'est inventé."}


@router.get("/mes/assets")
def mes_assets(request: Request):
    """Fiabilité descriptive des actifs; le vrai MTBF nécessite des heures de fonctionnement fiables."""
    db: DB = request.app.state.db
    require(db, request, "equipements")
    equipements = db.rows("SELECT id, designation AS nom, etat AS etat_equipement FROM equipements")
    out = []
    for e in equipements:
        mnts = db.rows("SELECT type_operation, duree_arret_heures, date_operation FROM maintenances_equipements WHERE equipement_id=? ORDER BY date_operation", (e["id"],))
        correctives = [m for m in mnts if m["type_operation"] == "CORRECTIVE"]
        dated = []
        for m in correctives:
            try:
                dated.append((date.fromisoformat(str(m["date_operation"])), m))
            except (TypeError, ValueError):
                continue
        dated.sort(key=lambda pair: pair[0])
        durations = [float(m["duree_arret_heures"] or 0) for m in correctives if float(m["duree_arret_heures"] or 0) > 0]
        mttr = round(sum(durations) / len(durations), 1) if durations else None
        interval_proxy = None
        if len(dated) >= 2:
            interval_proxy = round((dated[-1][0] - dated[0][0]).days / (len(dated) - 1), 1)
        sante = MoteurAsset.sante(len(correctives), interval_proxy or 0, mttr or 0)
        out.append({"equipement_id": e["id"], "nom": e["nom"], "etat_equipement": e["etat_equipement"],
                    "statut": sante["statut"], "nb_pannes": len(correctives),
                    "nb_interventions_correctives": len(correctives),
                    "intervalle_calendaire_correctifs_proxy_jours": interval_proxy,
                    "mtbf_jours": None, "mttr_heures": mttr, **sante})
    out.sort(key=lambda x: x["score_sante"])
    return {"equipements": out, "urgents": [e for e in out if e["statut"] == "URGENT"],
            "note": "Le MTBF n'est pas calculé : les heures de fonctionnement ne sont pas reliées aux pannes. L'intervalle calendaire affiché est un proxy, pas un MTBF ni une prédiction."}


# ---------- v10.0 PONT — couche terrain : télémétrie, seuils, états machines ----------

def _terrain_api_key_ok(db: DB, request: Request) -> bool:
    """La clé API du collecteur terrain (header X-API-Key ou Bearer) est comparée à son
    hash SHA-256 stocké en settings — la clé en clair n'est jamais persistée."""
    import hashlib as _hashlib
    key = request.headers.get("x-api-key") or ""
    if not key:
        auth = request.headers.get("authorization") or ""
        if auth.lower().startswith("bearer "):
            key = auth[7:].strip()
    if not key:
        return False
    stored = db.scalar("SELECT value FROM settings WHERE key='terrain_api_key_hash'")
    if not stored:
        return False
    import secrets as _secrets
    # v10.1 (audit) : comparaison à temps constant.
    return _secrets.compare_digest(_hashlib.sha256(key.encode()).hexdigest(), str(stored))


@router.post("/admin/terrain-key")
def terrain_key(request: Request):
    """Génère (ou régénère) la clé API du collecteur terrain. ADMIN uniquement.
    La clé n'est affichée qu'une seule fois ; seul son hash SHA-256 est conservé."""
    import secrets as _secrets
    db: DB = request.app.state.db
    require(db, request, None)  # session admin (rôle ADMIN) — le require module None laisse passer les non-admins avec permission, on borne ci-dessous
    user = current_user(db, request)
    if user["role"] != "ADMIN":
        raise HTTPException(403, "Réservé au rôle ADMIN")
    key = _secrets.token_urlsafe(24)
    import hashlib as _hashlib
    db.execute("INSERT INTO settings (key, value) VALUES ('terrain_api_key_hash', ?) "
               "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (_hashlib.sha256(key.encode()).hexdigest(),))
    db.log(user["username"], "TERRAIN_KEY", details="clé du collecteur terrain (re)générée")
    return {"api_key": key, "note": "À conserver immédiatement : elle ne sera plus jamais affichée."}


@router.post("/mes/telemetry")
def mes_telemetry(payload: dict, request: Request):
    """Ingestion de relevés machines (couche terrain). Auth : session OU clé API terrain.
    v10.1 : une session utilisateur passe par les MÊMES règles que le reste de l'API —
    changement de mot de passe initial imposé + permission can_create sur le module
    équipements (l'ADMIN passe toujours). La clé API terrain reste limitée à CETTE
    ingestion (elle n'ouvre aucune autre route).
    Chaque relevé est validé (équipement existant, valeur finie, horodatage ISO) puis, si un
    seuil actif est dépassé, un signal Andon est créé automatiquement — déterministe, jamais
    dupliqué tant que l'alerte précédente n'est pas résolue.
    v10.1 : horodatages avec fuseau (ex. « +01:00 ») convertis en heure locale du serveur
    avant stockage — le classement chronologique reste cohérent quel que soit l'émetteur."""
    db: DB = request.app.state.db
    try:
        user = current_user(db, request)
    except HTTPException:
        user = None
    if user is not None:
        # v10.1 (audit P1) : une session ne contourne ni le changement de mot de passe
        # obligatoire ni les permissions de module.
        if user["must_change_pwd"]:
            raise HTTPException(403, "Changement de mot de passe requis avant toute autre action")
        if user["role"] != "ADMIN":
            perm = db.scalar("SELECT can_create FROM user_permissions WHERE username=? AND module='equipements'",
                             (user["username"],))
            if not perm:
                raise HTTPException(403, "Accès refusé : permission de création requise sur le module Gestion d'Actifs")
    elif not _terrain_api_key_ok(db, request):
        raise HTTPException(401, "Session ou clé API terrain requise")
    releves = payload.get("releves")
    if not isinstance(releves, list) or not releves:
        raise HTTPException(400, "Fournir « releves » : liste non vide d'objets.")
    if len(releves) > 1000:
        raise HTTPException(400, "Lot trop volumineux : 1000 relevés maximum par appel.")
    from datetime import timedelta
    now = datetime.utcnow()
    clean, alertes = [], []
    for r in releves:
        if not isinstance(r, dict):
            raise HTTPException(400, "Chaque relevé doit être un objet.")
        equipement_id = str(r.get("equipement_id") or "").strip()
        metric = str(r.get("metric") or "").strip()
        if not equipement_id or not metric:
            raise HTTPException(400, "Chaque relevé exige equipement_id et metric.")
        if not db.scalar("SELECT COUNT(*) FROM equipements WHERE id=?", (equipement_id,)):
            raise HTTPException(400, f"Équipement inconnu : {equipement_id}")
        valeur = _finite_number(r.get("valeur"), f"valeur de « {metric} »")
        horodatage = str(r.get("horodatage") or "").strip()
        if horodatage:
            try:
                dt = datetime.fromisoformat(horodatage.replace("Z", "+00:00"))
                # v10.1 : horodatage conscient de son fuseau → heure locale du serveur
                # (naïve) ; naïf → conservé tel quel. Évite de décaler la mesure réelle.
                if dt.tzinfo is not None:
                    dt = dt.astimezone()
                horodatage = dt.strftime("%Y-%m-%d %H:%M:%S")
            except ValueError:
                raise HTTPException(400, f"Horodatage invalide (ISO attendu) : {horodatage!r}")
        else:
            horodatage = now.strftime("%Y-%m-%d %H:%M:%S")
        clean.append({"equipement_id": equipement_id, "metric": metric[:80], "valeur": valeur,
                      "unite": str(r.get("unite") or "")[:20],
                      "source": str(r.get("source") or "COLLECTEUR")[:12], "horodatage": horodatage})
    # v10.1 (audit P1-5) : ingestion + alertes Andon + audit en UNE transaction
    # (tout-ou-rien — plus aucun état partiel possible en cas d'erreur intermédiaire).
    with db.transaction():
        for c in clean:
            db.execute("INSERT INTO telemetry_readings (id, equipement_id, metric, valeur, unite, source, horodatage) VALUES (?,?,?,?,?,?,?)",
                       (db.next_num("TEL", "telemetry_readings"), c["equipement_id"], c["metric"],
                        c["valeur"], c["unite"], c["source"], c["horodatage"]))
        # Alertes Andon du lot — même transaction.
        for c in clean:
            seuils = db.rows("SELECT id, valeur_min, valeur_max, niveau FROM telemetry_thresholds "
                             "WHERE equipement_id=? AND metric=? AND COALESCE(actif,1)=1", (c["equipement_id"], c["metric"]))
            for s in seuils:
                vmin, vmax = s["valeur_min"], s["valeur_max"]
                hors_plage = (vmin is not None and c["valeur"] < float(vmin)) or (vmax is not None and c["valeur"] > float(vmax))
                if not hors_plage:
                    continue
                motif = f"[PONT] {c['equipement_id']} · {c['metric']} = {c['valeur']} hors plage [{vmin if vmin is not None else '-∞'} ; {vmax if vmax is not None else '+∞'}]"
                # Idempotence par PRÉFIXE (équipement · métrique) : la valeur du relevé change
                # d'un appel à l'autre, une égalité de motif exact créerait un doublon à chaque
                # dépassement. Une seule alerte ouverte par (équipement, métrique, seuil).
                prefix = f"[PONT] {c['equipement_id']} · {c['metric']} %"
                ouvert = db.scalar("SELECT COUNT(*) FROM andon_signals WHERE statut != 'RESOLU' AND motif LIKE ?", (prefix,))
                if ouvert:
                    continue  # idempotent : pas de duplication tant que l'alerte n'est pas résolue
                db.execute("INSERT INTO andon_signals (id, atelier, niveau, motif, signal_par, statut, date_signal) VALUES (?,?,?,?,?,?,?)",
                           (db.next_num("AND", "andon_signals"),
                            db.scalar("SELECT atelier FROM equipements WHERE id=?", (c["equipement_id"],)) or "A1",
                            s["niveau"] or "ORANGE", motif, "PONT-collecteur", "OUVERT", date.today().isoformat()))
                alertes.append(motif)
        db.log(user["username"] if user else "collecteur-terrain", "TELEMETRY", details=f"{len(clean)} relevés, {len(alertes)} alerte(s)")
    return {"ingeres": len(clean), "alertes_creees": len(alertes), "alertes": alertes}


@router.get("/mes/predictive")
def mes_predictive(request: Request):
    """Maintenance prévisionnelle DÉTERMINISTE (aucune prédiction IA) : pour chaque équipement
    en service, heures de marche cumulées (timeline d'états) depuis la dernière clôture de
    maintenance, comparées au seuil « heures_entre_maintenance » déclaré sur l'équipement."""
    db: DB = request.app.state.db
    require(db, request, "equipements")
    equipements = db.rows("SELECT id, designation, atelier, heures_entre_maintenance FROM equipements WHERE etat IN ('EN_SERVICE','INSTALLÉ')")
    dues = []
    for e in equipements:
        seuil = float(e["heures_entre_maintenance"] or 0)
        if seuil <= 0:
            continue
        derniere = db.scalar("SELECT MAX(date_cloture) FROM maintenance_work_orders WHERE equipement_id=? AND statut='TERMINE'", (e["id"],))
        depuis = derniere or "2000-01-01"
        minutes = db.scalar("SELECT COALESCE(SUM(duree_min),0) FROM machine_statuses "
                            "WHERE equipement_id=? AND statut='MARCHE' AND date_debut >= ?", (e["id"], depuis)) or 0
        # v10.1 (audit) : un état MARCHE encore OUVERT (sans date_fin) contribue aussi,
        # compté de son début à maintenant — sinon les heures réellement cumulées
        # sont sous-estimées tant que l'opérateur n'a pas clôturé la plage.
        ouvert = db.rows("SELECT date_debut, heure_debut FROM machine_statuses "
                         "WHERE equipement_id=? AND statut='MARCHE' AND date_debut >= ? "
                         "AND (date_fin IS NULL OR date_fin='')", (e["id"], depuis))
        for o in ouvert:
            try:
                t1 = datetime.fromisoformat(f"{o['date_debut']}T{o['heure_debut'] or '00:00'}:00"[:19])
                minutes += max(0, int((datetime.utcnow().replace(microsecond=0) - t1).total_seconds() // 60))
            except ValueError:
                pass
        heures = float(minutes) / 60.0
        if heures >= seuil:
            dues.append({"equipement_id": e["id"], "designation": e["designation"], "atelier": e["atelier"],
                         "heures_marche": round(heures, 1), "seuil_heures": seuil,
                         "derniere_maintenance": derniere, "depassement_pct": round((heures / seuil - 1) * 100, 1)})
    dues.sort(key=lambda x: -x["depassement_pct"])
    return {"equipements_surveilles": sum(1 for e in equipements if float(e["heures_entre_maintenance"] or 0) > 0),
            "maintenances_dues": dues,
            "note": "Règle transparente : heures de marche (timeline d'états) vs seuil déclaré. Ce n'est ni un MTBF ni une prédiction statistique."}


@router.get("/mes/terrain")
def mes_terrain(request: Request):
    """Tableau de bord du pont terrain : derniers relevés, alertes Andon auto (PONT),
    état actuel des machines, seuils actifs, maintenances dues."""
    db: DB = request.app.state.db
    require(db, request, "equipements")
    relevés = db.rows("SELECT t.equipement_id, e.designation, t.metric, t.valeur, t.unite, t.source, t.horodatage "
                      "FROM telemetry_readings t LEFT JOIN equipements e ON e.id=t.equipement_id "
                      "ORDER BY t.horodatage DESC, t.id DESC LIMIT 50")
    alertes_ouvertes = db.rows("SELECT id, atelier, niveau, motif, date_signal FROM andon_signals "
                               "WHERE motif LIKE '[PONT]%' AND statut != 'RESOLU' ORDER BY date_signal DESC LIMIT 20")
    n_alertes = db.scalar("SELECT COUNT(*) FROM andon_signals WHERE motif LIKE '[PONT]%' AND statut != 'RESOLU'")
    n_seuils = db.scalar("SELECT COUNT(*) FROM telemetry_thresholds WHERE COALESCE(actif,1)=1")
    n_releves_24h = db.scalar("SELECT COUNT(*) FROM telemetry_readings WHERE horodatage >= datetime('now', '-1 day')")
    etats = db.rows("SELECT m.equipement_id, e.designation, e.atelier, m.statut, m.date_debut, m.heure_debut, m.duree_min "
                    "FROM machine_statuses m LEFT JOIN equipements e ON e.id=m.equipement_id "
                    "WHERE m.id IN (SELECT MAX(id) FROM machine_statuses GROUP BY equipement_id) ORDER BY e.designation")
    pred = mes_predictive(request)
    return {"n_releves_24h": n_releves_24h, "n_seuils_actifs": n_seuils, "n_alertes_ouvertes": n_alertes,
            "derniers_releves": relevés, "alertes_ouvertes": alertes_ouvertes, "etats_machines": etats,
            "maintenances_dues": pred["maintenances_dues"],
            "note": "Surveillance déterministe par seuils. Aucune prédiction IA n'est revendiquée."}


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


@router.get("/i5/development")
def i5_development(request: Request):
    """Parcours de progression human-centric: besoins déclarés → action → évaluation documentée."""
    db: DB = request.app.state.db
    require(db, request, "i5")
    gaps = db.rows("SELECT id, operateur, atelier, competence, niveau, date_eval, observations "
                    "FROM skills_matrix WHERE besoin_formation=1 ORDER BY atelier, operateur, competence")
    actions = db.rows("SELECT * FROM training_actions ORDER BY CASE statut WHEN 'PLANIFIE' THEN 1 WHEN 'EN_COURS' THEN 2 ELSE 3 END, date_prevue, id")
    open_actions = [a for a in actions if a["statut"] not in ("TERMINE", "ANNULE")]
    for gap in gaps:
        gap["action_existante"] = any(a["operateur"] == gap["operateur"] and a["competence"] == gap["competence"]
                                       and a["statut"] not in ("TERMINE", "ANNULE") for a in actions)
    today = date.today().isoformat()
    overdue = [a for a in open_actions if a["date_prevue"] and a["date_prevue"] < today]
    eligible = [a for a in actions if a["statut"] != "ANNULE"]
    completed = sum(1 for a in eligible if a["statut"] == "TERMINE")
    return {"date": today, "besoins_declares": gaps, "actions": actions,
            "summary": {"besoins_declares": len(gaps), "actions_ouvertes": len(open_actions),
                        "actions_en_retard": len(overdue), "actions_terminees": completed,
                        "taux_cloture_pct": round(completed / len(eligible) * 100, 1) if eligible else None},
            "note": "Un besoin de formation doit être discuté avec la personne et son responsable. Une action terminée exige une preuve et une évaluation humaine; la matrice de compétences n'est jamais mise à jour automatiquement.",
            "etat_donnees": "DONNEES_SAISIES" if gaps or actions else "AUCUNE_ACTION_ENREGISTREE"}


@router.post("/mes/takt")
def mes_takt(payload: dict, request: Request):
    db: DB = request.app.state.db
    require(db, request, "production")
    try:
        return MoteurTakt.takt(payload.get("temps_ouvert_min", 0), payload.get("demande_pieces", 0))
    except ValueError as e:
        raise HTTPException(400, str(e))


# ---------- exports & BI ----------

@router.get("/analytics/operations.csv")
def export_operations_analytics(request: Request, jours: int = 90):
    """CSV en format long pour BI: agrégats locaux, sans noms d'opérateurs ni données clients.

    Seuls les domaines pour lesquels l'utilisateur a can_view sont exportés; aucun connecteur
    Power BI/cloud n'est appelé. Grain et sources sont explicités ligne par ligne.
    """
    db: DB = request.app.state.db
    user = require(db, request, "dashboard")
    jours = _jours_fenetre(jours)
    accessible = {}
    for module in ("production", "qms", "i5", "equipements", "ventes"):
        try:
            require(db, request, module, "can_view")
            accessible[module] = True
        except HTTPException as exc:
            if exc.status_code != 403:
                raise
    if not accessible:
        raise HTTPException(403, "Aucun accès aux domaines analytiques exportables.")
    facts = []
    def add(period, atelier, domain, metric, value, unit, count, source):
        if value is None:
            return
        facts.append({"date_periode": period or "", "atelier": atelier or "Non renseigné", "domaine": domain,
                      "indicateur": metric, "valeur": round(float(value), 3), "unite": unit,
                      "enregistrements": int(count or 0), "source": source})
    window = (f"-{jours} days",)
    if accessible.get("production"):
        logs = db.rows("SELECT date_releve, atelier, COUNT(*) n, AVG(oee_pct) oee, SUM(temps_arret_min) arret, "
                       "SUM(pieces_bonnes) bonnes, SUM(pieces_rebut) rebut FROM oee_logs "
                       "WHERE date_releve>=date('now', ?) GROUP BY date_releve, atelier ORDER BY date_releve, atelier", window)
        for r in logs:
            add(r["date_releve"], r["atelier"], "PRODUCTION", "OEE_TRS", r["oee"], "%", r["n"], "oee_logs")
            add(r["date_releve"], r["atelier"], "PRODUCTION", "Temps_arret", r["arret"], "min", r["n"], "oee_logs")
            add(r["date_releve"], r["atelier"], "PRODUCTION", "Pieces_bonnes", r["bonnes"], "pieces", r["n"], "oee_logs")
            add(r["date_releve"], r["atelier"], "PRODUCTION", "Pieces_rebut", r["rebut"], "pieces", r["n"], "oee_logs")
        signals = db.rows("SELECT date_signal, atelier, COUNT(*) n, SUM(CASE WHEN niveau='ROUGE' THEN 1 ELSE 0 END) rouge, "
                          "SUM(CASE WHEN niveau='ORANGE' THEN 1 ELSE 0 END) orange FROM andon_signals "
                          "WHERE date_signal>=date('now', ?) GROUP BY date_signal, atelier ORDER BY date_signal, atelier", window)
        for r in signals:
            add(r["date_signal"], r["atelier"], "FLUX", "Signaux_Andon", r["n"], "signaux", r["n"], "andon_signals")
            add(r["date_signal"], r["atelier"], "FLUX", "Signaux_Andon_rouges", r["rouge"], "signaux", r["n"], "andon_signals")
            add(r["date_signal"], r["atelier"], "FLUX", "Signaux_Andon_oranges", r["orange"], "signaux", r["n"], "andon_signals")
    if accessible.get("qms"):
        quality = db.rows("SELECT date_controle, atelier, COUNT(*) n, "
                          "SUM(CASE WHEN resultat='NON_CONFORME' THEN 1 ELSE 0 END) nc FROM quality_controls "
                          "WHERE date_controle>=date('now', ?) GROUP BY date_controle, atelier ORDER BY date_controle, atelier", window)
        for r in quality:
            add(r["date_controle"], r["atelier"], "QUALITE", "Controles", r["n"], "controles", r["n"], "quality_controls")
            add(r["date_controle"], r["atelier"], "QUALITE", "Non_conformites", r["nc"], "NC", r["n"], "quality_controls")
            add(r["date_controle"], r["atelier"], "QUALITE", "Taux_NC", 100 * r["nc"] / r["n"] if r["n"] else None,
                "%", r["n"], "quality_controls")
    if accessible.get("i5"):
        energy = db.rows("SELECT date_releve, atelier, COUNT(*) n, SUM(kwh) kwh, SUM(gaz_m3) gaz, SUM(m2_produits) m2 "
                         "FROM energy_readings WHERE date_releve>=date('now', ?) "
                         "GROUP BY date_releve, atelier ORDER BY date_releve, atelier", window)
        for r in energy:
            add(r["date_releve"], r["atelier"], "ENERGIE", "Electricite", r["kwh"], "kWh", r["n"], "energy_readings")
            add(r["date_releve"], r["atelier"], "ENERGIE", "Gaz", r["gaz"], "m3", r["n"], "energy_readings")
            add(r["date_releve"], r["atelier"], "ENERGIE", "Surface_produite", r["m2"], "m2", r["n"], "energy_readings")
    if accessible.get("ventes"):
        invoices = db.rows("SELECT date_facture, COUNT(*) n, SUM(montant_ht) ht, SUM(montant_ttc) ttc, SUM(montant_paye) paye "
                           "FROM factures WHERE statut NOT IN ('ANNULÉE','BROUILLON') "
                           "AND date_facture>=date('now', ?) AND date_facture<=date('now') "
                           "GROUP BY date_facture ORDER BY date_facture", window)
        for r in invoices:
            add(r["date_facture"], "Tous ateliers", "FINANCE", "CA_facture_HT", r["ht"], "DZD", r["n"], "factures/date_facture")
            add(r["date_facture"], "Tous ateliers", "FINANCE", "Facture_TTC", r["ttc"], "DZD", r["n"], "factures/date_facture")
            add(r["date_facture"], "Tous ateliers", "FINANCE", "Montant_paye_saisi_factures", r["paye"], "DZD", r["n"], "factures/date_facture (total saisi par facture; ni encaissement bancaire ni échéancier)")
    if accessible.get("equipements"):
        maintenance = db.rows("SELECT w.date_cloture, e.atelier, COUNT(*) n, SUM(w.duree_arret_heures) arret, SUM(w.cout_da) cout "
                             "FROM maintenance_work_orders w JOIN equipements e ON e.id=w.equipement_id "
                             "WHERE w.statut='TERMINE' AND w.date_cloture>=date('now', ?) "
                             "GROUP BY w.date_cloture, e.atelier ORDER BY w.date_cloture, e.atelier", window)
        for r in maintenance:
            add(r["date_cloture"], r["atelier"], "MAINTENANCE", "Temps_arret_OT", r["arret"], "h", r["n"], "maintenance_work_orders")
            add(r["date_cloture"], r["atelier"], "MAINTENANCE", "Cout_OT", r["cout"], "DZD", r["n"], "maintenance_work_orders")
    headers = ("date_periode", "atelier", "domaine", "indicateur", "valeur", "unite", "enregistrements", "source")
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=headers)
    writer.writeheader()
    def safe_cell(value):
        if isinstance(value, str) and value.lstrip(" \t\r\n\ufeff")[:1] in ("=", "+", "-", "@"):
            return "'" + value
        return value
    writer.writerows([{key: safe_cell(value) for key, value in row.items()} for row in facts])
    content = buffer.getvalue()
    filename = f"operations_bi_{jours}j_{date.today().isoformat()}.csv"
    export_path = os.path.join(Config.PATHS.export_dir, filename)
    with open(export_path, "w", newline="", encoding="utf-8-sig") as file:
        file.write(content)
    db.log(user["username"], "EXPORT_BI", "operations", details=f"jours={jours}; lignes={len(facts)}")
    return Response(content=content, media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f"attachment; filename={filename}"})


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
        if isinstance(v, str):
            # Ignore leading whitespace/control characters while detecting formula
            # prefixes; otherwise a cell like "  =HYPERLINK(...)" bypasses the guard.
            candidate = v.lstrip(" \t\r\n\ufeff")
            if candidate[:1] in ("=", "+", "-", "@") or v[:1] in ("\t", "\r", "\n"):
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


# --- v10.2.0 « HABILITATION » : profils d'habilitation par rôle (RBAC) ---

@router.get("/admin/role-profiles")
def get_role_profiles(request: Request):
    """Matrice d'habilitation complète par rôle (pour l'interface et les revues
    d'habilitation ISO 9001 §7.1.2 « compétences »)."""
    db: DB = request.app.state.db
    require(db, request, "admin")
    return {"roles": describe_role_profiles(), "modules": list(Config.MODULES), "roles_list": list(ROLE_MATRIX.keys())}


@router.post("/admin/role-profile/{username}")
def reset_role_profile(username: str, request: Request):
    """Réapplique le profil d'habilitation du rôle actuel de l'utilisateur —
    remplace intégralement ses permissions dérivées. Utile pour les comptes
    créés avant v10.2.0 (ex. réparation d'un compte « accès refusé partout »)."""
    db: DB = request.app.state.db
    user = require(db, request, "admin", "can_edit")
    row = db.rows("SELECT username, role FROM utilisateurs WHERE username=?", (username,))
    if not row:
        raise HTTPException(404, f"Utilisateur introuvable : {username}")
    role = row[0]["role"]
    n = apply_role_profile(db, username, role)
    db.log(user["username"], "ROLE_PROFILE", "utilisateurs", username, f"role={role} modules={n}")
    return {"ok": True, "username": username, "role": role, "modules_accordes": n}


@router.post("/admin/settings")
def set_settings(payload: dict, request: Request):
    db: DB = request.app.state.db
    user = require(db, request, "admin", "can_edit")
    for k, v in payload.items():
        if k == "facteur_co2_kg_kwh":
            factor = _finite_number(v, k)
            if factor < 0:
                raise HTTPException(400, "Le facteur CO₂ doit être positif ou nul.")
            v = factor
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

# ---------- v9.5.0 : pilotage commercial & GDS ----------

@router.get("/ventes/pipeline")
def ventes_pipeline(request: Request):
    """Pipeline commercial : montant total et montant PONDÉRÉ (Σ montant × probabilité/100,
    pattern Prospect_Pulse — priorisation par propension)."""
    db: DB = request.app.state.db
    require(db, request, "ventes", "can_view")
    par_etape = db.rows(
        "SELECT etape, COUNT(*) AS nb, COALESCE(SUM(montant_estime),0) AS montant_total, "
        "COALESCE(SUM(montant_estime * probabilite_pct / 100.0),0) AS montant_pondere "
        "FROM opportunites GROUP BY etape ORDER BY montant_pondere DESC")
    tot = db.rows("SELECT COUNT(*) AS nb, COALESCE(SUM(montant_estime),0) AS montant_total, "
                  "COALESCE(SUM(montant_estime * probabilite_pct / 100.0),0) AS montant_pondere FROM opportunites")[0]
    return {"nb_opportunites": int(tot["nb"]), "montant_total": float(tot["montant_total"]),
            "montant_pondere": float(tot["montant_pondere"]), "par_etape": par_etape}


@router.get("/stocks/indicateurs")
def stocks_indicateurs(request: Request, jours: int = 90):
    """Indicateurs GDS : valeur du stock, articles sous minimum, sorties en valeur sur la
    fenêtre (1..3650 j), rotation annualisée, couverture moyenne en jours."""
    db: DB = request.app.state.db
    require(db, request, "stocks", "can_view")
    j = _jours_fenetre(jours)
    articles = db.rows("SELECT id, designation, unite, stock_actuel, stock_min, prix_achat FROM articles WHERE COALESCE(actif,1)=1")
    valeur_stock = sum(float(a["stock_actuel"] or 0) * float(a["prix_achat"] or 0) for a in articles)
    sous_min = [{"id": a["id"], "designation": a["designation"], "stock_actuel": float(a["stock_actuel"] or 0),
                 "stock_min": float(a["stock_min"] or 0)}
                for a in articles if float(a["stock_actuel"] or 0) < float(a["stock_min"] or 0)]
    sorts = db.rows(
        "SELECT COALESCE(SUM(m.quantite * COALESCE(a.prix_achat,0)),0) AS v, COALESCE(SUM(m.quantite),0) AS q "
        "FROM mouvements_stock m JOIN articles a ON a.id=m.article_id "
        "WHERE m.type_mouvement='SORTIE' AND m.created_at >= date('now', ?)", (f"-{j} days",))
    sorties_valeur, sorties_qte = float(sorts[0]["v"]), float(sorts[0]["q"])
    rotation = (sorties_valeur / valeur_stock * (365.0 / j) * 100) if valeur_stock > 0 else None
    # v10.1 (audit) : la couverture n'est calculée que PAR UNITÉ HOMOGÈNE (m², kg,
    # pièces…). Additionner des quantités d'unités différentes n'a pas de sens physique :
    # l'ancien indicateur global « couverture_jours » est retiré au profit d'un
    # détail par unité, chaque entrée = stock de l'unité / consommation quotidienne
    # de l'unité sur la fenêtre.
    stocks_par_unite: dict[str, float] = {}
    for a in articles:
        u = (a["unite"] or "sans unité").strip() or "sans unité"
        stocks_par_unite[u] = stocks_par_unite.get(u, 0.0) + float(a["stock_actuel"] or 0)
    sorts_par_unite = db.rows(
        "SELECT COALESCE(a.unite,'sans unité') AS unite, COALESCE(SUM(m.quantite),0) AS q "
        "FROM mouvements_stock m JOIN articles a ON a.id=m.article_id "
        "WHERE m.type_mouvement='SORTIE' AND m.created_at >= date('now', ?) GROUP BY a.unite", (f"-{j} days",))
    couverture_par_unite = {r["unite"]: round(stocks_par_unite.get(r["unite"], 0.0) / (float(r["q"]) / j), 1)
                            for r in sorts_par_unite if float(r["q"]) > 0}
    return {"jours": j, "nb_articles_actifs": len(articles), "valeur_stock": valeur_stock,
            "articles_sous_min": sous_min, "nb_sous_min": len(sous_min),
            "sorties_valeur": sorties_valeur, "sorties_quantite": sorties_qte,
            "rotation_annualisee_pct": rotation, "couverture_par_unite": couverture_par_unite,
            "note_couverture": "Couverture calculée par unité homogène (m², kg, pièces…) — aucun total multi-unités."}


@router.get("/{model}")
def list_model(model: str, request: Request, q: str = "", limit: int = 200, offset: int = 0, order_by: str = "id"):
    db: DB = request.app.state.db
    if model not in MODELS:
        raise HTTPException(404, f"Modèle inconnu: {model}")
    require(db, request, MODELS[model]["module"], "can_view")
    if limit < 1 or limit > 1000:
        raise HTTPException(400, "Paramètre « limit » invalide : fournir une valeur entre 1 et 1000.")
    if offset < 0:
        raise HTTPException(400, "Paramètre « offset » invalide : fournir une valeur supérieure ou égale à 0.")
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
    """Une non-conformité ne se clôture pas sans contre-mesure permanente enregistrée."""
    if model != "quality_controls" or data.get("statut") != "CLOS":
        return
    rows = db.rows("SELECT resultat FROM quality_controls WHERE id=?", (item_id,))
    resultat = rows[0]["resultat"] if rows else data.get("resultat")
    if resultat != "NON_CONFORME":
        return
    cm = db.scalar("SELECT COUNT(*) FROM countermeasures WHERE ref_origine=?", (str(item_id),))
    if not cm:
        raise HTTPException(400, "Clôture refusée : enregistrer d'abord une contre-mesure permanente (module Qualité → Contre-mesures, réf. origine = " + str(item_id) + ")")


def _maintenance_order_close_garde(db: DB, model: str, item_id: str, data: dict) -> None:
    """Clôture d'un ordre maintenance = tâche réalisée + sécurité revue + preuve vérifiée."""
    if model != "maintenance_work_orders":
        return
    current = db.rows("SELECT * FROM maintenance_work_orders WHERE id=?", (str(item_id),)) if item_id else []
    previous_status = current[0].get("statut") if current else None
    next_status = data.get("statut", previous_status)
    if previous_status == "TERMINE" and next_status != "TERMINE":
        raise HTTPException(409, "Ordre terminé immuable : créez un ordre de suivi distinct plutôt que de le rouvrir.")
    if next_status != "TERMINE":
        return
    merged = {**(current[0] if current else {}), **data}
    required = {
        "action_realisee": "décrire les travaux réalisés",
        "securite_intervention": "documenter les mesures de sécurité ou justifier « sans objet »",
        "date_cloture": "renseigner la date de clôture",
        "critere_verification": "définir le critère de remise en service",
        "preuve_verification": "saisir la preuve/résultat de vérification",
    }
    missing = [label for key, label in required.items() if not str(merged.get(key) or "").strip()]
    if missing:
        raise HTTPException(400, "Clôture refusée : " + "; ".join(missing) + ".")
    opened, closed = merged.get("date_ouverture"), merged.get("date_cloture")
    if opened and closed and closed < opened:
        raise HTTPException(400, "La date de clôture ne peut pas précéder la date d'ouverture.")


def _after_write(db: DB, model: str, item_id: str, data: dict, user: dict) -> None:
    if model == "mouvements_stock":
        sign = {"ENTRÉE": +1, "RETOUR": +1, "AJUSTEMENT+": +1, "SORTIE": -1, "AJUSTEMENT-": -1}.get(data.get("type_mouvement"), 0)
        if sign and "quantite" in data:
            db.execute("UPDATE articles SET stock_actuel = COALESCE(stock_actuel,0) + ? WHERE id=?",
                       (sign * float(data["quantite"]), data.get("article_id")))
    if model == "factures":
        statut = data.get("statut") or db.scalar("SELECT statut FROM factures WHERE id=?", (item_id,))
        if statut == "ANNULÉE":
            originals = db.rows("SELECT compte, libelle, debit, credit FROM journal_entries WHERE ref_type='facture' AND ref_id=?", (item_id,))
            has_reversal = db.scalar("SELECT COUNT(*) FROM journal_entries WHERE ref_type='facture_annulation' AND ref_id=?", (item_id,))
            if originals and not has_reversal:
                for entry in originals:
                    db.execute("INSERT INTO journal_entries (compte, libelle, debit, credit, ref_type, ref_id, user) VALUES (?,?,?,?,?,?,?)",
                               (entry["compte"], f"Contrepassation — {entry['libelle']}", entry["credit"], entry["debit"],
                                "facture_annulation", item_id, user["username"]))
        if statut in ("ÉMISE", "PARTIELLEMENT_PAYÉE", "PAYÉE", "EN_RETARD"):
            # Montants et client relus depuis la base (un PATCH de statut seul
            # ne doit ni créer des écritures à zéro, ni laisser un journal obsolète).
            fr = db.rows("SELECT client_id, montant_ht, montant_tva, montant_ttc FROM factures WHERE id=?", (item_id,))
            if fr:
                montant_ht, montant_tva, montant_ttc = float(fr[0]["montant_ht"] or 0), float(fr[0]["montant_tva"] or 0), float(fr[0]["montant_ttc"] or 0)
                client_id = fr[0]["client_id"]
            else:
                montant_ht, montant_tva, montant_ttc = float(data.get("montant_ht", 0)), float(data.get("montant_tva", 0)), float(data.get("montant_ttc", 0))
                client_id = data.get("client_id")
            client = db.rows("SELECT raison_sociale FROM clients WHERE id=?", (client_id,)) if client_id else []
            lib = f"Facture {item_id} - {client[0]['raison_sociale'] if client else '?'}"
            entries = (("411", montant_ttc, 0), ("44571", 0, montant_tva), ("70x", 0, montant_ht))
            for compte, debit, credit in entries:
                existing = db.scalar("SELECT COUNT(*) FROM journal_entries WHERE ref_type='facture' AND ref_id=? AND compte=?", (item_id, compte))
                if existing:
                    db.execute("UPDATE journal_entries SET libelle=?, debit=?, credit=?, user=? WHERE ref_type='facture' AND ref_id=? AND compte=?",
                               (lib, debit, credit, user["username"], item_id, compte))
                else:
                    db.execute("INSERT INTO journal_entries (compte, libelle, debit, credit, ref_type, ref_id, user) VALUES (?,?,?,?,?,?,?)",
                               (compte, lib, debit, credit, "facture", item_id, user["username"]))
    if model == "machine_statuses":
        # v10.0 PONT : durée automatique de la plage d'état (pattern free-mes pro_feedback_hours —
        # le résultat n'est jamais saisi à la main).
        row = db.rows("SELECT date_debut, heure_debut, date_fin, heure_fin, duree_min FROM machine_statuses WHERE id=?", (item_id,))
        if row:
            d1, h1, d2, h2 = row[0]["date_debut"], row[0]["heure_debut"] or "00:00", row[0]["date_fin"], row[0]["heure_fin"] or "00:00"
            if d1 and d2:
                try:
                    t1 = datetime.fromisoformat(f"{d1}T{h1}:00"[:19])
                    t2 = datetime.fromisoformat(f"{d2}T{h2}:00"[:19])
                    minutes = int((t2 - t1).total_seconds() // 60)
                    db.execute("UPDATE machine_statuses SET duree_min=? WHERE id=?", (max(0, minutes), item_id))
                except ValueError:
                    pass
    if model == "risques":
        row = db.rows("SELECT probabilite, impact FROM risques WHERE id=?", (item_id,))
        if row:
            p = float(data.get("probabilite", row[0]["probabilite"] if row[0]["probabilite"] is not None else 3))
            i = float(data.get("impact", row[0]["impact"] if row[0]["impact"] is not None else 3))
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
    # ---------- v9.5.0 : documents commerciaux ----------
    if model == "bons_reception":
        # BR CONFORME / CONFORME AVEC ÉCARTS => entrée de stock des quantités ACCEPTÉES
        # (pattern gestion_achats : seules les quantités acceptées entrent au stock).
        # Idempotence : un mouvement par ligne, réf. « BR:{bon}:{ligne} ».
        statut = data.get("statut") or db.scalar("SELECT statut FROM bons_reception WHERE id=?", (item_id,))
        if statut in ("CONFORME", "CONFORME AVEC ÉCARTS"):
            lines = db.rows("SELECT * FROM bon_reception_lines WHERE bon_reception_id=?", (item_id,))
            for l in lines:
                art, qty = l["article_id"], float(l["quantite_acceptee"] or 0)
                if not art or qty <= 0:
                    continue
                ref = f"BR:{item_id}:{l['id']}"
                if db.scalar("SELECT COUNT(*) FROM mouvements_stock WHERE reference=?", (ref,)):
                    continue
                db.execute("INSERT INTO mouvements_stock (id, article_id, type_mouvement, quantite, reference, observations) VALUES (?,?,?,?,?,?)",
                           (db.next_num("MVT", "mouvements_stock"), art, "ENTRÉE", qty, ref,
                            f"Réception {item_id} — ligne {l['id']}"))
                db.execute("UPDATE articles SET stock_actuel=COALESCE(stock_actuel,0)+? WHERE id=?", (qty, art))
    if model == "bons_livraison":
        # BL LIVRÉE => sortie de stock des quantités LIVRÉES (idempotence réf. « BL:{bon}:{ligne} »).
        statut = data.get("statut") or db.scalar("SELECT statut FROM bons_livraison WHERE id=?", (item_id,))
        if statut == "LIVRÉE":
            lines = db.rows("SELECT * FROM bon_livraison_lines WHERE bon_livraison_id=?", (item_id,))
            for l in lines:
                art, qty = l["article_id"], float(l["quantite_livree"] or 0)
                if not art or qty <= 0:
                    continue
                ref = f"BL:{item_id}:{l['id']}"
                if db.scalar("SELECT COUNT(*) FROM mouvements_stock WHERE reference=?", (ref,)):
                    continue
                db.execute("INSERT INTO mouvements_stock (id, article_id, type_mouvement, quantite, reference, observations) VALUES (?,?,?,?,?,?)",
                           (db.next_num("MVT", "mouvements_stock"), art, "SORTIE", qty, ref,
                            f"Livraison {item_id} — ligne {l['id']}"))
                db.execute("UPDATE articles SET stock_actuel=COALESCE(stock_actuel,0)-? WHERE id=?", (qty, art))
    if model == "bons_versement":
        # BV => recalcul intégral du montant payé de la facture (BV VERSÉ + paiements).
        # facture_id relu en base si le PATCH ne porte que sur le statut.
        fid = data.get("facture_id") or db.scalar("SELECT facture_id FROM bons_versement WHERE id=?", (item_id,))
        if fid:
            _recompute_facture_paye(db, fid)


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
    validate_references(db, model, data)
    _stock_garde(db, model, data)
    # v9 : valeurs par défaut du registre appliquées serveur (ERPNext-like) —
    # évite les statuts NULL lors des créations via API.
    for fname, fspec in spec["fields"].items():
        if fname not in data and fspec.get("default") is not None and fspec["type"] != "password":
            data[fname] = fspec["default"]
    if model == "factures":
        _invoice_totals_garde(db, "", data, creating=True)
    # v9.1 : identifiant candidat calculé AVANT les gardes (validation OEE en création)
    item_id = payload.get("id") or ("" if model == "utilisateurs" else db.next_num(spec["naming"], model))
    _oee_garde(db, model, item_id, data)
    _energy_garde(model, data)
    _opportunite_garde(db, model, data)
    _bl_stock_garde(db, model, item_id, data)
    _nc_close_garde(db, model, str(item_id), data)
    _maintenance_order_close_garde(db, model, str(item_id), data)
    _training_action_close_garde(db, model, str(item_id), data)
    # 0 est une valeur valide (pièces_bonnes=0, kwh=0…) — seuls None/chaîne vide manquent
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
        data["password_hash"] = Security.hash_password(pwd)    # v10.1 (audit P1-5) : création + audit + effets métier en UNE transaction.
    with db.transaction():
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
        # v10.2.0 « HABILITATION » : le profil d'habilitation du rôle est appliqué
        # automatiquement à la création (fini les nouveaux comptes sans aucun accès).
        if model == "utilisateurs":
            apply_role_profile(db, str(data["username"]), str(data.get("role") or "PRODUCTION"))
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
    # v10.1 (audit P1-2) : la règle no_edit du registre est désormais imposée
    # côté serveur (mouvements_stock, telemetry_readings…) — elle n'était
    # auparavant qu'une indication d'affichage frontend.
    if spec.get("no_edit"):
        raise HTTPException(403, f"« {spec['label']} » est un registre non modifiable : "
                                 "l'historique est immuable. Corrigez par une écriture adaptée "
                                 "(ex. mouvement de stock inverse), jamais en réécrivant le passé.")
    if not db.scalar(f"SELECT COUNT(*) FROM {model} WHERE id=?", (item_id,)):
        raise HTTPException(404, "Introuvable")
    data = sanitize(model, payload)
    validate_references(db, model, data)
    if model == "factures":
        _invoice_totals_garde(db, item_id, data)
        _invoice_transition_garde(db, item_id, data)
    _oee_garde(db, model, item_id, data)
    _energy_garde(model, data)
    _opportunite_garde(db, model, data)
    _bl_stock_garde(db, model, item_id, data)
    _nc_close_garde(db, model, item_id, data)
    _maintenance_order_close_garde(db, model, item_id, data)
    _training_action_close_garde(db, model, item_id, data)
    if model == "utilisateurs":
        if data.get("role") and data["role"] not in Config.ROLES:
            raise HTTPException(400, f"Rôle invalide : {data['role']}. Rôles admis : {', '.join(Config.ROLES)}.")
        old_role = db.scalar("SELECT role FROM utilisateurs WHERE id=?", (item_id,))
        if payload.get("password"):
            current_username = db.scalar("SELECT username FROM utilisateurs WHERE id=?", (item_id,)) or ""
            err = Security.policy_error(payload["password"], str(data.get("username", current_username)))
            if err:
                raise HTTPException(400, err)
            data["password_hash"] = Security.hash_password(payload["password"])
        data.pop("id", None)
    if not data:
        raise HTTPException(400, "Aucune donnée à mettre à jour")
    sets = ", ".join(f"{k}=?" for k in data)
    # v10.2.0 : la table `utilisateurs` n'a pas de colonne updated_at (DDL historique)
    # — le PATCH d'un utilisateur échouait en 500 depuis l'origine. On adapte le SET.
    has_updated_at = bool(db.scalar("SELECT COUNT(*) FROM pragma_table_info(?) WHERE name='updated_at'", (str(model),)))
    if has_updated_at:
        sets += ", updated_at=CURRENT_TIMESTAMP"
    # v10.1 (audit P1-5) : écriture + audit + effets métier (_after_write : stock,
    # journal, OEE, mouvements BR/BL…) en UNE transaction atomique.
    with db.transaction():
        db.execute(f"UPDATE {model} SET {sets} WHERE id=?", (*data.values(), item_id))
        db.log(user["username"], "UPDATE", model, item_id, str(list(data.keys())))
        _after_write(db, model, item_id, data, user)
        # v10.2.0 « HABILITATION » : changement de rôle => le nouveau profil est
        # appliqué (remplace les permissions précédentes dérivées de l'ancien rôle).
        if model == "utilisateurs" and data.get("role") and data["role"] != old_role:
            uname = db.scalar("SELECT username FROM utilisateurs WHERE id=?", (item_id,))
            if uname:
                apply_role_profile(db, str(uname), str(data["role"]))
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
    if not db.scalar(f"SELECT COUNT(*) FROM {model} WHERE id=?", (item_id,)):
        raise HTTPException(404, "Introuvable")
    _delete_garde(db, model, str(item_id))
    bv_facture = db.scalar("SELECT facture_id FROM bons_versement WHERE id=?", (str(item_id),)) if model == "bons_versement" else None
    # v10.2.0 : suppression d'un utilisateur => purge de ses permissions et sessions.
    deleted_username = None
    if model == "utilisateurs":
        deleted_username = db.scalar("SELECT username FROM utilisateurs WHERE id=?", (item_id,))
    # v10.1 (audit P1-5) : lignes + fiche + audit + effets en UNE transaction.
    with db.transaction():
        lines = spec.get("lines")
        if lines:
            db.execute(f"DELETE FROM {lines['table']} WHERE {lines['fk']}=?", (item_id,))
        db.execute(f"DELETE FROM {model} WHERE id=?", (item_id,))
        db.log(user["username"], "DELETE", model, item_id)
        if deleted_username:
            db.execute("DELETE FROM user_permissions WHERE username=?", (deleted_username,))
            db.execute("DELETE FROM sessions WHERE username=?", (deleted_username,))
        if bv_facture:
            _recompute_facture_paye(db, bv_facture)
    return {"ok": True}


# ---------- lignes de documents ----------

def _document_lines_frozen(db: DB, model: str, item_id) -> None:
    """v10.1 (audit P1-3) : les lignes d'un document commercial dont les effets de stock
    sont déjà tracés sont FIGÉES. Toute correction passe par un nouveau document (ou un
    mouvement inverse) — jamais par une réécriture silencieuse de l'historique."""
    row = db.rows(f"SELECT statut FROM {model} WHERE id=?", (str(item_id),))
    if not row:
        return
    st = row[0]["statut"]
    if model == "bons_livraison" and st == "LIVRÉE":
        raise HTTPException(409, "Bon de livraison LIVRÉE : lignes figées (sorties de stock déjà tracées). "
                                 "Créez un nouveau bon de livraison pour corriger la quantité livrée.")
    if model == "bons_reception" and st in ("CONFORME", "CONFORME AVEC ÉCARTS"):
        raise HTTPException(409, "Bon de réception validé : lignes figées (entrées de stock déjà tracées). "
                                 "Corrigez par un nouveau bon ou un retour fournisseur.")
    if model == "factures" and st == "ANNULÉE":
        raise HTTPException(409, "Facture annulée : lignes figées (contrepassation déjà comptabilisée).")


def _set_lines_cols(db: DB, model: str, item_id, lines: list, lines_spec: dict, fk: str, user: dict):
    """v9.5.0 : remplacement transactionnel des lignes NON tarifées (bons réception / livraison).
    Validation : colonnes whitelistées, quantités numériques finies >= 0, article existant."""
    _document_lines_frozen(db, model, item_id)
    cols, num = lines_spec["cols"], set(lines_spec.get("num") or [])
    clean = []
    for l in lines:
        if not isinstance(l, dict):
            raise HTTPException(400, "Ligne invalide : un objet par ligne est attendu.")
        row = {}
        for c in cols:
            v = l.get(c)
            if c == "article_id":
                v = str(v or "").strip()
                if v and not db.scalar("SELECT COUNT(*) FROM articles WHERE id=?", (v,)):
                    raise HTTPException(400, f"Article inconnu : {v}")
                row[c] = v or None
            elif c in num:
                try:
                    n = float(v) if v not in (None, "") else 0.0
                except (TypeError, ValueError):
                    raise HTTPException(400, f"Ligne invalide : « {c} » doit être numérique.")
                if not math.isfinite(n) or n < 0:
                    raise HTTPException(400, f"Ligne invalide : « {c} » doit être un nombre fini >= 0.")
                row[c] = n
            else:
                row[c] = str(v).strip() if v is not None else ""
        clean.append(row)
    col_list = ", ".join(cols)
    placeholders = ", ".join("?" * (len(cols) + 1))
    with db.lock:
        try:
            db.cur.execute(f"DELETE FROM {lines_spec['table']} WHERE {fk}=?", (item_id,))
            db.cur.executemany(
                f"INSERT INTO {lines_spec['table']} ({fk}, {col_list}) VALUES ({placeholders})",
                [(item_id, *[r[c] for c in cols]) for r in clean])
            db.cur.execute(f"UPDATE {model} SET updated_at=CURRENT_TIMESTAMP WHERE id=?", (item_id,))
            db.conn.commit()
        except Exception:
            db.conn.rollback()
            raise
    db.log(user["username"], "LINES", model, str(item_id), f"{len(clean)} lignes")
    return {"ok": True, "nb_lignes": len(clean)}


@router.post("/{model}/{item_id}/lines")
def set_lines(model: str, item_id: str, payload: dict, request: Request):
    db: DB = request.app.state.db
    if model not in MODELS or not MODELS[model].get("lines"):
        raise HTTPException(404, "Modèle sans lignes")
    user = require(db, request, MODELS[model]["module"], "can_edit")
    if not db.scalar(f"SELECT COUNT(*) FROM {model} WHERE id=?", (item_id,)):
        raise HTTPException(404, "Document introuvable")
    _document_lines_frozen(db, model, item_id)
    lines = payload.get("lines") or []
    lines_spec = MODELS[model]["lines"]
    fk = lines_spec["fk"]
    # v9.5.0 : lignes non tarifées (BR/BL) — colonnes déclarées dans le registre.
    if lines_spec.get("cols"):
        return _set_lines_cols(db, model, item_id, lines, lines_spec, fk, user)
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
    normalized = [{"quantite": l["q"], "prix_unitaire": l["pu"],
                   "remise_pct": l["rp"], "tva_taux": l["tv"]} for l in clean]
    totals = MoteurFinancier.totaux_document(normalized)
    # Remplacement en une transaction : une erreur d'écriture ne doit pas effacer
    # les anciennes lignes ni laisser un document partiellement recalculé.
    with db.lock:
        try:
            db.cur.execute(f"DELETE FROM {lines_spec['table']} WHERE {fk}=?", (item_id,))
            db.cur.executemany(
                f"INSERT INTO {lines_spec['table']} ({fk}, designation, quantite, prix_unitaire, remise_pct, tva_taux, total_ht) VALUES (?,?,?,?,?,?,?)",
                [(item_id, l["designation"], l["q"], l["pu"], l["rp"], l["tv"],
                  MoteurFinancier.ligne_ht(l["q"], l["pu"], l["rp"])) for l in clean])
            db.cur.execute(f"UPDATE {model} SET montant_ht=?, montant_tva=?, montant_ttc=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
                           (totals["montant_ht"], totals["montant_tva"], totals["montant_ttc"], item_id))
            db.conn.commit()
        except Exception:
            db.conn.rollback()
            raise
    if model == "factures":
        invoice = db.rows("SELECT statut FROM factures WHERE id=?", (item_id,))
        if invoice and invoice[0]["statut"] in ("ÉMISE", "PARTIELLEMENT_PAYÉE", "PAYÉE", "EN_RETARD"):
            _after_write(db, model, item_id, {"statut": invoice[0]["statut"]}, user)
    db.log(user["username"], "LINES", model, item_id, f"{len(lines)} lignes")
    return totals



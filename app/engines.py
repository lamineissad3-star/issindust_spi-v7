# -*- coding: utf-8 -*-
"""Moteurs métier ISSINDUST v7 (portés de v6.5.2, corrigés et étendus)."""
from __future__ import annotations

import math
from typing import Iterable

from .config import Config


class MoteurFinancier:
    @staticmethod
    def ligne_ht(qte: float, prix_unitaire: float, remise_pct: float = 0) -> float:
        return round(float(qte) * float(prix_unitaire) * (1 - float(remise_pct or 0) / 100), 2)

    @staticmethod
    def tva(montant_ht: float, taux: float = Config.TVA_NORMAL) -> float:
        return round(float(montant_ht) * float(taux), 2)

    @staticmethod
    def totaux_document(lignes: list[dict]) -> dict:
        ht = sum(MoteurFinancier.ligne_ht(l.get("quantite", 0), l.get("prix_unitaire", 0), l.get("remise_pct", 0)) for l in lignes)
        tva = sum(
            MoteurFinancier.ligne_ht(l.get("quantite", 0), l.get("prix_unitaire", 0), l.get("remise_pct", 0)) * float(l.get("tva_taux", 0.19) or 0)
            for l in lignes
        )
        ht, tva = round(ht, 2), round(tva, 2)
        return {"montant_ht": ht, "montant_tva": tva, "montant_ttc": round(ht + tva, 2)}

    @staticmethod
    def droit_timbre(montant_ttc: float, mode_paiement: str, taux_pct: float = 0.0, plafond: float = 0.0) -> float:
        if taux_pct <= 0 or "esp" not in (mode_paiement or "").lower():
            return 0.0
        dt = round(float(montant_ttc) * taux_pct / 100, 2)
        if plafond > 0:
            dt = min(dt, plafond)
        return dt


class MoteurStock:
    @staticmethod
    def point_commande(conso_jour: float, delai_jours: float, stock_secu: float) -> float:
        return float(conso_jour) * float(delai_jours) + float(stock_secu)


class MoteurABC:
    @staticmethod
    def classifier(articles_valeurs: Iterable[tuple[str, float]]) -> dict[str, str]:
        valeurs = [(aid, float(val or 0)) for aid, val in articles_valeurs]
        total = sum(v for _, v in valeurs) or 1.0
        result: dict[str, str] = {}
        cumul = 0.0
        for article_id, valeur in sorted(valeurs, key=lambda x: x[1], reverse=True):
            cumul += valeur
            pct = cumul / total * 100
            result[article_id] = "A" if pct <= 80 else ("B" if pct <= 95 else "C")
        return result


class MoteurPortfolio:
    @staticmethod
    def optimiser(fournisseurs: list[dict]) -> list[float]:
        if not fournisseurs:
            return []
        max_prix = max(float(f.get("prix", 0) or 0) for f in fournisseurs) or 1
        max_delai = max(float(f.get("delai", 0) or 0) for f in fournisseurs) or 1
        scores = []
        for f in fournisseurs:
            score = (
                (float(f.get("qualite", 5) or 5) / 10 * 0.50)
                + (1 - float(f.get("prix", 0) or 0) / max_prix) * 0.30
                + (1 - float(f.get("delai", 15) or 15) / max_delai) * 0.20
            )
            scores.append(max(0.0, score))
        total = sum(scores) or 1.0
        return [s / total for s in scores]


def run_monte_carlo(ca_base: float, marge_pct: float, resultat_net_base: float, iterations: int = 2000):
    ca_base, marge_pct, resultat_net_base = map(float, (ca_base, marge_pct, resultat_net_base))
    if not all(math.isfinite(x) for x in (ca_base, marge_pct, resultat_net_base)):
        raise ValueError("Les paramètres Monte Carlo doivent être finis.")
    if ca_base <= 0 or not 0 <= marge_pct <= 100 or int(iterations) < 1:
        raise ValueError("CA doit être positif, marge entre 0 et 100 % et itérations ≥ 1.")
    try:
        import numpy as np
    except Exception:
        return None
    marge = marge_pct / 100
    charges_fixes = ca_base * marge - resultat_net_base
    if charges_fixes < 0:
        raise ValueError("Incohérence : résultat net supérieur au CA×marge. Vérifiez les saisies.")
    ca_sim = np.random.normal(ca_base, ca_base * 0.20, int(iterations))
    return ca_sim * marge - charges_fixes


class MoteurEquipement:
    @staticmethod
    def cout_total(prix_ht: float, tva_taux: float = 0.19, frais_livraison: float = 0) -> float:
        return round(float(prix_ht or 0) * (1 + float(tva_taux or 0)) + float(frais_livraison or 0), 2)

    @staticmethod
    def score_offres(offres: list[dict]) -> list[dict]:
        if not offres:
            return []
        couts = [MoteurEquipement.cout_total(o.get("prix_ht", 0), o.get("tva_taux", 0.19), o.get("frais_livraison", 0)) for o in offres]
        delais = [float(o.get("delai_jours", 30) or 30) for o in offres]
        conso = [float(o.get("consommation_kw", 0) or 0) for o in offres]
        max_cout, min_cout = max(couts), min(couts)
        max_delai, min_delai = max(delais), min(delais)
        max_conso, min_conso = max(conso), min(conso)
        scored = []
        for offre, cout, delai, kw in zip(offres, couts, delais, conso):
            prix_score = 100 if max_cout == min_cout else 100 * (max_cout - cout) / (max_cout - min_cout)
            delai_score = 100 if max_delai == min_delai else 100 * (max_delai - delai) / (max_delai - min_delai)
            conso_score = 100 if max_conso == min_conso else 100 * (max_conso - kw) / (max_conso - min_conso)
            qualite = float(offre.get("note_qualite", 5) or 5) * 10
            sav = float(offre.get("note_sav", 5) or 5) * 10
            efficacite = float(offre.get("note_efficacite", 5) or 5) * 10
            garantie_score = min(100, float(offre.get("garantie_mois", 12) or 12) / 36 * 100)
            score = (
                prix_score * 0.25 + qualite * 0.20 + efficacite * 0.18 + sav * 0.15
                + delai_score * 0.10 + garantie_score * 0.07 + conso_score * 0.05
            )
            item = dict(offre)
            item["cout_total"] = cout
            item["score_global"] = round(score, 2)
            item["decision"] = "RECOMMANDÉ" if score >= 75 else ("ACCEPTABLE" if score >= 60 else "À NÉGOCIER/ÉVITER")
            scored.append(item)
        return sorted(scored, key=lambda x: x["score_global"], reverse=True)

    @staticmethod
    def roi_annuel(gain_ca_annuel: float, economie_couts_annuelle: float, investissement_total: float) -> float:
        inv = float(investissement_total or 0)
        if inv <= 0:
            return 0.0
        return round((float(gain_ca_annuel or 0) + float(economie_couts_annuelle or 0)) / inv * 100, 2)

    @staticmethod
    def payback_mois(gain_ca_annuel: float, economie_couts_annuelle: float, investissement_total: float) -> float:
        flux_mensuel = (float(gain_ca_annuel or 0) + float(economie_couts_annuelle or 0)) / 12
        if flux_mensuel <= 0:
            return 0.0
        return round(float(investissement_total or 0) / flux_mensuel, 1)


class MoteurVerre:
    @staticmethod
    def surface_m2(largeur_mm: float, hauteur_mm: float, quantite: int = 1) -> float:
        return round((float(largeur_mm) * float(hauteur_mm) / 1_000_000) * int(quantite), 4)

    @staticmethod
    def plan_stats(largeur_feuille_mm: float, hauteur_feuille_mm: float, pieces: list[dict], cout_m2: float = 0, marge_pct: float = 35) -> dict:
        largeur_feuille_mm, hauteur_feuille_mm = float(largeur_feuille_mm), float(hauteur_feuille_mm)
        cout_m2, marge_pct = float(cout_m2 or 0), float(marge_pct or 0)
        if not all(math.isfinite(x) for x in (largeur_feuille_mm, hauteur_feuille_mm, cout_m2, marge_pct)):
            raise ValueError("Dimensions, coût et marge doivent être finis.")
        surface_feuille = MoteurVerre.surface_m2(largeur_feuille_mm, hauteur_feuille_mm)
        if surface_feuille <= 0:
            raise ValueError("Dimensions de feuille invalides (largeur et hauteur strictement positives).")
        for p in pieces:
            try:
                lp, hp, q = float(p.get("largeur", 0) or 0), float(p.get("hauteur", 0) or 0), int(p.get("quantite", 1) or 1)
            except (TypeError, ValueError, OverflowError):
                raise ValueError("Pièce invalide : dimensions numériques attendues (mm) et quantité entière.")
            if not (math.isfinite(lp) and math.isfinite(hp)):
                raise ValueError("Pièce invalide : dimensions finies requises.")
            if lp <= 0 or hp <= 0 or q < 1:
                raise ValueError("Pièce invalide : dimensions strictement positives et quantité ≥ 1.")
        surface_utile = sum(MoteurVerre.surface_m2(p["largeur"], p["hauteur"], int(p.get("quantite", 1))) for p in pieces)
        nb_feuilles = max(1, int(math.ceil(surface_utile / surface_feuille)))
        surface_dispo = surface_feuille * nb_feuilles
        surface_chute = max(0.0, surface_dispo - surface_utile)
        rendement = (surface_utile / surface_dispo * 100) if surface_dispo else 0
        cout_matiere = surface_dispo * float(cout_m2 or 0)
        prix_recommande = cout_matiere * (1 + float(marge_pct or 0) / 100)
        return {
            "surface_feuille": round(surface_feuille, 4),
            "surface_utile": round(surface_utile, 4),
            "nb_feuilles": nb_feuilles,
            "surface_chute": round(surface_chute, 4),
            "rendement_pct": round(rendement, 2),
            "cout_matiere": round(cout_matiere, 2),
            "prix_recommande": round(prix_recommande, 2),
            "statut": "EXCELLENT" if rendement >= 88 else ("BON" if rendement >= 82 else ("ACCEPTABLE" if rendement >= 75 else "À_OPTIMISER")),
        }


class MoteurBATNA:
    WEIGHTS = {
        "technique": 0.20, "prix": 0.15, "sav": 0.15, "garantie": 0.10,
        "pieces": 0.10, "delai": 0.10, "formation": 0.10, "references": 0.05, "paiement": 0.05,
    }

    @staticmethod
    def score(technique=3, prix=3, sav=3, garantie=3, pieces=3, delai=3, formation=3, references=3, paiement=3) -> float:
        vals = locals()
        return round(sum(float(vals[k]) * w for k, w in MoteurBATNA.WEIGHTS.items()), 2)

    @staticmethod
    def decision(score: float) -> str:
        if score >= 4.2:
            return "RETENIR"
        if score >= 3.5:
            return "NÉGOCIER"
        if score >= 3.0:
            return "BATNA_SECOURS"
        return "ÉVITER"

    @staticmethod
    def cout_rendu(prix_machine=0, transport_international=0, assurance=0, douane=0, transit=0, transport_local=0, installation=0, formation=0) -> float:
        return round(sum(float(x or 0) for x in [prix_machine, transport_international, assurance, douane, transit, transport_local, installation, formation]), 2)


class MoteurCashflow:
    @staticmethod
    def previsionnel_12_mois(ca_mensuel: float, marge_pct: float, charges_fixes_mensuelles: float, encaissement_delai_mois: int = 1) -> list[dict]:
        ca_base, marge_pct, charges = map(float, (ca_mensuel, marge_pct, charges_fixes_mensuelles))
        delai = int(encaissement_delai_mois)
        if not all(math.isfinite(x) for x in (ca_base, marge_pct, charges)):
            raise ValueError("Les paramètres du cash-flow doivent être finis.")
        if ca_base < 0 or charges < 0 or not 0 <= marge_pct <= 100 or delai < 0:
            raise ValueError("CA et charges doivent être ≥ 0, marge entre 0 et 100 %, délai ≥ 0 mois.")
        out, ventes = [], []
        ca = ca_base
        for m in range(1, 13):
            ventes.append(ca)
            source_month = m - delai
            encaissement = ventes[source_month - 1] if source_month >= 1 else 0.0
            marge = encaissement * marge_pct / 100
            net = marge - charges
            out.append({"mois": m, "ca": round(ca, 2), "encaissement": round(encaissement, 2),
                        "marge": round(marge, 2), "resultat": round(net, 2)})
            ca *= 1.02
        return out


class MoteurBreakeven:
    """Seuil de rentabilité (cost-volume-profit). Formules standard de gestion :
    CA* = Charges fixes / Taux de marge sur coûts variables (TMSVC) ;
    TMSVC = (CA - Coûts variables) / CA."""

    @staticmethod
    def seuil(charges_fixes: float, ca: float, couts_variables: float) -> dict:
        cf, ca, cv = float(charges_fixes), float(ca), float(couts_variables)
        if not all(math.isfinite(x) for x in (cf, ca, cv)):
            raise ValueError("Les paramètres de seuil doivent être finis.")
        if cf < 0:
            raise ValueError("Les charges fixes ne peuvent pas être négatives.")
        if ca <= 0:
            raise ValueError("Le chiffre d'affaires doit être positif.")
        if cv < 0 or cv > ca:
            raise ValueError("Les coûts variables doivent être compris entre 0 et le CA.")
        tmsvc = (ca - cv) / ca
        seuil_ca = cf / tmsvc if tmsvc > 0 else float("inf")
        marge_securite = (ca - seuil_ca) / ca * 100 if tmsvc > 0 else 0.0
        return {
            "charges_fixes": round(cf, 2),
            "ca": round(ca, 2),
            "couts_variables": round(cv, 2),
            "tmsvc_pct": round(tmsvc * 100, 2),
            "seuil_ca": round(seuil_ca, 2) if seuil_ca != float("inf") else None,
            "marge_securite_pct": round(marge_securite, 2),
            "rentable": ca >= seuil_ca if tmsvc > 0 else False,
            "formule": "CA* = Charges fixes / TMSVC ; TMSVC = (CA - CV) / CA",
        }


class MoteurSensibilite:
    """Analyse de sensibilité type Tornado : impact de chaque facteur sur le résultat net.
    Chaque facteur est perturbé isolément (one-at-a-time), les autres restent à leur base."""

    @staticmethod
    def tornado(ca: float, taux_marge_pct: float, charges_fixes: float,
                variations: dict | None = None) -> list[dict]:
        """variations: {'ca': pct, 'prix': pct, 'matieres_premieres': pct, 'charges_fixes': pct}"""
        ca, tm, cf = float(ca), float(taux_marge_pct), float(charges_fixes)
        if not all(math.isfinite(x) for x in (ca, tm, cf)):
            raise ValueError("Les paramètres Tornado doivent être finis.")
        if ca <= 0 or cf < 0:
            raise ValueError("CA doit être positif et charges fixes non négatives.")
        if not (0 <= tm <= 100):
            raise ValueError("Le taux de marge doit être entre 0 et 100 %.")
        variations = variations or {"ca": 10, "prix": 5, "matieres_premieres": 15, "charges_fixes": 10}

        def resultat(ca_v=ca, tm_v=tm, cf_v=cf):
            return ca_v * tm_v / 100 - cf_v

        base = resultat()
        out = []
        specs = [
            ("Volume CA", "ca", lambda pct: resultat(ca_v=ca * (1 + pct / 100))),
            ("Prix de vente (via marge)", "prix", lambda pct: resultat(tm_v=tm + pct)),
            ("Matières premières (via marge)", "matieres_premieres", lambda pct: resultat(tm_v=tm - pct * 0.6)),
            ("Charges fixes", "charges_fixes", lambda pct: resultat(cf_v=cf * (1 + pct / 100))),
        ]
        for label, key, fn in specs:
            pct = float(variations.get(key, 0) or 0)
            if pct == 0:
                continue
            impact_plus = fn(+pct) - base
            impact_moins = fn(-pct) - base
            out.append({
                "facteur": label, "cle": key, "variation_pct": pct,
                "impact_plus": round(impact_plus, 2), "impact_moins": round(impact_moins, 2),
                "amplitude": round(abs(impact_plus) + abs(impact_moins), 2),
            })
        out.sort(key=lambda x: x["amplitude"], reverse=True)
        return out


class MoteurKPI:
    """Ratios de gestion standard (formules documentées, ISO 9001:2015 §9.1 / 9001:2026 —
    pilotage par indicateurs). Chaque KPI expose sa formule (traçabilité)."""

    @staticmethod
    def dso(creances: float, ca_annuel: float) -> float | None:
        """Délai Moyen de Paiement client (jours) = Créances / CA × 365."""
        if ca_annuel <= 0:
            return None
        return round(float(creances) / float(ca_annuel) * 365, 1)

    @staticmethod
    def bfr(creances: float, stocks: float, dettes_fournisseurs: float) -> float:
        """Besoin en Fonds de Roulement ≈ Créances + Stocks - Dettes fournisseurs."""
        return round(float(creances) + float(stocks) - float(dettes_fournisseurs), 2)

    @staticmethod
    def taux_recouvrement(encaisse: float, ca_facture: float) -> float | None:
        if ca_facture <= 0:
            return None
        return round(float(encaisse) / float(ca_facture) * 100, 1)


class MoteurOEE:
    """OEE / TRS (Taux de Rendement Synthétique) — définition standard :
    OEE = Disponibilité × Performance × Qualité.
    Disponibilité = temps de fonctionnement / temps ouvert ;
    Performance = (takt théorique × pièces produites) / temps de fonctionnement ;
    Qualité = pièces bonnes / pièces produites.
    Seuil « world-class » 85 % : convention industrielle usuelle (Dispo 90 % × Perf 95 % × Qual 99,5 %)."""

    @staticmethod
    def from_log(temps_ouvert_min: float, temps_arret_min: float, takt_theorique_min: float,
                 pieces_bonnes: float, pieces_rebut: float) -> dict:
        to, ta, takt, pb, pr = (float(x or 0) for x in
                                (temps_ouvert_min, temps_arret_min, takt_theorique_min, pieces_bonnes, pieces_rebut))
        if not all(math.isfinite(x) for x in (to, ta, takt, pb, pr)):
            raise ValueError("Les valeurs OEE doivent être finies.")
        if to <= 0:
            raise ValueError("Le temps ouvert doit être positif.")
        if ta < 0 or ta > to:
            raise ValueError("Les arrêts doivent être compris entre 0 et le temps ouvert.")
        if takt <= 0:
            raise ValueError("Le takt théorique doit être positif.")
        if pb < 0 or pr < 0:
            raise ValueError("Les pièces (bonnes et rebut) doivent être positives ou nulles.")
        produites = pb + pr
        dispo = (to - ta) / to
        tf = to - ta
        perf = (takt * produites / tf) if tf > 0 and produites > 0 else 0.0
        perf = min(perf, 1.0)
        qual = (pb / produites) if produites > 0 else 0.0
        oee = dispo * perf * qual
        return {"dispo_pct": round(dispo * 100, 2), "perf_pct": round(perf * 100, 2),
                "qual_pct": round(qual * 100, 2), "oee_pct": round(oee * 100, 2),
                "statut": "WORLD_CLASS" if oee >= 0.85 else ("BON" if oee >= 0.65 else ("FAIBLE" if oee >= 0.45 else "CRITIQUE"))}


class MoteurAsset:
    """Score heuristique de triage, non prédictif et à calibrer avec l'entreprise.

    L'intervalle fourni est calendaire entre correctifs, pas un MTBF (heures de fonctionnement
    indisponibles dans le modèle actuel). Ses coefficients sont des règles indicatives locales.
    """

    @staticmethod
    def sante(nb_correctives: int, intervalle_correctif_jours: float, mttr_heures: float) -> dict:
        nb, intervalle, mttr = int(nb_correctives or 0), float(intervalle_correctif_jours or 0), float(mttr_heures or 0)
        score = 100.0
        score -= min(40, nb * 8)                     # fréquence observée, sans probabilité de panne
        if intervalle > 0:
            score -= min(25, max(0, (90 - intervalle) * 0.25))  # proxy calendaire, à contextualiser
        score -= min(20, max(0, (mttr - 4) * 2))     # réparations longues pénalisent
        score = max(0, round(score, 1))
        return {"score_sante": score,
                "statut": "BON" if score >= 75 else ("SURVEILLER" if score >= 50 else "URGENT"),
                "recommandation": ("Maintenance préventive renforcée" if score < 50 else
                                   ("Planifier préventive rapprochée" if score < 75 else "Poursuivre le plan actuel"))}


class MoteurTakt:
    """Takt time = temps disponible / demande client (rythme synchro sur la demande)."""

    @staticmethod
    def takt(temps_ouvert_min: float, demande_pieces: float) -> dict:
        t, d = float(temps_ouvert_min or 0), float(demande_pieces or 0)
        if not (math.isfinite(t) and math.isfinite(d)):
            raise ValueError("Le temps disponible et la demande doivent être finis.")
        if t <= 0:
            raise ValueError("Le temps disponible doit être positif.")
        if d <= 0:
            raise ValueError("La demande doit être positive.")
        return {"takt_min_piece": round(t / d, 2),
                "pieces_capables_jour": round(t / (t / d), 0),
                "formule": "Takt = Temps disponible / Demande client"}


class MoteurCarbone:
    """Intensité carbone (Industrie 5.0 — durabilité). CO2 = kWh × facteur du réseau.
    Le facteur est PARAMÉTRABLE (settings 'facteur_co2_kg_kwh') : la valeur par défaut 0,5
    kgCO2e/kWh est un ORDRE DE GRANDEUR à faire valider par le régisseur (Base Carbone ADEME) —
    le facteur exact du réseau algérien ne peut pas être confirmé par ce logiciel."""

    @staticmethod
    def emissions(kwh: float, facteur_kgco2_kwh: float, gaz_m3: float = 0, facteur_gaz_kgco2_m3: float = 2.0) -> dict:
        k, f, g = float(kwh or 0), float(facteur_kgco2_kwh or 0), float(gaz_m3 or 0)
        fg = float(facteur_gaz_kgco2_m3 or 0)
        if not all(math.isfinite(x) for x in (k, f, g, fg)):
            raise ValueError("Les consommations et facteurs doivent être finis.")
        if k < 0 or f < 0 or g < 0 or fg < 0:
            raise ValueError("Les consommations et facteurs doivent être positifs ou nuls.")
        co2_kwh = k * f
        co2_gaz = g * fg
        return {"co2_electricite_kg": round(co2_kwh, 1), "co2_gaz_kg": round(co2_gaz, 1),
                "co2_total_kg": round(co2_kwh + co2_gaz, 1)}

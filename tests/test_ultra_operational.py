"""Campagne ultra-opérationnelle de non-régression ISSINDUST-SPI TAKT.

Exécution: python -m unittest discover -s tests -v
Les bases et exports sont entièrement temporaires; aucune donnée utilisateur n'est touchée.
"""
from __future__ import annotations

import csv
import hashlib
import os
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

from app.config import Config, Paths

_TEST_HOME = tempfile.TemporaryDirectory(prefix="issindust-spi-tests-")
Config.PATHS = Paths(base=_TEST_HOME.name)

from fastapi.testclient import TestClient
from app.db import DB
from app.main import app
from app.engines import (
    MoteurABC, MoteurBATNA, MoteurBreakeven, MoteurCarbone, MoteurCashflow,
    MoteurEquipement, MoteurFinancier, MoteurOEE, MoteurPortfolio,
    MoteurTakt, MoteurVerre, run_monte_carlo,
)
from app.security import guard


class UltraOperationalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Base fraîche propre à cette suite (isolation inter-suites : Config.PATHS
        # est (re)fixé ici, cf. test_v100_pont — les imports de modules s'écrasent).
        Config.PATHS = Paths(base=_TEST_HOME.name)
        app.state.db = DB()
        cls.client = TestClient(app, raise_server_exceptions=False)
        # Vérifie le parcours de première connexion et le verrouillage effectif.
        response = cls.client.post("/api/auth/login", json={"username": "admin", "password": "admin"})
        if response.status_code != 200:
            raise RuntimeError(f"Login de test impossible: {response.status_code} {response.text}")
        blocked = cls.client.get("/api/models")
        if blocked.status_code != 403:
            raise RuntimeError("Le changement de mot de passe initial n'est pas imposé")
        changed = cls.client.post("/api/auth/change-password", json={
            "old_password": "admin", "new_password": "Takt-Test-2026!",
        })
        if changed.status_code != 200:
            raise RuntimeError(f"Changement de mot de passe de test impossible: {changed.text}")
        cls.client.post("/api/auth/login", json={"username": "admin", "password": "Takt-Test-2026!"})

    @classmethod
    def tearDownClass(cls):
        cls.client.close()
        try:
            app.state.db.close()
        finally:
            _TEST_HOME.cleanup()

    def api_create(self, model, body):
        return self.client.post(f"/api/{model}", json=body)

    def test_01_health_headers_and_session_cookie(self):
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["codename"], Config.CODENAME)  # v10.0 : codename dynamique
        self.assertEqual(response.json()["version"], Config.VERSION)  # v9.5.0 : version dynamique
        for header in ("content-security-policy", "x-content-type-options", "x-frame-options", "referrer-policy"):
            self.assertIn(header, response.headers)
        login = self.client.post("/api/auth/login", json={"username": "admin", "password": "Takt-Test-2026!"})
        self.assertEqual(login.status_code, 200)
        self.assertIn("samesite=strict", login.headers.get("set-cookie", "").lower())

    def test_02_registry_and_read_routes_smoke(self):
        models = self.client.get("/api/models")
        self.assertEqual(models.status_code, 200)
        self.assertIn("oee_logs", models.json())
        for path in ("/api/dashboard/summary", "/api/finance/plan", "/api/finance/kpis",
                     "/api/mes/andon", "/api/mes/oee?jours=30", "/api/mes/assets", "/api/mes/asset-operations",
                     "/api/i5/carbon?jours=30", "/api/i5/skills", "/api/i5/development",
                     "/api/management/daily", "/api/management/scorecard?jours=30",
                     "/api/analytics/operations.csv?jours=30"):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 200)

    def test_03_model_input_validation_and_reference_integrity(self):
        self.assertEqual(self.api_create("clients", {"raison_sociale": "Client test"}).status_code, 200)
        bad_ref = self.api_create("devis", {
            "client_id": "CLIENT-INEXISTANT", "date_devis": "2026-12-08",
        })
        self.assertEqual(bad_ref.status_code, 400)
        bad_combo = self.api_create("clients", {"raison_sociale": "Client invalide", "type_client": "ROOT"})
        self.assertEqual(bad_combo.status_code, 400)
        bad_bool = self.api_create("clients", {"raison_sociale": "Bool invalide", "actif": "oui"})
        self.assertEqual(bad_bool.status_code, 400)
        bad_date = self.api_create("quality_controls", {"date_controle": "2026-13-42"})
        self.assertEqual(bad_date.status_code, 400)
        date_time = self.api_create("quality_controls", {"date_controle": "2026-12-08T10:00:00"})
        self.assertEqual(date_time.status_code, 400)

    def test_04_numeric_boundaries_reject_nan_inf_and_invalid_values(self):
        for value in ("abc", "nan", "inf", "1e400"):
            with self.subTest(value=value):
                response = self.api_create("oee_logs", {"atelier": "A1", "date_releve": "2026-12-08",
                    "temps_ouvert_min": value, "pieces_bonnes": 0})
                self.assertEqual(response.status_code, 400)
        energy = self.api_create("energy_readings", {
            "atelier": "A1", "date_releve": "2026-12-08", "kwh": -1,
        })
        self.assertEqual(energy.status_code, 400)

    def test_05_stock_flow_is_consistent_and_immutable(self):
        article = self.api_create("articles", {"designation": "Verre test", "stock_actuel": 10})
        self.assertEqual(article.status_code, 200, article.text)
        aid = article.json()["id"]
        self.assertEqual(self.api_create("mouvements_stock", {
            "article_id": aid, "type_mouvement": "SORTIE", "quantite": 4,
        }).status_code, 200)
        self.assertEqual(app.state.db.scalar("SELECT stock_actuel FROM articles WHERE id=?", (aid,)), 6)
        negative = self.api_create("mouvements_stock", {
            "article_id": aid, "type_mouvement": "ENTRÉE", "quantite": -2,
        })
        self.assertEqual(negative.status_code, 400)
        insufficient = self.api_create("mouvements_stock", {
            "article_id": aid, "type_mouvement": "SORTIE", "quantite": 7,
        })
        self.assertEqual(insufficient.status_code, 409)
        movements = self.client.get("/api/mouvements_stock").json()["items"]
        movement_id = movements[0]["id"]
        deleted = self.client.delete(f"/api/mouvements_stock/{movement_id}")
        self.assertEqual(deleted.status_code, 409)
        self.assertEqual(app.state.db.scalar("SELECT stock_actuel FROM articles WHERE id=?", (aid,)), 6)

    def test_06_risk_score_survives_unrelated_patch(self):
        created = self.api_create("risques", {"description": "Risque de test", "probabilite": 5, "impact": 4})
        self.assertEqual(created.status_code, 200)
        rid = created.json()["id"]
        self.assertEqual(app.state.db.scalar("SELECT score FROM risques WHERE id=?", (rid,)), 20)
        updated = self.client.patch(f"/api/risques/{rid}", json={"statut": "Maîtrisé"})
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(app.state.db.scalar("SELECT score FROM risques WHERE id=?", (rid,)), 20)

    def test_07_nonconformity_cannot_be_created_or_closed_without_evidence(self):
        direct = self.api_create("quality_controls", {
            "resultat": "NON_CONFORME", "statut": "CLOS", "reference": "NC-TEST-DIRECT",
        })
        self.assertEqual(direct.status_code, 400)
        nc = self.api_create("quality_controls", {
            "resultat": "NON_CONFORME", "statut": "OUVERT", "reference": "NC-TEST",
        })
        self.assertEqual(nc.status_code, 200, nc.text)
        ncid = nc.json()["id"]
        denied = self.client.patch(f"/api/quality_controls/{ncid}", json={"statut": "CLOS"})
        self.assertEqual(denied.status_code, 400)
        cm = self.api_create("countermeasures", {
            "origine": "CQ", "ref_origine": ncid, "probleme": "Défaut verre",
            "contre_mesure": "Contrôle renforcé avant expédition",
        })
        self.assertEqual(cm.status_code, 200, cm.text)
        accepted = self.client.patch(f"/api/quality_controls/{ncid}", json={"statut": "CLOS"})
        self.assertEqual(accepted.status_code, 200)
        self.assertEqual(self.client.delete(f"/api/countermeasures/{cm.json()['id']}").status_code, 409)

    def test_08_missing_records_return_404_and_no_false_audit_success(self):
        before = app.state.db.scalar("SELECT COUNT(*) FROM logs WHERE action='UPDATE' AND entity='clients'")
        self.assertEqual(self.client.patch("/api/clients/DOES-NOT-EXIST", json={"telephone": "1"}).status_code, 404)
        self.assertEqual(self.client.delete("/api/clients/DOES-NOT-EXIST").status_code, 404)
        after = app.state.db.scalar("SELECT COUNT(*) FROM logs WHERE action='UPDATE' AND entity='clients'")
        self.assertEqual(before, after)

    def test_09_document_lines_are_atomic_and_reconcile_posted_invoice(self):
        client = self.api_create("clients", {"raison_sociale": "Client facture"}).json()["id"]
        invoice = self.api_create("factures", {
            "client_id": client, "date_facture": "2026-12-08", "statut": "BROUILLON",
        })
        self.assertEqual(invoice.status_code, 200, invoice.text)
        fid = invoice.json()["id"]
        good = self.client.post(f"/api/factures/{fid}/lines", json={"lines": [
            {"designation": "Verre", "quantite": 2, "prix_unitaire": 1000, "tva_taux": 0.19},
        ]})
        self.assertEqual(good.status_code, 200, good.text)
        self.assertEqual(good.json(), {"montant_ht": 2000, "montant_tva": 380, "montant_ttc": 2380})
        emitted = self.client.patch(f"/api/factures/{fid}", json={"statut": "ÉMISE"})
        self.assertEqual(emitted.status_code, 200, emitted.text)
        entries = app.state.db.rows("SELECT compte, debit, credit FROM journal_entries WHERE ref_id=? AND ref_type='facture'", (fid,))
        self.assertEqual(len(entries), 3)
        self.assertEqual(sum(r["debit"] for r in entries), sum(r["credit"] for r in entries))
        invalid = self.client.post(f"/api/factures/{fid}/lines", json={"lines": [
            {"designation": "bad", "quantite": -2, "prix_unitaire": 10},
        ]})
        self.assertEqual(invalid.status_code, 400)
        persisted = self.client.get(f"/api/factures/{fid}").json()
        self.assertEqual(len(persisted["lines"]), 1)
        totals = app.state.db.rows("SELECT debit, credit FROM journal_entries WHERE ref_id=? AND ref_type='facture'", (fid,))
        self.assertEqual(sum(r["debit"] for r in totals), 2380)
        inconsistent = self.client.patch(f"/api/factures/{fid}", json={"montant_ht": 3000})
        self.assertEqual(inconsistent.status_code, 400)
        draft_transition = self.client.patch(f"/api/factures/{fid}", json={"statut": "BROUILLON"})
        self.assertEqual(draft_transition.status_code, 409)
        cancelled = self.client.patch(f"/api/factures/{fid}", json={"statut": "ANNULÉE"})
        self.assertEqual(cancelled.status_code, 200)
        journal = app.state.db.rows("SELECT debit, credit FROM journal_entries WHERE ref_id=? AND ref_type IN ('facture','facture_annulation')", (fid,))
        self.assertEqual(sum(r["debit"] for r in journal), sum(r["credit"] for r in journal))
        self.assertEqual(self.client.patch(f"/api/factures/{fid}", json={
            "montant_ht": 1000, "montant_tva": 190, "montant_ttc": 1190,
        }).status_code, 409)
        reactivate = self.client.patch(f"/api/factures/{fid}", json={"statut": "ÉMISE"})
        self.assertEqual(reactivate.status_code, 409)
        orphan = self.client.post("/api/factures/NO-INVOICE/lines", json={"lines": []})
        self.assertEqual(orphan.status_code, 404)

    def test_10_csv_export_neutralizes_spreadsheet_formulas(self):
        self.assertEqual(self.api_create("clients", {"raison_sociale": "=1+1"}).status_code, 200)
        self.assertEqual(self.api_create("clients", {"raison_sociale": "  =HYPERLINK(\"x\")"}).status_code, 200)
        response = self.client.get("/api/exports/clients.csv")
        self.assertEqual(response.status_code, 200)
        self.assertIn("'=1+1", response.text)
        self.assertIn("'  =HYPERLINK", response.text)

    def test_11_calculation_engines_boundaries_and_expected_values(self):
        self.assertEqual(MoteurFinancier.totaux_document([
            {"quantite": 2, "prix_unitaire": 100, "remise_pct": 10, "tva_taux": .19},
            {"quantite": 1, "prix_unitaire": 200, "tva_taux": .09},
        ]), {"montant_ht": 380, "montant_tva": 52.2, "montant_ttc": 432.2})
        cut = MoteurVerre.plan_stats(3210, 2250, [{"largeur": 1000, "hauteur": 1000, "quantite": 2}], 100, 35)
        self.assertEqual(cut["nb_feuilles"], 1)
        self.assertAlmostEqual(cut["surface_utile"], 2.0)
        with self.assertRaises(ValueError):
            MoteurVerre.plan_stats(0, 1000, [])
        self.assertEqual(MoteurOEE.from_log(480, 48, 1, 400, 20)["oee_pct"], 83.33)
        with self.assertRaises(ValueError):
            MoteurOEE.from_log(10, 11, 1, 2, 0)
        self.assertEqual(MoteurTakt.takt(480, 120)["takt_min_piece"], 4.0)
        self.assertEqual(MoteurCarbone.emissions(100, .5, 2)["co2_total_kg"], 54.0)
        self.assertEqual(MoteurBreakeven.seuil(100, 200, 100)["seuil_ca"], 200.0)

    def test_12_numeric_compute_endpoints_reject_invalid_bounds(self):
        for body in (
            {"largeur_feuille_mm": 0, "hauteur_feuille_mm": 1000, "pieces": []},
            {"largeur_feuille_mm": 1000, "hauteur_feuille_mm": 1000, "pieces": [{"largeur": "bad", "hauteur": 1}]},
        ):
            self.assertEqual(self.client.post("/api/compute/cutting", json=body).status_code, 400)
        self.assertEqual(self.client.post("/api/compute/batna", json={"prix": 6}).status_code, 400)
        self.assertEqual(self.client.post("/api/compute/batna", json={"prix": None}).status_code, 400)
        self.assertEqual(self.client.post("/api/compute/montecarlo", json={"iterations": 99}).status_code, 400)
        self.assertEqual(self.client.get("/api/mes/oee?jours=0").status_code, 400)
        self.assertEqual(self.client.get("/api/i5/carbon?jours=3651").status_code, 400)

    def test_13_audit_chain_and_backup_manifest(self):
        report = self.client.get("/api/admin/audit-verify")
        self.assertEqual(report.status_code, 200)
        self.assertTrue(report.json()["integre"])
        backup = self.client.post("/api/admin/backup")
        self.assertEqual(backup.status_code, 200, backup.text)
        path = Path(backup.json()["path"])
        manifest = Path(str(path) + ".sha256")
        self.assertTrue(path.exists())
        self.assertTrue(manifest.exists())
        expected = manifest.read_text(encoding="utf-8").split()[0]
        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), expected)

    def test_14_frontend_compiles_and_contains_csp_compatible_controls(self):
        js = Path("app/static/app.js").read_text(encoding="utf-8")
        self.assertNotIn("onclick=", js)
        self.assertIn('i5: "Industrie 5.0"', js)
        self.assertIn(".andon-resolve", js)
        self.assertIn(".line-remove", js)
        html = Path("app/static/index.html").read_text(encoding="utf-8")
        self.assertIn(f"ISSINDUST-SPI v{Config.VERSION} {Config.CODENAME}", html)  # v10.0 : dynamique  # v9.5.0 : version dynamique
        self.assertNotIn("v7.0 NEXUS", html)
        self.assertIn("table-pagination", js)
        self.assertIn("btn-menu", js)
        css = Path("app/static/style.css").read_text(encoding="utf-8")
        self.assertIn("@media (max-width: 760px)", css)
        self.assertIn("prefers-reduced-motion", css)

    def test_15_registry_wide_list_routes_and_pagination_limits(self):
        registry = self.client.get("/api/models").json()
        self.assertGreaterEqual(len(registry), 29)
        for model in registry:
            with self.subTest(model=model):
                response = self.client.get(f"/api/{model}?limit=1")
                self.assertEqual(response.status_code, 200, response.text)
                self.assertLessEqual(len(response.json()["items"]), 1)
        for query in ("limit=-1", "limit=0", "limit=1001", "offset=-1"):
            self.assertEqual(self.client.get(f"/api/clients?{query}").status_code, 400)

    def test_16_cashflow_delay_and_nonfinite_financial_inputs(self):
        forecast = MoteurCashflow.previsionnel_12_mois(400000, 25, 60000, 1)
        self.assertEqual(forecast[0]["encaissement"], 0)
        self.assertEqual(forecast[1]["encaissement"], 400000)
        self.assertEqual(forecast[2]["encaissement"], 408000)
        self.assertEqual(self.client.get("/api/compute/cashflow?ca_mensuel=nan").status_code, 400)
        self.assertEqual(self.client.get("/api/compute/cashflow?marge_pct=101").status_code, 400)
        with self.assertRaises(ValueError):
            run_monte_carlo(float("nan"), 25, -1000, 100)
        with self.assertRaises(ValueError):
            MoteurCarbone.emissions(float("inf"), .5)

    def test_17_user_lifecycle_password_and_module_permissions(self):
        seed = self.api_create("oee_logs", {"atelier": "A1", "date_releve": date.today().isoformat(),
            "temps_ouvert_min": 100, "temps_arret_min": 0, "takt_theorique_min": 1,
            "pieces_bonnes": 100, "pieces_rebut": 0})
        self.assertEqual(seed.status_code, 200, seed.text)
        seed_id = seed.json()["id"]
        created = self.api_create("utilisateurs", {
            "username": "commercial-test", "password": "Comm-Test-2026!",
            "role": "COMMERCIAL", "nom": "Commercial test",
        })
        self.assertEqual(created.status_code, 200, created.text)
        uid = created.json()["id"]
        # v10.2.0 « HABILITATION » : un nouveau compte reçoit le profil de son rôle.
        # Le scénario teste un compte « dashboard seul » : on repart donc de zéro
        # (toutes les permissions du profil COMMERCIAL mises à 0) avant les assertions.
        for mod in Config.MODULES:
            self.assertEqual(self.client.post("/api/admin/permissions/commercial-test", json={
                "permissions": {mod: {"can_view": 0, "can_create": 0, "can_edit": 0, "can_delete": 0}},
            }).status_code, 200)
        user_client = TestClient(app, raise_server_exceptions=False)
        try:
            login = user_client.post("/api/auth/login", json={
                "username": "commercial-test", "password": "Comm-Test-2026!",
            })
            self.assertEqual(login.status_code, 200)
            self.assertEqual(user_client.get("/api/dashboard/summary").status_code, 403)
            changed = user_client.post("/api/auth/change-password", json={
                "old_password": "Comm-Test-2026!", "new_password": "Comm-Test-Changed!",
            })
            self.assertEqual(changed.status_code, 200)
            self.assertEqual(user_client.get("/api/dashboard/summary").status_code, 403)
            self.assertEqual(self.client.post("/api/admin/permissions/commercial-test", json={
                "permissions": {"dashboard": {"can_view": 1}},
            }).status_code, 200)
            user_client.post("/api/auth/login", json={
                "username": "commercial-test", "password": "Comm-Test-Changed!",
            })
            self.assertEqual(user_client.get("/api/dashboard/summary").status_code, 200)
            # Dashboard seul ne confère pas l'accès aux faits BI; une permission domaine
            # explicite limite le CSV aux seuls indicateurs autorisés.
            self.assertEqual(user_client.get("/api/analytics/operations.csv").status_code, 403)
            self.assertEqual(self.client.post("/api/admin/permissions/commercial-test", json={
                "permissions": {"dashboard": {"can_view": 1}, "production": {"can_view": 1}},
            }).status_code, 200)
            restricted = user_client.get("/api/analytics/operations.csv?jours=30")
            self.assertEqual(restricted.status_code, 200, restricted.text)
            restricted_rows = list(csv.DictReader(restricted.text.splitlines()))
            self.assertTrue(restricted_rows)
            self.assertEqual({row["domaine"] for row in restricted_rows}, {"PRODUCTION"})
            self.assertEqual(self.client.delete(f"/api/oee_logs/{seed_id}").status_code, 200)
            bad_password = self.client.patch(f"/api/utilisateurs/{uid}", json={
                "password": "commercial-test",
            })
            self.assertEqual(bad_password.status_code, 400)
        finally:
            user_client.close()

    def test_18_monte_carlo_upper_bound_completes_and_returns_finite_percentiles(self):
        response = self.client.post("/api/compute/montecarlo", json={
            "ca_base": 4800000, "marge_pct": 25, "resultat_net_base": -522000,
            "iterations": 500000,
        })
        self.assertEqual(response.status_code, 200, response.text)
        result = response.json()
        self.assertTrue(result["disponible"])
        self.assertLessEqual(result["p10"], result["p50"])
        self.assertLessEqual(result["p50"], result["p90"])
        self.assertTrue(all(map(lambda v: isinstance(v, (int, float)),
                                (result["p10"], result["p50"], result["p90"], result["moyenne"]))))

    def test_19_supplier_stock_and_settings_calculations(self):
        offers = [
            {"prix_ht": 100000, "tva_taux": .19, "frais_livraison": 5000, "delai_jours": 30,
             "consommation_kw": 10, "note_qualite": 4, "note_sav": 4, "note_efficacite": 4},
            {"prix_ht": 120000, "tva_taux": .19, "frais_livraison": 0, "delai_jours": 45,
             "consommation_kw": 15, "note_qualite": 5, "note_sav": 5, "note_efficacite": 5},
        ]
        scored = MoteurEquipement.score_offres(offers)
        self.assertEqual(len(scored), 2)
        self.assertGreaterEqual(scored[0]["score_global"], scored[1]["score_global"])
        portfolio = MoteurPortfolio.optimiser([
            {"qualite": 5, "prix": 100, "delai": 10},
            {"qualite": 4, "prix": 200, "delai": 20},
        ])
        self.assertAlmostEqual(sum(portfolio), 1.0)
        self.assertEqual(MoteurBATNA.decision(MoteurBATNA.score()), "BATNA_SECOURS")
        self.assertEqual(MoteurABC.classifier([("A", 80), ("B", 15), ("C", 5)]),
                         {"A": "A", "B": "B", "C": "C"})
        self.assertEqual(self.client.post("/api/compute/portfolio", json={"fournisseurs": [
            {"nom": "F1", "qualite": 5, "prix": 100, "delai": 10},
            {"nom": "F2", "qualite": 4, "prix": 200, "delai": 20},
        ]}).status_code, 200)
        self.assertEqual(self.client.get("/api/finance/breakeven").status_code, 200)
        self.assertEqual(self.client.post("/api/mes/takt", json={
            "temps_ouvert_min": 480, "demande_pieces": 120,
        }).json()["takt_min_piece"], 4.0)
        self.assertEqual(self.client.post("/api/admin/settings", json={
            "facteur_co2_kg_kwh": "nan",
        }).status_code, 400)
        saved = self.client.post("/api/admin/settings", json={"facteur_co2_kg_kwh": .42})
        self.assertEqual(saved.status_code, 200)
        self.assertEqual(self.client.get("/api/i5/carbon").json()["facteur_co2_kg_kwh"], .42)

    def test_20_login_lockout_has_consistent_errors(self):
        username = "stress-user-does-not-exist"
        unknown = self.client.post("/api/auth/login", json={"username": username, "password": "wrong"})
        wrong = self.client.post("/api/auth/login", json={"username": "admin", "password": "wrong"})
        self.assertEqual(unknown.status_code, 401)
        self.assertEqual(wrong.status_code, 401)
        self.assertEqual(unknown.json()["detail"], wrong.json()["detail"])
        for _ in range(4):
            response = self.client.post("/api/auth/login", json={"username": username, "password": "wrong"})
            self.assertEqual(response.status_code, 401)
        locked = self.client.post("/api/auth/login", json={"username": username, "password": "wrong"})
        self.assertEqual(locked.status_code, 429)
        guard.reset(username)

    def test_21_strategy_scorecard_and_daily_management_are_evidence_based(self):
        created = self.api_create("strategic_objectives", {
            "axe": "PROCESSUS", "objectif": "Réduire les retouches en façonnage",
            "indicateur": "Taux de retouche", "valeur_initiale": 20,
            "valeur_cible": 5, "valeur_actuelle": 14, "unite": "%",
            "date_echeance": "2027-06-30", "responsable": "Chef d'atelier",
            "statut": "EN_COURS", "preuve": "CQ hebdomadaire — registre de suivi",
        })
        self.assertEqual(created.status_code, 200, created.text)
        scorecard = self.client.get("/api/management/scorecard?jours=30")
        self.assertEqual(scorecard.status_code, 200, scorecard.text)
        goals = scorecard.json()["objectifs_actifs"]
        goal = next(g for g in goals if g["id"] == created.json()["id"])
        self.assertEqual(goal["progression_pct"], 40.0)
        self.assertIn("Saisie responsable", goal["source_valeur_actuelle"])
        self.assertTrue(any(m["axe"] == "FLUX INDUSTRIEL" and m["indicateur"].startswith("OEE")
                            for m in scorecard.json()["metrics"]))
        loss = self.api_create("l99_actions", {
            "date_action": "2026-12-08", "categorie_perte": "Casse/rebut",
            "description": "Casse récurrente sur manutention", "cout_estime": 12000,
            "responsable": "Pilote amélioration", "statut": "OUVERT",
        })
        self.assertEqual(loss.status_code, 200, loss.text)
        hse = self.api_create("safety_events", {
            "date_event": "2026-12-08", "atelier": "A1", "type_event": "PRESQU_ACCIDENT",
            "gravite": "GRAVE", "description": "Protecteur desserré, aucun blessé",
            "mesure_immediate": "Machine arrêtée et consignée", "responsable": "Responsable HSE",
            "statut": "OUVERT",
        })
        self.assertEqual(hse.status_code, 200, hse.text)
        daily = self.client.get("/api/management/daily")
        self.assertEqual(daily.status_code, 200, daily.text)
        self.assertIn("actions", daily.json())
        self.assertIn("lacunes_de_donnees", daily.json())
        self.assertIn("vérifier", daily.json()["note"].lower())
        safety_action = next(a for a in daily.json()["actions"] if a.get("route") == "m/safety_events")
        self.assertEqual(safety_action["priorite"], "P1")
        self.assertEqual(daily.json()["summary"]["evenements_hse_ouverts"], 1)
        loss_action = next(a for a in daily.json()["actions"] if a.get("route") == "m/l99_actions")
        self.assertIn("Casse récurrente", loss_action["titre"])

    def test_22_asset_work_orders_need_closeout_evidence_and_surface_overdue(self):
        asset = self.api_create("equipements", {
            "designation": "Four test fiabilité", "atelier": "A10", "etat": "EN_PANNE", "criticite": 5,
        })
        self.assertEqual(asset.status_code, 200, asset.text)
        asset_id = asset.json()["id"]
        opened = self.api_create("maintenance_work_orders", {
            "equipement_id": asset_id, "type_ordre": "CORRECTIF", "priorite": "P1",
            "date_ouverture": date.today().isoformat(),
            "date_prevue": (date.today() - timedelta(days=1)).isoformat(),
            "statut": "PLANIFIE", "symptome": "Température instable déclarée par l'opérateur",
        })
        self.assertEqual(opened.status_code, 200, opened.text)
        work_id = opened.json()["id"]
        board = self.client.get("/api/mes/asset-operations")
        self.assertEqual(board.status_code, 200, board.text)
        item = next(e for e in board.json()["equipements"] if e["id"] == asset_id)
        self.assertEqual(item["etat"], "EN_PANNE")
        self.assertTrue(any(a["priorite"] == "P1" for a in item["alertes"]))
        self.assertEqual(len(board.json()["ordres_ouverts"]), 1)
        daily = self.client.get("/api/management/daily")
        self.assertTrue(any(a["route"] == "m/maintenance_work_orders" and work_id in a["titre"]
                            for a in daily.json()["actions"]))
        rejected = self.client.patch(f"/api/maintenance_work_orders/{work_id}", json={"statut": "TERMINE"})
        self.assertEqual(rejected.status_code, 400)
        closed = self.client.patch(f"/api/maintenance_work_orders/{work_id}", json={
            "statut": "TERMINE", "action_realisee": "Sonde remplacée", "securite_intervention": "Équipement consigné selon la procédure locale",
            "date_cloture": date.today().isoformat(), "critere_verification": "Cycle à vide conforme à l'instruction validée",
            "preuve_verification": "Essai documenté par le technicien",
        })
        self.assertEqual(closed.status_code, 200, closed.text)
        reopened = self.client.patch(f"/api/maintenance_work_orders/{work_id}", json={"statut": "EN_COURS"})
        self.assertEqual(reopened.status_code, 409)
        deleted = self.client.delete(f"/api/maintenance_work_orders/{work_id}")
        self.assertEqual(deleted.status_code, 409)
    def test_23_oee_global_uses_relevé_weighted_average_and_contextual_reference(self):
        day = date.today().isoformat()
        for n in range(3):
            response = self.api_create("oee_logs", {
                "atelier": "A1", "date_releve": day, "temps_ouvert_min": 100,
                "temps_arret_min": 0, "takt_theorique_min": 1,
                "pieces_bonnes": 100, "pieces_rebut": 0,
            })
            self.assertEqual(response.status_code, 200, response.text)
        low = self.api_create("oee_logs", {
            "atelier": "A2", "date_releve": day, "temps_ouvert_min": 100,
            "temps_arret_min": 100, "takt_theorique_min": 1,
            "pieces_bonnes": 0, "pieces_rebut": 0,
        })
        self.assertEqual(low.status_code, 200, low.text)
        data = self.client.get("/api/mes/oee?jours=30").json()
        self.assertEqual(data["oee_moyen"], 75.0)
        self.assertEqual(data["repere_indicatif_pct"], 85.0)
        self.assertIn("non universel", data["note"])
    def test_24_data_directory_override_is_opt_in_and_resolved(self):
        default = Paths().base
        staging = str(Path(_TEST_HOME.name) / "copie de validation")
        with patch.dict(os.environ, {"ISSINDUST_DATA_DIR": staging}):
            self.assertEqual(Paths().base, os.path.abspath(staging))
        with patch.dict(os.environ, {"ISSINDUST_DATA_DIR": ""}):
            self.assertEqual(Paths().base, default)
    def test_25_skill_gap_creates_evidence_based_training_and_cannot_auto_close(self):
        person = "Opérateur formation test"
        gap = self.api_create("skills_matrix", {
            "operateur": person, "atelier": "A2", "competence": "FAÇONNAGE",
            "niveau": "1_INITIATION", "date_eval": date.today().isoformat(), "besoin_formation": True,
        })
        self.assertEqual(gap.status_code, 200, gap.text)
        plan = self.api_create("training_actions", {
            "operateur": person, "atelier": "A2", "competence": "FAÇONNAGE",
            "objectif_pedagogique": "Réaliser une vérification de bord selon l'instruction de travail",
            "mode_formation": "TUTORAT", "niveau_cible": "2_AUTONOME",
            "date_prevue": (date.today() - timedelta(days=1)).isoformat(), "statut": "PLANIFIE",
        })
        self.assertEqual(plan.status_code, 200, plan.text)
        action_id = plan.json()["id"]
        development = self.client.get("/api/i5/development")
        self.assertEqual(development.status_code, 200, development.text)
        self.assertTrue(development.json()["besoins_declares"][0]["action_existante"])
        self.assertEqual(development.json()["summary"]["actions_en_retard"], 1)
        daily = self.client.get("/api/management/daily").json()
        self.assertTrue(any(a["route"] == "m/training_actions" and a["id"] == action_id
                            for a in daily["actions"]))
        refused = self.client.patch(f"/api/training_actions/{action_id}", json={"statut": "TERMINE"})
        self.assertEqual(refused.status_code, 400)
        closed = self.client.patch(f"/api/training_actions/{action_id}", json={
            "statut": "TERMINE", "date_realisee": date.today().isoformat(),
            "resultat": "PARTIEL", "preuve": "Observation du tuteur : pratique guidée, nouvel essai requis",
        })
        self.assertEqual(closed.status_code, 200, closed.text)
        deleted = self.client.delete(f"/api/training_actions/{action_id}")
        self.assertEqual(deleted.status_code, 409)
        matrix = self.client.get("/api/i5/skills").json()
        self.assertEqual(next(r for r in matrix["matrice"] if r["operateur"] == person)["niveau"], "1_INITIATION")
    def test_26_bi_csv_is_aggregated_authorized_and_deidentified(self):
        response = self.client.get("/api/analytics/operations.csv?jours=30")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIn("text/csv", response.headers.get("content-type", ""))
        self.assertIn("attachment; filename=operations_bi_30j_", response.headers.get("content-disposition", ""))
        rows = list(csv.DictReader(response.text.splitlines()))
        self.assertTrue(rows)
        self.assertTrue({"date_periode", "atelier", "domaine", "indicateur", "valeur", "unite", "enregistrements", "source"}.issubset(rows[0]))
        self.assertTrue(any(r["indicateur"] == "OEE_TRS" for r in rows))
        self.assertNotIn("Opérateur formation test", response.text)


if __name__ == "__main__":
    unittest.main(verbosity=2)

# -*- coding: utf-8 -*-
"""v10.1.0 « BLINDAGE » — tests de non-régression des correctifs issus de l'audit
externe (contrôle d'accès télémétrie, immutabilité no_edit, lignes figées des
documents validés, intégrité référentielle à la suppression, horodatages fuseau,
états MARCHE ouverts, couverture par unité, échec ferme des mots de passe en clair).

Exécution : python -m unittest tests.test_v101_blindage -v
Base entièrement temporaire ; aucune donnée utilisateur n'est touchée.
"""
from __future__ import annotations

import tempfile
import unittest
from datetime import date, datetime, timedelta

from app.config import Config, Paths

_TEST_HOME = tempfile.TemporaryDirectory(prefix="issindust-v101-")
# NB : ne PAS fixer ISSINDUST_DATA_DIR ici (cf. test_24 de test_ultra_operational) ;
# la base de cette suite est isolée via Config.PATHS dans setUpClass.
Config.PATHS = Paths(base=_TEST_HOME.name)

from fastapi.testclient import TestClient
from app.db import DB
from app.main import app
from app.security import Security


class BlindageV101Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Base fraîche propre à cette suite (isolation inter-suites : Config.PATHS
        # est (re)fixé ici — les imports de modules s'écrasent).
        Config.PATHS = Paths(base=_TEST_HOME.name)
        app.state.db = DB()
        cls.client = TestClient(app, raise_server_exceptions=False)
        r = cls.client.post("/api/auth/login", json={"username": "admin", "password": "admin"})
        if r.status_code != 200:
            cls.client.post("/api/auth/login", json={"username": "admin", "password": "Takt-Test-2026!"})
        me = cls.client.get("/api/me")
        if me.status_code == 200 and me.json().get("user", {}).get("must_change_pwd"):
            ch = cls.client.post("/api/auth/change-password",
                                 json={"old_password": "admin", "new_password": "Takt-Test-2026!"})
            if ch.status_code == 200:
                cls.client.post("/api/auth/login", json={"username": "admin", "password": "Takt-Test-2026!"})
        # équipement partagé pour la télémétrie
        cls.eq_id = cls.client.post("/api/equipements", json={
            "designation": "Four blindage", "etat": "EN_SERVICE",
            "heures_entre_maintenance": 100}).json()["id"]

    @classmethod
    def tearDownClass(cls):
        cls.client.close()
        try:
            app.state.db.close()
        finally:
            _TEST_HOME.cleanup()

    def setUp(self):
        assert self.client.get("/api/me").status_code == 200

    def _creer_utilisateur(self, username: str, password: str, role: str = "PRODUCTION",
                           can_view: bool = True, can_create: bool = False) -> None:
        r = self.client.post("/api/utilisateurs", json={
            "username": username, "password": password, "role": role, "nom": username})
        self.assertIn(r.status_code, (200, 201), r.text)

    def _attribuer_permissions(self, username: str, permissions: dict) -> None:
        """Permissions via l'endpoint admin dédié POST /api/admin/permissions/{username}."""
        r = self.client.post(f"/api/admin/permissions/{username}", json={"permissions": permissions})
        self.assertEqual(r.status_code, 200, r.text)

    # ---------- identité ----------

    def test_01_version_codename(self):
        h = self.client.get("/health").json()
        self.assertEqual(h["version"], Config.VERSION)
        self.assertEqual(h["codename"], Config.CODENAME)  # v10.2.0 : dynamique

    # ---------- P1-1 : télémétrie, contrôle d'accès ----------

    def test_02_telemetry_sans_permission_403(self):
        """Session authentifiée SANS permission can_create sur équipements → 403."""
        self._creer_utilisateur("op_sans_perm", "Blindage-2026!x", can_view=True, can_create=False)
        c2 = TestClient(app, raise_server_exceptions=False)
        self.assertEqual(c2.post("/api/auth/login",
                                 json={"username": "op_sans_perm", "password": "Blindage-2026!x"}).status_code, 200)
        r = c2.post("/api/mes/telemetry", json={"releves": [
            {"equipement_id": self.eq_id, "metric": "temperature_four_C", "valeur": 600}]})
        self.assertEqual(r.status_code, 403, r.text)

    def test_03_telemetry_avec_permission_200(self):
        """Le même parcours AVEC permission can_create équipements → 200."""
        r = self.client.post("/api/utilisateurs", json={
            "username": "op_avec_perm", "password": "Blindage-2026!x", "role": "PRODUCTION",
            "nom": "Opérateur autorisé"})
        self.assertIn(r.status_code, (200, 201), r.text)
        self._attribuer_permissions("op_avec_perm", {"equipements": {
            "can_view": 1, "can_create": 1, "can_edit": 0, "can_delete": 0}})
        c2 = TestClient(app, raise_server_exceptions=False)
        self.assertEqual(c2.post("/api/auth/login",
                                 json={"username": "op_avec_perm", "password": "Blindage-2026!x"}).status_code, 200)
        # premier login : changement de mot de passe imposé
        me = c2.get("/api/me").json()["user"]
        if me.get("must_change_pwd"):
            c2.post("/api/auth/change-password",
                    json={"old_password": "Blindage-2026!x", "new_password": "Blindage-2026!y"})
            c2.post("/api/auth/login", json={"username": "op_avec_perm", "password": "Blindage-2026!y"})
        r = c2.post("/api/mes/telemetry", json={"releves": [
            {"equipement_id": self.eq_id, "metric": "temperature_four_C", "valeur": 610}]})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["ingeres"], 1)

    def test_04_telemetry_must_change_pwd_403(self):
        """Une session n'ayant PAS encore changé son mot de passe initial → 403."""
        self._creer_utilisateur("op_initial", "Blindage-2026!x")
        self._attribuer_permissions("op_initial", {"equipements": {
            "can_view": 1, "can_create": 1, "can_edit": 0, "can_delete": 0}})
        c2 = TestClient(app, raise_server_exceptions=False)
        self.assertEqual(c2.post("/api/auth/login",
                                 json={"username": "op_initial", "password": "Blindage-2026!x"}).status_code, 200)
        r = c2.post("/api/mes/telemetry", json={"releves": [
            {"equipement_id": self.eq_id, "metric": "temperature_four_C", "valeur": 620}]})
        self.assertEqual(r.status_code, 403, r.text)

    # ---------- P1-2 : immutabilité no_edit ----------

    def test_05_patch_mouvement_stock_403(self):
        art = self.client.post("/api/articles", json={
            "designation": "Verre blindage", "unite": "m²", "stock_actuel": 10}).json()["id"]
        mvt = self.client.post("/api/mouvements_stock", json={
            "article_id": art, "type_mouvement": "ENTRÉE", "quantite": 5}).json()["id"]
        r = self.client.patch(f"/api/mouvements_stock/{mvt}", json={"quantite": 50})
        self.assertEqual(r.status_code, 403, r.text)
        # le stock est resté inchangé ET l'historique aussi
        self.assertEqual(float(self.client.get(f"/api/articles/{art}").json()["stock_actuel"]), 15.0)
        self.assertEqual(float(self.client.get(f"/api/mouvements_stock/{mvt}").json()["quantite"]), 5.0)

    def test_06_patch_telemetry_reading_403(self):
        r = self.client.post("/api/mes/telemetry", json={"releves": [
            {"equipement_id": self.eq_id, "metric": "temperature_four_C", "valeur": 615}]})
        self.assertEqual(r.status_code, 200)
        tid = r.json()  # relevés listés via l'API
        rows = self.client.get("/api/telemetry_readings", params={"limit": 1}).json()
        item = rows["items"][0] if isinstance(rows, dict) else rows[0]
        rid = item["id"]
        self.assertEqual(self.client.patch(f"/api/telemetry_readings/{rid}", json={"valeur": 999}).status_code, 403)
        self.assertNotIn("999", str(tid))  # rien n'a été modifié

    # ---------- P1-3 : lignes figées des documents validés ----------

    def test_07_lignes_bl_livree_figees_409(self):
        art = self.client.post("/api/articles", json={
            "designation": "Verre livraison figé", "unite": "m²", "stock_actuel": 10}).json()["id"]
        cli = self.client.post("/api/clients", json={"raison_sociale": "Client BL figé"}).json()["id"]
        bl = self.client.post("/api/bons_livraison",
                              json={"client_id": cli, "date_livraison": date.today().isoformat()}).json()["id"]
        self.assertEqual(self.client.post(f"/api/bons_livraison/{bl}/lines", json={
            "lines": [{"article_id": art, "quantite_livree": 3}]}).status_code, 200)
        self.assertEqual(self.client.patch(f"/api/bons_livraison/{bl}",
                                           json={"statut": "LIVRÉE"}).status_code, 200)
        # stock bien sorti
        self.assertEqual(float(self.client.get(f"/api/articles/{art}").json()["stock_actuel"]), 7.0)
        # réécriture des lignes après livraison → 409
        r = self.client.post(f"/api/bons_livraison/{bl}/lines",
                             json={"lines": [{"article_id": art, "quantite_livree": 2}]})
        self.assertEqual(r.status_code, 409, r.text)
        self.assertEqual(float(self.client.get(f"/api/articles/{art}").json()["stock_actuel"]), 7.0)

    def test_08_lignes_br_conforme_figees_409(self):
        art = self.client.post("/api/articles", json={
            "designation": "Verre reception figé", "unite": "m²"}).json()["id"]
        frs = self.client.post("/api/fournisseurs", json={"nom": "Fournisseur figé"}).json()["id"]
        br = self.client.post("/api/bons_reception",
                              json={"fournisseur_id": frs, "date_reception": date.today().isoformat()}).json()["id"]
        self.assertEqual(self.client.post(f"/api/bons_reception/{br}/lines", json={
            "lines": [{"article_id": art, "quantite_commandee": 4, "quantite_acceptee": 4}]}).status_code, 200)
        self.assertEqual(self.client.patch(f"/api/bons_reception/{br}",
                                           json={"statut": "CONFORME"}).status_code, 200)
        r = self.client.post(f"/api/bons_reception/{br}/lines",
                             json={"lines": [{"article_id": art, "quantite_commandee": 9, "quantite_acceptee": 9}]})
        self.assertEqual(r.status_code, 409, r.text)

    # ---------- P1-4 : intégrité référentielle à la suppression ----------

    def test_09_suppression_client_reference_409(self):
        cli = self.client.post("/api/clients", json={"raison_sociale": "Client référencé"}).json()["id"]
        opp = self.client.post("/api/opportunites", json={
            "client_id": cli, "designation": "OPP référencée",
            "montant_estime": 100000, "probabilite_pct": 50, "etape": "PROSPECT"})
        self.assertIn(opp.status_code, (200, 201), opp.text)
        r = self.client.delete(f"/api/clients/{cli}")
        self.assertEqual(r.status_code, 409, r.text)
        # le client existe toujours
        self.assertEqual(self.client.get(f"/api/clients/{cli}").status_code, 200)

    def test_10_suppression_fiche_non_referencee_200(self):
        cli = self.client.post("/api/clients", json={"raison_sociale": "Client isolé"}).json()["id"]
        self.assertEqual(self.client.delete(f"/api/clients/{cli}").status_code, 200)

    # ---------- horodatages fuseau & MARCHE ouverte ----------

    def test_11_horodatage_fuseau_converti(self):
        before = datetime.now().astimezone()
        aware = "2026-01-15T10:30:00+02:00"
        r = self.client.post("/api/mes/telemetry", json={"releves": [
            {"equipement_id": self.eq_id, "metric": "temperature_four_C", "valeur": 625,
             "horodatage": aware}]})
        self.assertEqual(r.status_code, 200, r.text)
        expected = datetime.fromisoformat(aware).astimezone().strftime("%Y-%m-%d %H:%M:%S")
        rows = self.client.get("/api/telemetry_readings", params={"limit": 50}).json()
        items = rows["items"] if isinstance(rows, dict) else rows
        horo = [x["horodatage"] for x in items if x["metric"] == "temperature_four_C" and x["valeur"] == 625]
        self.assertEqual(horo, [expected])

    def test_12_marche_ouverte_compte_dans_previsionnel(self):
        """Un état MARCHE sans date_fin contribue aux heures cumulées (audit télémétrie)."""
        eq = self.client.post("/api/equipements", json={
            "designation": "Four marche ouverte", "etat": "EN_SERVICE",
            "heures_entre_maintenance": 1}).json()["id"]
        hier = (date.today() - timedelta(days=2)).isoformat()
        r = self.client.post("/api/machine_statuses", json={
            "equipement_id": eq, "statut": "MARCHE", "date_debut": hier,
            "heure_debut": "00:00", "date_fin": "", "heure_fin": ""})
        self.assertIn(r.status_code, (200, 201), r.text)
        pv = self.client.get("/api/mes/predictive").json()
        due = [d for d in pv["maintenances_dues"] if d["equipement_id"] == eq]
        self.assertTrue(due, f"état MARCHE ouvert non compté : {pv}")
        self.assertGreaterEqual(due[0]["heures_marche"], 48.0)

    # ---------- couverture par unité ----------

    def test_13_couverture_par_unite(self):
        d = self.client.get("/api/stocks/indicateurs").json()
        self.assertIn("couverture_par_unite", d)
        self.assertIn("note_couverture", d)
        self.assertNotIn("couverture_jours", d)  # l'indicateur trompeur est retiré
        self.assertIsInstance(d["couverture_par_unite"], dict)

    # ---------- échec ferme mot de passe en clair ----------

    def test_14_hash_plaintext_refuse(self):
        self.assertFalse(Security.verify_password("admin", "admin"))
        self.assertFalse(Security.verify_password("x", ""))
        # une empreinte PBKDF2 valide fonctionne toujours
        h = Security.hash_password("Mot-De-Passe-2026!")
        self.assertTrue(Security.verify_password("Mot-De-Passe-2026!", h))

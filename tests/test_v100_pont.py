# -*- coding: utf-8 -*-
"""v10.0 « PONT » — tests de la couche terrain (télémétrie, seuils, états machines,
maintenance prévisionnelle déterministe, clé API collecteur, index de performance).

Exécution : python -m unittest tests.test_v100_pont -v
Les bases sont entièrement temporaires ; aucune donnée utilisateur n'est touchée.
"""
from __future__ import annotations

import os
import tempfile
import unittest

from app.config import Config, Paths

_TEST_HOME = tempfile.TemporaryDirectory(prefix="issindust-v100-")
# NB : ne PAS fixer ISSINDUST_DATA_DIR ici — la variable d'environnement doit rester
# intacte pour les autres suites (cf. test_24 de test_ultra_operational) ; la base de
# cette suite est isolée via Config.PATHS dans setUpClass.
Config.PATHS = Paths(base=_TEST_HOME.name)

from fastapi.testclient import TestClient
from app.db import DB
from app.main import app
from app.models import MODELS


class PontV100Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Base fraîche propre à cette suite : permet l'exécution des trois suites
        # dans le même processus sans partager d'état. Config.PATHS est (re)fixé ICI
        # car unittest importe tous les modules AVANT les setUpClass — l'affectation
        # au niveau module serait écrasée par la dernière importation.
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
        # clé API terrain pour les tests d'ingestion
        cls.api_key = cls.client.post("/api/admin/terrain-key").json()["api_key"]
        cls.h = {"X-API-Key": cls.api_key}
        # équipement de test partagé
        r = cls.client.post("/api/equipements", json={"designation": "Four de trempe test",
                                                      "etat": "EN_SERVICE", "heures_entre_maintenance": 500})
        cls.eq_id = r.json()["id"]

    def setUp(self):
        assert self.client.get("/api/me").status_code == 200

    def _create(self, model: str, **payload) -> str:
        r = self.client.post(f"/api/{model}", json=payload)
        self.assertIn(r.status_code, (200, 201), r.text)
        return r.json()["id"]

    # ---------- identité & registre ----------

    def test_01_version_codename(self):
        h = self.client.get("/health").json()
        self.assertEqual(h["version"], Config.VERSION)
        self.assertEqual(h["codename"], Config.CODENAME)

    def test_02_nouveaux_modeles(self):
        for m in ("machine_statuses", "telemetry_readings", "telemetry_thresholds"):
            self.assertIn(m, MODELS)
            self.assertEqual(MODELS[m]["module"], "equipements")

    def test_03_equipement_seuil_maintenance(self):
        item = self.client.get(f"/api/equipements/{self.eq_id}").json()
        self.assertEqual(float(item["heures_entre_maintenance"]), 500.0)

    # ---------- ingestion télémétrie ----------

    def test_04_telemetry_sans_auth_401(self):
        self.client.cookies.clear()
        r = self.client.post("/api/mes/telemetry", json={"releves": [
            {"equipement_id": "X", "metric": "m", "valeur": 1}]})
        self.assertEqual(r.status_code, 401)
        self.client.post("/api/auth/login", json={"username": "admin", "password": "Takt-Test-2026!"})

    def test_05_telemetry_par_cle_api(self):
        r = self.client.post("/api/mes/telemetry", json={"releves": [
            {"equipement_id": self.eq_id, "metric": "temperature_four_C", "valeur": 640.5, "unite": "C"}]},
            headers=self.h)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["ingeres"], 1)
        rows = self.client.get("/api/telemetry_readings", params={"limit": 10}).json()
        self.assertTrue(any(x["metric"] == "temperature_four_C" for x in rows["items"]))

    def test_06_telemetry_invalides_400(self):
        self.assertEqual(self.client.post("/api/mes/telemetry", json={"releves": [
            {"equipement_id": "INCONNU", "metric": "m", "valeur": 1}]}, headers=self.h).status_code, 400)
        self.assertEqual(self.client.post("/api/mes/telemetry", json={"releves": [
            {"equipement_id": self.eq_id, "metric": "m", "valeur": "abc"}]}, headers=self.h).status_code, 400)
        self.assertEqual(self.client.post("/api/mes/telemetry", json={"releves": [
            {"equipement_id": self.eq_id, "metric": "m", "valeur": 1, "horodatage": "hier"}]},
            headers=self.h).status_code, 400)
        self.assertEqual(self.client.post("/api/mes/telemetry", json={"releves": []},
                                          headers=self.h).status_code, 400)
        gros = [{"equipement_id": self.eq_id, "metric": "m", "valeur": 1} for _ in range(1001)]
        self.assertEqual(self.client.post("/api/mes/telemetry", json={"releves": gros},
                                          headers=self.h).status_code, 400)

    # ---------- seuils → Andon automatique ----------

    def test_07_seuil_depasse_andon_idempotent(self):
        self._create("telemetry_thresholds", equipement_id=self.eq_id, metric="vibration_mm_s",
                     valeur_max=5.0, niveau="ORANGE")
        r = self.client.post("/api/mes/telemetry", json={"releves": [
            {"equipement_id": self.eq_id, "metric": "vibration_mm_s", "valeur": 6.4, "unite": "mm/s"}]},
            headers=self.h)
        self.assertEqual(r.json()["alertes_creees"], 1)
        r2 = self.client.post("/api/mes/telemetry", json={"releves": [
            {"equipement_id": self.eq_id, "metric": "vibration_mm_s", "valeur": 7.0}]}, headers=self.h)
        self.assertEqual(r2.json()["alertes_creees"], 0)  # pas de duplication
        r3 = self.client.post("/api/mes/telemetry", json={"releves": [
            {"equipement_id": self.eq_id, "metric": "vibration_mm_s", "valeur": 2.0}]}, headers=self.h)
        self.assertEqual(r3.json()["alertes_creees"], 0)  # dans la plage : rien

    # ---------- états machines & durée automatique ----------

    def test_08_machine_statuses_duree_auto(self):
        mst = self._create("machine_statuses", equipement_id=self.eq_id, statut="MARCHE",
                           date_debut="2026-01-05", heure_debut="08:00",
                           date_fin="2026-01-05", heure_fin="18:00")
        item = self.client.get(f"/api/machine_statuses/{mst}").json()
        self.assertEqual(int(float(item["duree_min"])), 600)
        r = self.client.patch(f"/api/machine_statuses/{mst}", json={"statut": "EN_PANNE"})
        self.assertEqual(r.status_code, 400)  # énumère strict

    # ---------- maintenance prévisionnelle déterministe ----------

    def test_09_predictive_regles(self):
        d = self.client.get("/api/mes/predictive").json()
        self.assertIn("note", d)
        for m in d["maintenances_dues"]:
            self.assertGreaterEqual(m["heures_marche"], m["seuil_heures"])

    def test_09b_predictive_depassement_reel(self):
        eq2 = self._create("equipements", designation="Presse feuilletage test", etat="EN_SERVICE",
                           heures_entre_maintenance=5)
        self._create("machine_statuses", equipement_id=eq2, statut="MARCHE",
                     date_debut="2026-01-06", heure_debut="06:00",
                     date_fin="2026-01-06", heure_fin="16:30")  # 10.5 h >= 5 h
        d = self.client.get("/api/mes/predictive").json()
        m = [x for x in d["maintenances_dues"] if x["equipement_id"] == eq2]
        self.assertEqual(len(m), 1)
        self.assertGreaterEqual(m[0]["heures_marche"], 5.0)
        self.assertGreater(m[0]["depassement_pct"], 0)

    # ---------- tableau de bord terrain ----------

    def test_10_vue_terrain(self):
        d = self.client.get("/api/mes/terrain").json()
        for key in ("n_releves_24h", "n_seuils_actifs", "n_alertes_ouvertes",
                    "derniers_releves", "alertes_ouvertes", "etats_machines", "maintenances_dues"):
            self.assertIn(key, d)
        self.assertTrue(any(r["metric"] == "vibration_mm_s" for r in d["derniers_releves"]))

    # ---------- traçabilité ----------

    def test_11_telemetry_suppression_interdite(self):
        rows = self.client.get("/api/telemetry_readings", params={"limit": 1}).json()["items"]
        self.assertTrue(rows)
        r = self.client.delete(f"/api/telemetry_readings/{rows[0]['id']}")
        self.assertEqual(r.status_code, 409)

    def test_12_cle_api_jamais_stockee_en_clair(self):
        import sqlite3
        conn = sqlite3.connect(Config.PATHS.db_path)
        val = conn.execute("SELECT value FROM settings WHERE key='terrain_api_key_hash'").fetchone()[0]
        conn.close()
        self.assertEqual(len(val), 64)
        self.assertNotIn(self.api_key, val)


if __name__ == "__main__":
    unittest.main(verbosity=2)

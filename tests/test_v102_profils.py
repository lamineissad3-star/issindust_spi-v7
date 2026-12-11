# -*- coding: utf-8 -*-
"""v10.2.0 « HABILITATION » — tests de la matrice d'habilitation par rôle (RBAC).

Vérifie que :
  - la création d'un utilisateur applique automatiquement le profil de son rôle ;
  - un nouveau compte COMMERCIAL voit ses modules (fini « accès refusé partout ») ;
  - les refus sont effectifs (Administration refusée à DIRECTION, modules hors
    périmètre refusés aux autres rôles, écritures refusées en lecture seule) ;
  - le changement de rôle réapplique le nouveau profil ;
  - POST /admin/role-profile/{username} répare les comptes créés avant v10.2.0 ;
  - les 2 nouveaux rôles MAINTENANCE et MQHSE reçoivent leur périmètre exact.

Exécution : python -m unittest tests.test_v102_profils -v
Base entièrement temporaire ; aucune donnée utilisateur n'est touchée.
"""
from __future__ import annotations

import tempfile
import unittest

from app.config import Config, Paths

_TEST_HOME = tempfile.TemporaryDirectory(prefix="issindust-v102-")
Config.PATHS = Paths(base=_TEST_HOME.name)

from fastapi.testclient import TestClient
from app.db import DB
from app.main import app

ADMIN_PWD = "Takt-Test-2026!"


class HabilitationV102Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        Config.PATHS = Paths(base=_TEST_HOME.name)
        app.state.db = DB()
        cls.client = TestClient(app, raise_server_exceptions=False)
        r = cls.client.post("/api/auth/login", json={"username": "admin", "password": "admin"})
        if r.status_code != 200:
            cls.client.post("/api/auth/login", json={"username": "admin", "password": ADMIN_PWD})
        me = cls.client.get("/api/me")
        if me.status_code == 200 and me.json().get("user", {}).get("must_change_pwd"):
            cls.client.post("/api/auth/change-password",
                            json={"old_password": "admin", "new_password": ADMIN_PWD})
            cls.client.post("/api/auth/login", json={"username": "admin", "password": ADMIN_PWD})

    @classmethod
    def tearDownClass(cls):
        cls.client.close()
        try:
            app.state.db.close()
        finally:
            _TEST_HOME.cleanup()

    # --- utilitaires ---

    def _create_user(self, username: str, role: str) -> dict:
        r = self.client.post("/api/utilisateurs", json={
            "username": username, "password": "Profil-2026!x", "role": role,
            "nom": f"Test {role}", "actif": "1"})
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def _login_as(self, username: str) -> None:
        r = self.client.post("/api/auth/login", json={"username": username, "password": "Profil-2026!x"})
        if r.status_code != 200:  # mot de passe déjà changé lors d'une connexion antérieure
            r = self.client.post("/api/auth/login", json={"username": username, "password": "Profil-2026!y"})
        self.assertEqual(r.status_code, 200, r.text)
        me = self.client.get("/api/me")
        if me.status_code == 200 and me.json().get("user", {}).get("must_change_pwd"):
            ch = self.client.post("/api/auth/change-password",
                                  json={"old_password": "Profil-2026!x", "new_password": "Profil-2026!y"})
            self.assertEqual(ch.status_code, 200, ch.text)
            self.client.post("/api/auth/login", json={"username": username, "password": "Profil-2026!y"})

    def _logout(self) -> None:
        self.client.post("/api/auth/logout")

    def _as_admin(self) -> None:
        self.client.post("/api/auth/logout")
        self.client.post("/api/auth/login", json={"username": "admin", "password": ADMIN_PWD})

    # --- tests ---

    def test_01_matrice_comporte_8_roles_et_11_modules(self):
        self._as_admin()
        r = self.client.get("/api/admin/role-profiles")
        self.assertEqual(r.status_code, 200)
        d = r.json()
        self.assertEqual(set(d["roles_list"]),
                         {"ADMIN", "DIRECTION", "ACHATS", "COMMERCIAL", "MAGASINIER",
                          "PRODUCTION", "MAINTENANCE", "MQHSE"})
        self.assertEqual(len(d["modules"]), 11)
        for role in d["roles_list"]:
            self.assertEqual(set(d["roles"][role].keys()), set(d["modules"]))

    def test_02_nouveau_commercial_accordes_et_refus(self):
        """Le scénario exact signalé par la Direction : nouveau compte COMMERCIAL."""
        self._as_admin()
        self._create_user("com_v102", "COMMERCIAL")
        self._login_as("com_v102")
        # Habilitation totale Service Commercial : voir + créer un client
        self.assertEqual(self.client.get("/api/clients?limit=5").status_code, 200)
        r = self.client.post("/api/clients", json={"raison_sociale": "Client v102", "telephone": "0000"})
        self.assertEqual(r.status_code, 200, r.text)
        # Lecture seule Approvisionnements et GDS
        self.assertEqual(self.client.get("/api/fournisseurs?limit=5").status_code, 200)
        r = self.client.post("/api/fournisseurs", json={"nom": "Fournisseur v102"})
        self.assertEqual(r.status_code, 403)
        # Le reste : totalement refusé (dashboard, production, equipements, finance, qms, i5, admin)
        for module, path in [("dashboard", "/api/dashboard/summary"), ("production", "/api/ateliers"),
                             ("equipements", "/api/equipements"), ("finance", "/api/finance/plan"),
                             ("admin", "/api/utilisateurs")]:
            self.assertEqual(self.client.get(path).status_code, 403, module)
        
    def test_03_direction_admin_refuse_module_finance_total(self):
        self._as_admin()
        self._create_user("dir_v102", "DIRECTION")
        self._login_as("dir_v102")
        self.assertEqual(self.client.get("/api/utilisateurs").status_code, 403)  # Administration refusée
        self.assertEqual(self.client.get("/api/finance/plan").status_code, 200)  # Finance totale
        # Le reste en lecture seule : création refusée dans Service Commercial
        self.assertEqual(self.client.get("/api/clients?limit=5").status_code, 200)
        self.assertEqual(self.client.post("/api/clients", json={"nom": "X"}).status_code, 403)

    def test_04_achats_perimetre_ferme(self):
        self._as_admin()
        self._create_user("ach_v102", "ACHATS")
        self._login_as("ach_v102")
        self.assertEqual(self.client.get("/api/fournisseurs?limit=5").status_code, 200)
        r = self.client.post("/api/fournisseurs", json={"nom": "F v102 achats"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.client.get("/api/articles?limit=5").status_code, 200)      # GDS lecture
        self.assertEqual(self.client.get("/api/clients?limit=5").status_code, 403)       # Commercial refusé
        self.assertEqual(self.client.get("/api/equipements?limit=5").status_code, 403)   # Actifs refusé

    def test_05_magasinier_gds_total_achats_lecture(self):
        self._as_admin()
        self._create_user("mag_v102", "MAGASINIER")
        self._login_as("mag_v102")
        self.assertEqual(self.client.get("/api/articles?limit=5").status_code, 200)
        self.assertEqual(self.client.get("/api/fournisseurs?limit=5").status_code, 200)  # achats lecture
        self.assertEqual(self.client.post("/api/fournisseurs", json={"nom": "X"}).status_code, 403)
        self.assertEqual(self.client.get("/api/clients?limit=5").status_code, 403)

    def test_06_production_perimetre(self):
        self._as_admin()
        self._create_user("prod_v102", "PRODUCTION")
        self._login_as("prod_v102")
        self.assertEqual(self.client.get("/api/ateliers?limit=5").status_code, 200)      # production totale
        self.assertEqual(self.client.get("/api/equipements?limit=5").status_code, 200)   # actifs lecture
        self.assertEqual(self.client.post("/api/equipements", json={"designation": "X"}).status_code, 403)
        self.assertEqual(self.client.get("/api/clients?limit=5").status_code, 403)

    def test_07_maintenance_et_mqhse_perimetres(self):
        self._as_admin()
        self._create_user("maint_v102", "MAINTENANCE")
        self._login_as("maint_v102")
        self.assertEqual(self.client.get("/api/equipements?limit=5").status_code, 200)   # Actifs totale
        r = self.client.post("/api/equipements", json={"designation": "Presse v102", "etat": "EN_SERVICE"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.client.get("/api/ateliers?limit=5").status_code, 200)      # production lecture
        self.assertEqual(self.client.get("/api/clients?limit=5").status_code, 403)

        self._as_admin()
        self._create_user("mqhse_v102", "MQHSE")
        self._login_as("mqhse_v102")
        self.assertEqual(self.client.get("/api/quality_controls?limit=5").status_code, 200)  # MQHSE totale
        self.assertEqual(self.client.get("/api/equipements?limit=5").status_code, 200)   # Actifs lecture
        self.assertEqual(self.client.post("/api/equipements", json={"designation": "X"}).status_code, 403)
        self.assertEqual(self.client.get("/api/clients?limit=5").status_code, 403)

    def test_08_changement_de_role_reapplique_le_profil(self):
        self._as_admin()
        uid = self._create_user("poly_v102", "PRODUCTION")["id"]
        # puis promotion vers MAGASINIER : le profil Production doit disparaître
        r = self.client.patch(f"/api/utilisateurs/{uid}", json={"role": "MAGASINIER"})
        self.assertEqual(r.status_code, 200, r.text)
        perms = {p["module"] for p in self.client.get(f"/api/admin/permissions/poly_v102").json()}
        self.assertIn("stocks", perms)
        self.assertNotIn("production", perms)
        self._login_as("poly_v102")
        self.assertEqual(self.client.get("/api/articles?limit=5").status_code, 200)      # GDS totale
        self.assertEqual(self.client.get("/api/ateliers?limit=5").status_code, 403)      # ancien périmètre retiré

    def test_09_role_profile_repare_un_compte_ancien_format(self):
        """Compte créé avant v10.2.0 (permissions vides) : le bouton répare."""
        self._as_admin()
        # simuler un compte « ancien format » en vidant ses permissions
        self._create_user("old_v102", "COMMERCIAL")
        app.state.db.execute("DELETE FROM user_permissions WHERE username='old_v102'")
        self._login_as("old_v102")
        self.assertEqual(self.client.get("/api/clients?limit=5").status_code, 403)     # symptôme signalé
        self._as_admin()
        r = self.client.post("/api/admin/role-profile/old_v102")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["role"], "COMMERCIAL")
        self._login_as("old_v102")
        self.assertEqual(self.client.get("/api/clients?limit=5").status_code, 200)     # réparé
        self.assertEqual(self.client.get("/api/utilisateurs").status_code, 403)

    def test_10_admin_bypass_et_suppression_purge_permissions(self):
        self._as_admin()
        uid = self._create_user("temp_v102", "COMMERCIAL")["id"]
        r = self.client.delete(f"/api/utilisateurs/{uid}")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(app.state.db.scalar(
            "SELECT COUNT(*) FROM user_permissions WHERE username='temp_v102'"), 0)


if __name__ == "__main__":
    unittest.main()

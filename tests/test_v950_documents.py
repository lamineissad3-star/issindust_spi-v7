# -*- coding: utf-8 -*-
"""v9.5.0 — tests des documents commerciaux et des nouveaux services (Direction Générale).

Couvre :
- renommage des modules (Direction Générale, Service Commercial, Service Approvisionnements,
  Service GDS, Service Opérations Méthodes Production, Service Gestion d'Actifs, Service MQHSE) ;
- BON DE RÉCEPTION (entrée de stock des quantités acceptées, idempotence) ;
- BON DE LIVRAISON (sortie de stock, garde de stock insuffisant 409) ;
- BON DE VERSEMENT (recalcul montant payé + statut facture, idempotent, descente à la suppression) ;
- FACTURE PRO-FORMAT (lignes standard + totaux) ;
- opportunités + /ventes/pipeline (montant pondéré) ;
- demandes d'achat (validation énumères) ;
- /stocks/indicateurs (bornage jours 1..3650).

Exécution : python -m unittest tests.test_v950_documents -v
Les bases sont entièrement temporaires ; aucune donnée utilisateur n'est touchée.
"""
from __future__ import annotations

import os
import tempfile
import unittest

from app.config import Config, Paths

_TEST_HOME = tempfile.TemporaryDirectory(prefix="issindust-v950-")
# NB : ne PAS fixer ISSINDUST_DATA_DIR ici (cf. test_24 de test_ultra_operational) ;
# la base de cette suite est isolée via Config.PATHS dans setUpClass.
Config.PATHS = Paths(base=_TEST_HOME.name)

from fastapi.testclient import TestClient
from app.db import DB
from app.main import app
from app.models import MODELS, MODULE_LABELS


class DocumentsV950Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Base fraîche propre à cette suite (isolation inter-suites : Config.PATHS
        # est (re)fixé ici, cf. test_v100_pont — les imports de modules s'écrasent).
        Config.PATHS = Paths(base=_TEST_HOME.name)
        app.state.db = DB()
        cls.client = TestClient(app, raise_server_exceptions=False)
        r = cls.client.post("/api/auth/login", json={"username": "admin", "password": "admin"})
        if r.status_code != 200:
            cls.client.post("/api/auth/login", json={"username": "admin", "password": "Takt-Test-2026!"})
        me = cls.client.get("/api/me")
        if me.status_code == 200 and me.json().get("user", {}).get("must_change_pwd"):
            # premier login : changement de mot de passe imposé
            ch = cls.client.post("/api/auth/change-password",
                                 json={"old_password": "admin", "new_password": "Takt-Test-2026!"})
            if ch.status_code == 200:
                cls.client.post("/api/auth/login", json={"username": "admin", "password": "Takt-Test-2026!"})

    def setUp(self):
        assert self.client.get("/api/me").status_code == 200, "authentification de test impossible"

    # ---------- helpers ----------

    def _create(self, model: str, **payload) -> str:
        r = self.client.post(f"/api/{model}", json=payload)
        self.assertEqual(r.status_code, 201 if r.status_code == 201 else 200, r.text)
        return r.json()["id"]

    def _patch(self, model: str, item_id: str, **payload):
        return self.client.patch(f"/api/{model}/{item_id}", json=payload)

    def _lines(self, model: str, item_id: str, lines: list):
        return self.client.post(f"/api/{model}/{item_id}/lines", json={"lines": lines})

    # ---------- 1. renommage des modules ----------

    def test_01_module_labels_renombres(self):
        self.assertEqual(MODULE_LABELS["dashboard"], "Direction Générale")
        self.assertEqual(MODULE_LABELS["ventes"], "Service Commercial")
        self.assertEqual(MODULE_LABELS["achats"], "Service Approvisionnements")
        self.assertEqual(MODULE_LABELS["stocks"], "Service GDS")
        self.assertEqual(MODULE_LABELS["production"], "Service Opérations Méthodes Production")
        self.assertEqual(MODULE_LABELS["equipements"], "Service Gestion d'Actifs")
        self.assertEqual(MODULE_LABELS["qms"], "Service MQHSE")
        for m in ("bons_reception", "bons_livraison", "factures_proforma", "bons_versement",
                  "opportunites", "demandes_achat"):
            self.assertIn(m, MODELS)

    def test_02_me_expose_entreprise(self):
        me = self.client.get("/api/me").json()
        self.assertIn("entreprise", me)
        self.assertIn("nom", me["entreprise"])

    # ---------- 2. facture pro-format ----------

    def test_03_proforma_lignes_totaux(self):
        cli = self._create("clients", raison_sociale="Client Proformat Test")
        pf = self._create("factures_proforma", client_id=cli, date_emission="2026-02-01")
        r = self._lines("factures_proforma", pf, [
            {"designation": "Feuilleté 6+6", "quantite": 2, "prix_unitaire": 1000, "remise_pct": 0, "tva_taux": 0.19},
            {"designation": "Float 4mm", "quantite": 1, "prix_unitaire": 500, "remise_pct": 0, "tva_taux": 0.19},
        ])
        self.assertEqual(r.status_code, 200, r.text)
        item = self.client.get(f"/api/factures_proforma/{pf}").json()
        self.assertAlmostEqual(float(item["montant_ht"]), 2500.0, places=2)
        self.assertAlmostEqual(float(item["montant_tva"]), 475.0, places=2)
        self.assertAlmostEqual(float(item["montant_ttc"]), 2975.0, places=2)
        self.assertEqual(len(item["lines"]), 2)

    def test_04_proforma_ligne_invalide_400(self):
        cli = self._create("clients", raison_sociale="Client Proformat 2")
        pf = self._create("factures_proforma", client_id=cli, date_emission="2026-02-01")
        r = self._lines("factures_proforma", pf, [
            {"designation": "X", "quantite": -1, "prix_unitaire": 100, "remise_pct": 0, "tva_taux": 0.19}])
        self.assertEqual(r.status_code, 400)

    # ---------- 3. bon de réception ----------

    def test_05_bon_reception_entree_stock_idempotente(self):
        art = self._create("articles", designation="Float test BR 8mm", stock_actuel=0, stock_min=0)
        frs = self._create("fournisseurs", nom="Fournisseur BR Test")
        br = self._create("bons_reception", fournisseur_id=frs, date_reception="2026-02-02")
        r = self._lines("bons_reception", br, [{"article_id": art, "designation": "Float 8",
                                                "quantite_commandee": 10, "quantite_recue": 8,
                                                "quantite_acceptee": 8, "quantite_refusee": 0}])
        self.assertEqual(r.status_code, 200, r.text)
        # article inconnu -> 400
        r_bad = self._lines("bons_reception", br, [{"article_id": "INEXISTANT", "designation": "X",
                                                    "quantite_acceptee": 1}])
        self.assertEqual(r_bad.status_code, 400)
        # quantité négative -> 400
        r_neg = self._lines("bons_reception", br, [{"article_id": art, "quantite_acceptee": -5}])
        self.assertEqual(r_neg.status_code, 400)
        # 0 acceptée : aucune entrée
        r = self._patch("bons_reception", br, statut="CONFORME")
        self.assertEqual(r.status_code, 200, r.text)
        stock = float(self.client.get(f"/api/articles/{art}").json()["stock_actuel"])
        self.assertEqual(stock, 8.0)
        mvts = self.client.get("/api/mouvements_stock?q=BR%3A", params={"limit": 50}).json()["items"]
        mvt = [m for m in mvts if str(m["reference"]).startswith(f"BR:{br}:")]
        self.assertEqual(len(mvt), 1)
        self.assertEqual(mvt[0]["type_mouvement"], "ENTRÉE")
        # re-validation : idempotence (pas de double mouvement)
        self._patch("bons_reception", br, statut="CONFORME", observations="re-vérifié")
        stock2 = float(self.client.get(f"/api/articles/{art}").json()["stock_actuel"])
        self.assertEqual(stock2, 8.0)
        mvts2 = [m for m in self.client.get("/api/mouvements_stock", params={"limit": 200}).json()["items"]
                 if str(m["reference"]).startswith(f"BR:{br}:")]
        self.assertEqual(len(mvts2), 1)

    def test_06_bon_reception_ecarts(self):
        art = self._create("articles", designation="Film EVA BR test", stock_actuel=0)
        frs = self._create("fournisseurs", nom="Fournisseur Écarts")
        br = self._create("bons_reception", fournisseur_id=frs, date_reception="2026-02-03")
        self._lines("bons_reception", br, [{"article_id": art, "quantite_recue": 10,
                                            "quantite_acceptee": 7, "quantite_refusee": 3,
                                            "motif_ecart": "casses transport"}])
        self._patch("bons_reception", br, statut="CONFORME AVEC ÉCARTS", ecart_note="3 casses")
        self.assertEqual(float(self.client.get(f"/api/articles/{art}").json()["stock_actuel"]), 7.0)
        # énumère strict : statut hors liste -> 400
        r = self._patch("bons_reception", br, statut="REÇU")
        self.assertEqual(r.status_code, 400)

    # ---------- 4. bon de livraison ----------

    def test_07_bon_livraison_sortie_stock_et_garde_409(self):
        art = self._create("articles", designation="Float test BL 6mm", stock_actuel=5)
        cli = self._create("clients", raison_sociale="Client BL Test")
        bl = self._create("bons_livraison", client_id=cli, date_livraison="2026-02-04")
        self._lines("bons_livraison", bl, [{"article_id": art, "quantite_commandee": 3,
                                            "quantite_livree": 3}])
        self._patch("bons_livraison", bl, statut="LIVRÉE")
        self.assertEqual(float(self.client.get(f"/api/articles/{art}").json()["stock_actuel"]), 2.0)
        mvts = [m for m in self.client.get("/api/mouvements_stock", params={"limit": 200}).json()["items"]
                if str(m["reference"]).startswith(f"BL:{bl}:")]
        self.assertEqual(len(mvts), 1)
        self.assertEqual(mvts[0]["type_mouvement"], "SORTIE")
        # idempotence
        self._patch("bons_livraison", bl, statut="LIVRÉE", observations="accusé reçu")
        self.assertEqual(float(self.client.get(f"/api/articles/{art}").json()["stock_actuel"]), 2.0)
        # garde : livraison supérieure au stock -> 409
        bl2 = self._create("bons_livraison", client_id=cli, date_livraison="2026-02-04")
        self._lines("bons_livraison", bl2, [{"article_id": art, "quantite_livree": 10}])
        r = self._patch("bons_livraison", bl2, statut="LIVRÉE")
        self.assertEqual(r.status_code, 409, r.text)

    # ---------- 5. bon de versement ----------

    def test_08_bon_versement_recalcul_facture(self):
        cli = self._create("clients", raison_sociale="Client BV Test")
        fac = self._create("factures", client_id=cli, date_facture="2026-02-05",
                           statut="ÉMISE", montant_ht=1000, montant_tva=190, montant_ttc=1190)
        bv1 = self._create("bons_versement", client_id=cli, facture_id=fac, date_versement="2026-02-06",
                           montant=500, mode_versement="VIREMENT", statut="SAISI")
        fac_r = self.client.get(f"/api/factures/{fac}").json()
        self.assertEqual(float(fac_r["montant_paye"]), 0.0)  # SAISI : pas encore versé
        self._patch("bons_versement", bv1, statut="VERSÉ")
        fac_r = self.client.get(f"/api/factures/{fac}").json()
        self.assertEqual(float(fac_r["montant_paye"]), 500.0)
        self.assertEqual(fac_r["statut"], "PARTIELLEMENT_PAYÉE")
        bv2 = self._create("bons_versement", client_id=cli, facture_id=fac, date_versement="2026-02-07",
                           montant=690, mode_versement="ESPÈCES", statut="VERSÉ")
        fac_r = self.client.get(f"/api/factures/{fac}").json()
        self.assertEqual(float(fac_r["montant_paye"]), 1190.0)
        self.assertEqual(fac_r["statut"], "PAYÉE")
        # idempotence : re-patch du même BV
        self._patch("bons_versement", bv2, statut="VERSÉ", observations="confirmé banque")
        self.assertEqual(float(self.client.get(f"/api/factures/{fac}").json()["montant_paye"]), 1190.0)
        # suppression d'un versement -> recalcul à la baisse
        r = self.client.delete(f"/api/bons_versement/{bv2}")
        self.assertEqual(r.status_code, 200, r.text)
        fac_r = self.client.get(f"/api/factures/{fac}").json()
        self.assertEqual(float(fac_r["montant_paye"]), 500.0)
        self.assertEqual(fac_r["statut"], "PARTIELLEMENT_PAYÉE")

    # ---------- 6. opportunités & pipeline ----------

    def test_09_pipeline_pondere(self):
        cli = self._create("clients", raison_sociale="Client Pipeline Test")
        base = self.client.get("/api/ventes/pipeline").json()
        opp = self._create("opportunites", client_id=cli, designation="Chantier vitrage X",
                           montant_estime=100000, probabilite_pct=50, etape="DEVIS")
        after = self.client.get("/api/ventes/pipeline").json()
        self.assertEqual(after["nb_opportunites"], base["nb_opportunites"] + 1)
        self.assertAlmostEqual(after["montant_pondere"] - base["montant_pondere"], 50000.0, places=2)
        self.assertAlmostEqual(after["montant_total"] - base["montant_total"], 100000.0, places=2)
        etapes = {e["etape"]: e for e in after["par_etape"]}
        self.assertIn("DEVIS", etapes)
        self.assertEqual(int(etapes["DEVIS"]["nb"]) - int({e["etape"]: e for e in base["par_etape"]}.get("DEVIS", {}).get("nb", 0)), 1)
        # probabilité hors bornes -> 400
        r = self.client.post("/api/opportunites", json={
            "client_id": cli, "designation": "X", "montant_estime": 1000, "probabilite_pct": 150})
        self.assertIn(r.status_code, (400, 422))
        self.client.delete(f"/api/opportunites/{opp}")

    # ---------- 7. demandes d'achat ----------

    def test_10_demande_achat(self):
        da = self._create("demandes_achat", demandeur="Chef A1", atelier="A1",
                          designation="Rouleaux EVA 0.38", quantite=12, unite="rouleau",
                          urgence="HAUTE", statut="OUVERTE")
        item = self.client.get(f"/api/demandes_achat/{da}").json()
        self.assertEqual(item["urgence"], "HAUTE")
        r = self._patch("demandes_achat", da, statut="COMMANDÉE")
        self.assertEqual(r.status_code, 200)
        # énumère invalide -> 400
        r = self._patch("demandes_achat", da, urgence="PRESSE")
        self.assertEqual(r.status_code, 400)
        # champ obligatoire manquant -> 400
        r = self.client.post("/api/demandes_achat", json={"atelier": "A1", "designation": "X"})
        self.assertEqual(r.status_code, 400)

    # ---------- 8. indicateurs GDS ----------

    def test_11_stocks_indicateurs(self):
        r = self.client.get("/api/stocks/indicateurs")
        self.assertEqual(r.status_code, 200)
        d = r.json()
        for key in ("valeur_stock", "nb_articles_actifs", "articles_sous_min",
                    "rotation_annualisee_pct", "couverture_par_unite", "note_couverture"):
            self.assertIn(key, d)
        self.assertEqual(d["jours"], 90)
        # bornage fenêtre : 0 et 4000 -> 400
        self.assertEqual(self.client.get("/api/stocks/indicateurs", params={"jours": 0}).status_code, 400)
        self.assertEqual(self.client.get("/api/stocks/indicateurs", params={"jours": 4000}).status_code, 400)
        # article sous min listé
        art = self._create("articles", designation="Article sous-min test", stock_actuel=1, stock_min=100)
        d = self.client.get("/api/stocks/indicateurs").json()
        self.assertTrue(any(x["id"] == art for x in d["articles_sous_min"]))

    # ---------- 9. santé générale ----------

    def test_12_version_9_5_0(self):
        h = self.client.get("/health")
        self.assertEqual(h.status_code, 200)
        self.assertEqual(h.json()["version"], Config.VERSION)

    def test_13_endpoints_sans_auth_401(self):
        self.client.cookies.clear()
        for url in ("/api/ventes/pipeline", "/api/stocks/indicateurs"):
            self.assertEqual(self.client.get(url).status_code, 401)
        r = self.client.post("/api/auth/login", json={"username": "admin", "password": "Takt-Test-2026!"})
        self.assertTrue(r.status_code in (200, 401))


if __name__ == "__main__":
    unittest.main(verbosity=2)

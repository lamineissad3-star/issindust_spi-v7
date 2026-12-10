# -*- coding: utf-8 -*-
"""COLLECTEUR TERRAIN — ISSINDUST-SPI v10.0 « PONT »

Couche « terrain » du MES : pont entre vos machines et le logiciel de pilotage.
Ce script lit des relevés (fichier CSV ou mode démonstration) et les pousse vers
POST /api/mes/telemetry avec la clé API générée dans l'application
(Service Gestion d'Actifs → Pont terrain → 🔑 Clé API collecteur, en tant qu'ADMIN).

Usage :
  # 1) Mode démonstration (génère des relevés plausibles pour un équipement) :
  python tools/collecteur_terrain.py --demo EQP-2026-0001 --api-key VOTRE_CLE

  # 2) Depuis un CSV (colonnes : equipement_id,metric,valeur,unite,horodatage) :
  python tools/collecteur_terrain.py --csv releves.csv --api-key VOTRE_CLE

  # Options : --url http://127.0.0.1:8787 (défaut) ; --batch 200

Étapes suivantes (branchement réel aux automates) — à installer dans votre venv :
  pip install pymodbus        # machines en Modbus TCP/RTT (variateurs, compteurs)
  pip install opcua           # ou asyncua : automates modernes (OPC UA)
Puis remplacez la fonction lire_releves() par votre boucle de lecture automate.
Aucune dépendance industrielle n'est requise pour le mode CSV/démo (httpx uniquement).
"""
from __future__ import annotations

import argparse
import csv
import os
import random
import sys
from datetime import datetime
from pathlib import Path

import httpx

DEFAULT_URL = "http://127.0.0.1:8787"


def lire_csv(chemin: str) -> list[dict]:
    releves = []
    with open(chemin, newline="", encoding="utf-8") as f:
        for i, row in enumerate(csv.DictReader(f), 1):
            if not row.get("equipement_id") or not row.get("metric"):
                print(f"  ⚠ ligne {i} ignorée (equipement_id/metric manquant)")
                continue
            releves.append({
                "equipement_id": row["equipement_id"].strip(),
                "metric": row["metric"].strip(),
                "valeur": float(row["valeur"]),
                "unite": (row.get("unite") or "").strip(),
                "horodatage": (row.get("horodatage") or "").strip(),
                "source": "COLLECTEUR",
            })
    return releves


def generer_demo(equipement_id: str, n: int = 12) -> list[dict]:
    """Relevés plausibles de démonstration : température four + vibration."""
    now = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
    releves = []
    for i in range(n):
        relevé = {"equipement_id": equipement_id, "source": "SIMULATION", "horodatage": now}
        if i % 2 == 0:
            relevé.update({"metric": "temperature_four_C", "valeur": round(random.uniform(580, 680), 1), "unite": "C"})
        else:
            relevé.update({"metric": "vibration_mm_s", "valeur": round(random.uniform(0.8, 6.5), 2), "unite": "mm/s"})
        releves.append(relevé)
    return releves


def envoyer(url: str, api_key: str, releves: list[dict], batch: int) -> None:
    envoyes, alertes = 0, []
    with httpx.Client(base_url=url, timeout=30) as client:
        for i in range(0, len(releves), batch):
            lot = releves[i:i + batch]
            r = client.post("/api/mes/telemetry", json={"releves": lot},
                            headers={"X-API-Key": api_key})
            if r.status_code != 200:
                print(f"✗ Erreur HTTP {r.status_code} : {r.text[:300]}")
                sys.exit(1)
            data = r.json()
            envoyes += data["ingeres"]
            alertes += data.get("alertes", [])
            print(f"  → lot {i // batch + 1} : {data['ingeres']} relevé(s), {data['alertes_creees']} alerte(s)")
    print(f"\n✔ Terminé : {envoyes} relevé(s) ingéré(s).")
    for a in alertes:
        print(f"  🚨 {a}")
    if alertes:
        print("→ Ouvrez « Pont terrain (machines) » dans le logiciel pour traiter les alertes Andon.")


def main() -> int:
    p = argparse.ArgumentParser(description="Collecteur terrain ISSINDUST-SPI (pont machines → MES)")
    p.add_argument("--csv", help="fichier CSV de relevés")
    p.add_argument("--demo", metavar="EQUIPEMENT_ID", help="mode démonstration pour un équipement")
    p.add_argument("--n", type=int, default=12, help="nb de relevés en mode démo (défaut 12)")
    # v10.1 (audit) : la clé n'est plus obligatoire en ligne de commande — elle finirait
    # dans l'historique du shell et la liste des processus. Ordre de résolution :
    # --api-key > variable d'environnement ISSINDUST_TERRAIN_KEY > saisie masquée (getpass).
    p.add_argument("--api-key", default=None, help="clé API (déconseillé : utilisez ISSINDUST_TERRAIN_KEY ou la saisie masquée)")
    p.add_argument("--url", default=DEFAULT_URL, help=f"URL du logiciel (défaut {DEFAULT_URL})")
    p.add_argument("--batch", type=int, default=200, help="taille des lots (défaut 200)")
    args = p.parse_args()

    api_key = args.api_key or os.environ.get("ISSINDUST_TERRAIN_KEY") or ""
    if not api_key:
        import getpass
        api_key = getpass.getpass("Clé API terrain (saisie masquée) : ")
    if not api_key.strip():
        p.error("aucune clé API fournie (--api-key, ISSINDUST_TERRAIN_KEY ou saisie masquée)")

    if bool(args.csv) == bool(args.demo):
        p.error("fournir exactement une source : --csv OU --demo")

    if args.csv:
        releves = lire_csv(args.csv)
        print(f"Lecture de {args.csv} : {len(releves)} relevé(s)")
    else:
        releves = generer_demo(args.demo, args.n)
        print(f"Démonstration : {len(releves)} relevé(s) simulés pour {args.demo}")

    if not releves:
        print("Rien à envoyer.")
        return 0
    envoyer(args.url, api_key, releves, max(1, min(args.batch, 1000)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

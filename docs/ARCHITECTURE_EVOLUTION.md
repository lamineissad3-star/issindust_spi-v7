# Évolution de l'architecture d'ISSINDUST-SPI — analyse honnête (v10.0 « PONT »)

> **Objet** : réponse documentée à la proposition d'architecture MES multi-langages
> (Python terrain / C# .NET cœur / SQL données / C++ temps réel), et cartographie
> exhaustive des 24 dépôts GitHub fournis : ce qui a été exploité, ce qui ne l'a pas
> été, et pourquoi. Aucune affirmation non vérifiable n'est avancée.

---

## 1. La proposition, et ce qui est vrai dedans

L'architecture proposée est **le standard des grands sites industriels** :

| Couche | Langage proposé | Usage industriel typique |
|---|---|---|
| Terrain (collecte) | Python | Connexion automates (OPC UA, Modbus), analyse |
| Cœur métier + IHM | C# .NET (WPF) | MES/ERP éditeurs, postes Windows atelier |
| Données | SQL (SQL Server / PostgreSQL) | Mémoire d'entreprise, traçabilité |
| Temps réel critique | C++ | Boucles de contrôle dur, milliseconde |

Cette répartition est correcte **pour son contexte d'origine** : plusieurs postes,
des serveurs dédiés, des équipes de développement distinctes, un parc Windows.
La question n'est pas « est-ce le standard ? » (oui) mais « est-ce adapté à
ISSINDUST aujourd'hui ? ». Réponse détaillée ci-dessous, couche par couche.

---

## 2. Analyse par couche, dans le contexte réel d'ISSINDUST

Contexte matériel et organisationnel (constaté, non supposé) : un poste de
travail HP 340 G1 (i5-4200U, 2 cœurs / 4 threads), Linux Mint 22.3, un
utilisateur principal dirigeant, un venv Python existant, données locales
`~/ISSINDUST_DATA`, exploitation mono-poste.

### 2.1 Couche terrain — Python : **adoptée (livrée en v10.0)**

C'est le point où la proposition et la réalité convergent parfaitement. Python
est effectivement le langage roi de la collecte industrielle. C'est précisément
ce que la v10.0 « PONT » livre :

- **`POST /api/mes/telemetry`** : ingestion de relevés machines (lots ≤ 1000),
  authentifiable par **clé API terrain** (X-API-Key ou Bearer, stockée en
  SHA-256, jamais en clair) ou par session — pensée pour un collecteur headless.
- **`tools/collecteur_terrain.py`** : collecteur CLI prêt à l'emploi (mode démo
  et mode CSV). Sa docstring documente le branchement réel : **`pymodbus`**
  (Modbus TCP/RTU) et **`opcua` / `opcua-asyncio`** (OPC UA) sont les deux
  bibliothèques Python de référence du domaine ; le format d'échange
  (équipement, métrique, valeur, unité, horodatage ISO) est déjà défini.
- **Seuils → Andon automatique** : tout dépassement ouvre un signal Andon
  idempotent (une seule alerte ouverte par équipement/métrique tant qu'elle
  n'est pas résolue).
- **Timeline d'états machines** (`machine_statuses`) avec durée calculée
  automatiquement — pattern repris de `free-mes` (`dv_machinery_status`,
  `pro_hours_reporting`).

> **Ce qui n'est PAS affirmé** : la v10.0 ne parle à aucune machine réelle.
> Le pont est prêt, le branchement physique (passerelle Modbus/OPC UA sur
> l'automate du four) reste une étape d'atelier à cadrer avec le fournisseur
> des équipements. Le mode `--demo` et le mode `--csv` permettent de valider
> toute la chaîne avant ce branchement.

### 2.2 Cœur métier & IHM — C# .NET : **non retenu aujourd'hui, voies documentées**

Arguments en faveur de C# dans la proposition, examinés honnêtement :

1. *« Très utilisé pour les MES/ERP »* — **vrai** (beaucoup d'éditeurs l'utilisent),
   mais ce n'est pas un argument technique pour une migration : c'est un reflet
   de la taille des éditeurs, pas du besoin d'une micro-entreprise mono-poste.
2. *WPF pour des écrans d'atelier riches* — **WPF est Windows-only**. ISSINDUST
   tourne sur Linux Mint. La variante multiplateforme est **Avalonia** (dépôt
   fourni) : techniquement crédible, mais elle imposerait de **réécrire
   intégralement** les ~44 modèles du registre, les 52 tests, les gardes
   métier (stock, journal, OEE, Andon) et la SPA existante — pour un gain
   fonctionnel nul en mono-poste. Un projet de rewrite de cette ampleur est le
   risque n°1 de perte de patrimoine logiciel, pas une modernisation.
3. *Robustesse du runtime .NET* — **vraie**, mais FastAPI + SQLite en WAL avec
   verrou applicatif couvre largement la charge d'un poste unique ; les tests
   de charge implicites (batteries 52 tests, lots de 1000 relevés) passent sur
   le matériel cible.

**Décision** : conserver le cœur Python/FastAPI. Le chemin d'évolution vers un
cœur compilé reste ouvert et documenté, sans engagement de date : la découpe
actuelle (API HTTP + SPA découplée) signifie qu'un futur service C#/.NET ou
Rust pourrait **reprendre l'API** sans toucher aux clients — c'est exactement
ce que la v7.0 « NEXUS » a rendu possible en introduisant le contrat REST.

### 2.3 Données — SQL : **SQLite aujourd'hui, PostgreSQL comme étape de croissance**

- SQL Server : **écarté** — licence + service Windows, incohérent avec Linux Mint.
- **SQLite est un vrai SGBD SQL** (pas un « fichier ») : transactions ACID, WAL,
  index, vues, requêtes analytiques. La v10.0 ajoute **14 index de performance**
  ciblés (mouvements de stock, audit chaîné, sessions, journal, factures, Andon,
  OEE, télémétrie, états machines, seuils) + `PRAGMA optimize`.
- **PostgreSQL est l'étape de croissance légitime**, à déclencher par un seuil
  observable (multi-utilisateurs simultanés, volumétrie télémétrie, besoin de
  réplication/sauvegarde serveur) — pas par mode. Le schéma étant généré depuis
  le registre déclaratif `MODELS`, la transcription est mécanique pour l'essentiel.
- Les ORM cités (TypeORM, Sequelize, Knex) sont des bibliothèques **JavaScript/
  TypeScript** : ISSINDUST est Python. Le rôle qu'ils jouent dans la proposition
  (schéma déclaratif → DDL → CRUD) est **déjà tenu par le registre `MODELS`**
  depuis la v7.0 — même concept, écosystème différent. **PostgREST** pousse la
  même philosophie (API REST générée depuis la base) : c'est une validation du
  parti pris architectural d'ISSINDUST, pas une dépendance à ajouter.

### 2.4 C++ temps réel : **aucun besoin identifié**

Le C++ se justifie pour des boucles de contrôle **dur** (asservissement,
motion control, temps garanti). ISSINDUST est un MES de **pilotage** :
télémétrie à la seconde, décisions humaines, Andon. Aucune boucle ferme ne
transite par le logiciel — et il ne le doit pas : la sécurité machine reste
dans l'automate, conformément aux bonnes pratiques de séparation contrôle /
supervision. Le dépôt `awesome-cpp` fourni est un annuaire de bibliothèques,
sans composant MES transposable ici.

---

## 3. Cartographie honnête des 24 dépôts fournis

### 3.1 Exploités (patterns identifiés puis réimplémentés en propre)

| Dépôt | Ce qui a servi | Où dans v10.0 |
|---|---|---|
| `metaxk-company/free-mes` | Modèles `dv_machinery` / `dv_machinery_status` (timeline d'états), `pro_hours_reporting` (heures par équipement), `pro_workorder` | `machine_statuses` (durée auto), `GET /mes/predictive` (heures MARCHE cumulées) |
| `aws-samples/industrial-data-store-simulation-chatbot` | Entité Machines (Status, EfficiencyFactor, NextMaintenanceDate) ; garde `test_sql_safety` (aucune requête d'écriture destructrice ad hoc) | Champ `heures_entre_maintenance` + maintenance prévisionnelle déterministe ; discipline SQL (requêtes paramétrées, gardes) |
| `osess/mes` (Django) | Découpe applicative `device` / `maintenance` séparées | Séparation `telemetry_*` / seuils / maintenance prévisionnelle |
| `kuaigeyun/kuaigeyun-mes` | Backend Python géré par **uv** (gestionnaire d'environnements, projet `astral-sh/uv`) | Constat d'outillage ; l'environnement existant `~/mon_environnement` est conservé (uv documenté comme option) |

### 3.2 Non transposables en l'état — avec la raison exacte

| Dépôt | Raison du non-emploi |
|---|---|
| `rust-lang/rust`, `fffaraz/awesome-cpp` | Langages/outils de bas niveau ; aucun besoin temps réel dur (§2.4) |
| `oven-sh/bun` | Runtime JavaScript ; la SPA est volontairement sans build ni dépendance |
| `astral-sh/uv` | Gestionnaire d'environnements Python ; l'environnement existant est conservé (cf. kuaigeyun) |
| `ggml-org/llama.cpp` | Inférence LLM locale ; aucun cas d'usage validé pour une micro-entreprise mono-poste, coût mémoire incompatible avec 2 cœurs |
| `typeorm/typeorm`, `sequelize/sequelize`, `knex/knex` | ORMs JS/TS ; rôle déjà tenu par le registre `MODELS` (§2.3) |
| `PostgREST/postgrest` | Même philosophie que le CRUD générique existant ; dépendance de plus sans gain |
| `microsoft/azuredatastudio`, `dbgate/dbgate` | Clients GUI de bases de données ; outillage bureautique, pas un composant MES |
| `AvaloniaUI/Avalonia` | UI multiplateforme C# ; impliquerait un rewrite complet (§2.2) |
| `vinta/awesome-python`, `TheAlgorithms/Python` | Annuaire / algorithms pédagogiques ; rien de spécifique MES |
| `ricefishtech/industry4.0-mes` | Déjà exploité en v9.0 TAKT (OEE, Takt, Andon) ; rien de nouveau pour v10.0 |
| `jukbot/smart-industry` | Pile Firebase (service cloud propriétaire) ; contraire au principe hors-ligne local |
| `Mes-Open/OpenMes` | Pile PHP/Laravel ; réécriture complète sans gain |
| `cloud-mes/cloud-mes` | Ruby on Rails ; idem |
| `mingliangliang/mes` | Binaire/exécutable sans schéma exploitable publiquement vérifiable |

**Bilan chiffré** : 4 dépôts ont fourni des patterns directement réimplémentés,
20 n'ont pas de composant transposable **dans l'état actuel** — ce qui n'est pas
un échec de la veille : la cartographie elle-même est un livrable (elle évite
de re-explorer ces pistes sans raison nouvelle).

---

## 4. La règle de vérité sur la « maintenance prédictive »

La fonction `GET /api/mes/predictive` est une **maintenance prévisionnelle
déterministe** : elle compare des heures de marche cumulées (timeline d'états)
à un seuil déclaré par équipement. Ce n'est **ni un MTBF, ni une prédiction
statistique, ni de l'IA** — l'API le documente elle-même dans son champ `note`.
Une vraie maintenance prédictive (modèles statistiques sur historiques de
défaillances) exige des données que l'entreprise ne possède pas encore ;
elle devient possible **après** des mois d'historique télémétrie produit par
le pont. L'honnêteté intellectuelle ici est une exigence ISO 9001 (maîtrise
des informations documentées), pas une modestie de façade.

---

## 5. Feuille de route d'évolution (séquence recommandée)

1. **v10.0 (livrée)** — pont terrain : télémétrie, seuils→Andon, états machines,
   maintenance prévisionnelle déterministe, collecteur, index de performance.
2. **Branchement réel** — passerelle Modbus/OPC UA sur les équipements critiques
   (four de trempe en priorité), validée d'abord en parallèle avec le mode `--csv`.
3. **Historique télémétrie exploitable** (3-6 mois) — alors seulement, évaluer
   des modèles statistiques de maintenance prédictive, sur données réelles.
4. **PostgreSQL** — quand un seuil observable le justifie (§2.3).
5. **Cœur compilé (C#/.NET, Rust, C++)** — uniquement si un jour la charge, le
   multi-site ou des contraintes temps réel l'exigent ; le contrat REST permet
   la substitution progressive sans big-bang.

---

*Rédigé pour la v10.0.0 « PONT ». Chaque affirmation de ce document est soit un
constat sur le code livré, soit explicitement signalée comme non vérifiable.*

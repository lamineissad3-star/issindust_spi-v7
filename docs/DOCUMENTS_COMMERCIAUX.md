# DOCUMENTS COMMERCIAUX — ISSINDUST-SPI v9.5.0 « TAKT »

> Spécification des 5 documents intégrés à la v9.5.0, leurs cycles de vie, leur impact
> stock/paiement et les sources des patterns. Aucun code tiers n'a été copié : ce sont des
> conceptions propres informées par l'étude de dépôts publics.

## 1. Vue d'ensemble

| Document | Modèle | Série | Module | Lignes | Impact automatique |
|---|---|---|---|---|---|
| Bon de réception | `bons_reception` | `BR-YYYY-####` | Service Approvisionnements | non tarifées (article + quantités) | ENTRÉE de stock (quantités **acceptées**) |
| Bon de livraison | `bons_livraison` | `BL-YYYY-####` | Service Commercial | non tarifées (article + quantités) | SORTIE de stock (quantités **livrées**) |
| Bon de versement | `bons_versement` | `BV-YYYY-####` | Finance | — | Recalcul `factures.montant_paye` + statut |
| Facture pro-format | `factures_proforma` | `PF-YYYY-####` | Service Commercial | tarifées standard | Totaux HT/TVA/TTC automatiques |
| Facture | `factures` (existant) | `FAC-YYYY-####` | Service Commercial | tarifées standard | Journal 411/44571/70x (déjà v9) |

Tous les 7 documents documentaires (y compris devis et commandes) sont **imprimables** via le
bouton 🖨 de la liste (cliquer d'abord la ligne du document).

## 2. Bon de réception (BR)

**Champs d'en-tête** : fournisseur (requis), commande_ref, n° BL fournisseur, date de réception
(requise), réceptionnaire, atelier de destination (A1..A10), statut, note d'écart, observations.

**Lignes** (pattern `Faneva01/gestion_achats` — Reception/LigneReception) :
`article_id`, désignation, quantité commandée, quantité reçue, **quantité acceptée**,
quantité refusée, motif d'écart. Validation : quantités numériques finies ≥ 0 (400 sinon),
article existant (400 sinon), remplacement transactionnel des lignes.

**Cycle de vie** : BROUILLON → CONFORME | CONFORME AVEC ÉCARTS | REFUSÉ.

**Règle de stock** : le passage à CONFORME ou CONFORME AVEC ÉCARTS crée un mouvement
`ENTRÉE` par ligne (quantité acceptée > 0, article renseigné), référence `BR:{bon}:{ligne}`.
Seules les quantités **acceptées** entrent au stock ; les refusées sont la preuve de l'écart.
**Idempotence** : revalider le bon ne duplique rien (la référence du mouvement est vérifiée
avant insertion). Le mouvement créé est tracé dans `mouvements_stock` et non supprimable.

## 3. Bon de livraison (BL)

**Champs** : client (requis), commande liée, facture liée, date de livraison (requise),
chauffeur, véhicule, statut, signature client, observations.

**Lignes** (pattern `SupplyChainXApplication` — livraison) : `article_id`, désignation,
quantité commandée, **quantité livrée**, motif d'écart.

**Cycle de vie** : BROUILLON → PRÉPARÉE → LIVRÉE | ANNULÉE.

**Règles de stock** :
- LIVRÉE → mouvement `SORTIE` par ligne livrée, référence `BL:{bon}:{ligne}` (idempotent).
- **Garde 409** : la validation est refusée si le stock disponible ne couvre pas les quantités
  à livrer (mêmes lignes déjà tracées exceptées) — cohérent avec la garde des mouvements manuels.

## 4. Bon de versement (BV)

**Champs** : client, facture liée, date (requise), montant (requis > 0), mode
(ESPÈCES/CHÈQUE/VIREMENT/VERSEMENT BANCAIRE — requis), banque, n° bordereau, statut, observations.

**Cycle de vie** : SAISI → VERSÉ → COMPTABILISÉ.

**Règle de trésorerie** : dès qu'un BV porte une `facture_id`, le `montant_paye` de la facture
est **recalculé intégralement** = Σ BV (VERSÉ + COMPTABILISÉ) + Σ paiements enregistrés.
Le recalcul intégral rend l'opération **idempotente par nature** (pas de cumul en double).
- montant payé ≥ TTC > 0 → statut **PAYÉE** ;
- 0 < montant payé < TTC → **PARTIELLEMENT_PAYÉE** (et fait redescendre PAYÉE si un versement
  est supprimé) ;
- une facture **ANNULÉE n'est jamais retouchée** (le montant payé est mis à jour, pas le statut).
La suppression d'un BV déclenche le même recalcul.

## 5. Facture pro-format (PF)

Document **non comptabilisant** : il n'ouvre aucun droit et ne touche ni journal ni stock.
Champs : client (requis), date d'émission (requise), date de validité, statut
(BROUILLON/ÉMISE/ACCEPTÉE/CONVERTIE/EXPIRÉE), conditions. Lignes tarifées standard
(désignation, quantité, PU, remise, TVA) avec totaux HT/TVA/TTC automatiques —
même moteur que devis/commandes/factures. La conversion en facture définitive reste un acte
manuel (créer la FAC puis marquer la PF CONVERTIE) : aucune automatisation non demandée.

## 6. Facture (existant, amélioré)

Le cycle comptable v9 (journal 411/44571/70x à l'ÉMISE, contrepassation à l'ANNULÉE,
gardes HT+TVA=TTC, interdiction de retour en brouillon) est inchangé. Améliorations v9.5.0 :
- **montant_paye** alimenté automatiquement par les bons de versement (§4) ;
- **impression professionnelle** (§8) avec droit de timbre et déjà-payé affichés.

## 7. Pipeline commercial & indicateurs GDS

- `GET /api/ventes/pipeline` (vue « Pipeline commercial ») : nb d'opportunités, montant total,
  **montant pondéré** = Σ montant_estime × probabilité_pct / 100, ventilation par étape.
  Pattern `Mahith0534/Prospect_Pulse` (scoring de propension → priorisation). La probabilité
  est bornée 0-100 % à l'écriture (garde 400).
- `GET /api/stocks/indicateurs?jours=90` (vue « Indicateurs GDS ») : valeur du stock
  (stock × prix d'achat), articles sous minimum, sorties en valeur/quantité sur la fenêtre
  (bornée 1..3650 j — 400 sinon), rotation annualisée = sorties/valeur × 365/j × 100,
  couverture moyenne = stock total / consommation quotidienne (null si pas de consommation).

## 8. Impression des documents

`printDoc(model, id)` remplit une zone `#print-area` (masquée à l'écran) puis `window.print()` ;
CSS `@media print` n'imprime que le document. Contenu : logo ISSINDUST, fiche entreprise
(nom, adresse, NIF, NIS, NRC, AI, RIB — exposée par `/api/me` depuis `Config.ENTREPRISE`),
numéro du document, parties (client/fournisseur/facture), champs d'en-tête (dates, statut,
mode de paiement…), tableau de lignes (tarifées ou quantités), totaux HT/TVA/TTC
(+ droit de timbre et déjà payé pour la facture), notes, **zones de signature** (« bon pour
accord » côté destinataire), pied « ISO 9001:2026 ».

## 9. Points de vigilance (vérité)

- **Droit de timbre** : le taux n'est pas confirmé par une source officielle consultable ;
  il reste un champ **saisi manuellement** sur la facture. À faire valider par votre comptable.
- Le rendu visuel de l'impression dépend du navigateur (marges, en-têtes/pieds d'impression
  système) : valider une fois sur votre imprimante.
- Les patterns cités proviennent de l'**étude de structure** des dépôts ; aucun code n'a été
  copié et les licences des dépôts d'inspiration doivent être citées si vous redistribuez
  le logiciel (usage interne ISSINDUST : sans objet).

## 10. Sources des patterns (11 dépôts fournis)

| Dépôt | Exploitation réelle |
|---|---|
| `Faneva01/gestion_achats` | **Fort** : entités Reception/LigneReception (quantités BL/reçues/acceptées/refusées + motif), Proforma, Paiement → BR, PF, BV |
| `MouadHallaffou/SupplyChainXApplication` | **Moyen** : module livraison → BL |
| `Mahith0534/Prospect_Pulse` | **Moyen** : propension/priorisation → pipeline pondéré |
| `Dami-4-21/bthere-sales-intelligence` | **Faible** : orientations sales intelligence (aucun schéma repris) |
| `nomic-ai/gpt4all`, `api-evangelist/leo`, `alirezarezvani/claude-skills`, `EvansNzati007/GestionPharmacie`, `mkyanis2021-web/gestion-achat`, `AMANI-Jonam/…TEAM-462`, `Funkmyster/awesome-supply-chain` | **Nulle ou négligeable** : explorés, aucun schéma de données transposable (TEAM-462 = config Laravel ; GestionPharmacie = projet Eclipse vide d'entités pertinentes ; awesome-supply-chain = annuaire de liens) |

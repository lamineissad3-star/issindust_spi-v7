# Export analytique BI — contrat de données

**Endpoint** : `GET /api/analytics/operations.csv?jours=90`  
**But** : faciliter un modèle Power BI / tableur local sans introduire de dépendance ou transfert cloud. L'endpoint est explicitement déclenché par l'utilisateur; il journalise l'export. L'export est limité aux faits agrégés ci-dessous et n'inclut ni identifiants d'opérateurs, ni client, ni référence de document.

## Sécurité et gouvernance

- L'utilisateur doit avoir l'accès au tableau de bord; seuls les domaines pour lesquels il a `can_view` sont interrogés. L'absence d'accès à tous les domaines retourne 403.
- Les cellules CSV débutant, après espaces/contrôles, par `=`, `+`, `-` ou `@` sont neutralisées pour les tableurs.
- L'archive est créée dans le répertoire d'exports local configuré et son action est inscrite au journal.
- Ne pas ouvrir automatiquement dans un outil externe et ne pas partager un export sans appliquer les règles internes de confidentialité et de conservation.
- Cet export constitue un point de départ, pas une définition comptable/statistique certifiée. Vérifier les données sources, le fuseau/calendrier et les règles métier avant toute décision.

## Schéma CSV (format long)

| Colonne | Signification |
|---|---|
| `date_periode` | Date de l'événement source (grain journalier), pas nécessairement date de comptabilisation |
| `atelier` | Atelier source ou `Tous ateliers` / `Non renseigné` |
| `domaine` | Production, flux, qualité, énergie, maintenance ou finance |
| `indicateur` | Nom stable de mesure |
| `valeur` | Valeur agrégée (décimales arrondies à 3 chiffres) |
| `unite` | Unité fournie; les indicateurs de nature distincte ne doivent pas être additionnés ensemble |
| `enregistrements` | Nombre d'enregistrements source dans le groupe; dénominateur du taux qualité |
| `source` | Table et précision sémantique du calcul |

La période `jours` est bornée par le validateur de l'application. Les jours sont filtrés par date SQLite; une date source future est exclue uniquement pour les factures. Les données historiques avec date future doivent être contrôlées dans les modules sources.

## Mesures et limites

- **OEE_TRS (%)** : moyenne arithmétique des relevés OEE journaliers/atelier, non pondérée par temps planifié. Ce n'est pas un TRS global consolidé; vérifier disponibilité/performance/qualité et le calendrier de production avant comparaison.
- **Temps_arret (min), pièces bonnes/rebut** : sommes des relevés OEE par date et atelier.
- **Signaux Andon** : nombre de signaux, rouges et oranges par date/atelier; ce ne sont pas des incidents uniques ni un taux de réponse.
- **Controles, Non_conformites, Taux_NC (%)** : contrôles et non-conformités groupés par date/atelier; le taux utilise `100 × NC / contrôles`. Définition selon `quality_controls.resultat`.
- **Electricite (kWh), Gaz (m3), Surface_produite (m2)** : sommes des relevés par date/atelier. Les intensités doivent être calculées avec un dénominateur de même périmètre et période, validé localement.
- **Temps_arret_OT (h), Cout_OT (DZD)** : OT de maintenance clôturés par date et atelier. Les coûts sont ceux saisis dans les OT, pas une valorisation comptable certifiée.
- **CA_facture_HT, Facture_TTC (DZD)** : sommes des factures non annulées/non brouillon, selon `date_facture` (période d'émission, pas date d'encaissement). Le code ne reconstruit pas la TVA, les avoirs, la balance client ou le chiffre d'affaires comptabilisé; effectuer une réconciliation comptable avant usage externe.
- **Montant_paye_saisi_factures (DZD)** : total du champ `montant_paye` pour les factures dont la date d'émission tombe dans la période (cohorte de factures), non un flux de caisse par date de paiement. Ni preuve bancaire, ni rapprochement.

## Import Power BI (proposition)

1. Importer le CSV comme table de faits `FactOperations`.
2. Convertir `date_periode` en Date, `valeur` en nombre décimal et `enregistrements` en entier; conserver `unite`, `domaine`, `indicateur`, `atelier`, `source` comme dimensions descriptives.
3. Créer une table calendrier locale et une relation un-à-plusieurs vers `FactOperations[date_periode]`.
4. Utiliser les filtres `domaine`, `indicateur`, `atelier` et respecter les unités. Ne pas sommer des lignes dont les indicateurs ou unités diffèrent.
5. Étiqueter les OEE de cet export « moyenne non pondérée des relevés »; utiliser une mesure pondérée uniquement si le temps planifié fiable est disponible et validé.
6. Réconcilier les indicateurs financiers avec le grand livre et la trésorerie avant communication; documenter le propriétaire, la fréquence de rafraîchissement et les contrôles qualité.

Aucune conformité ISO, comptable, fiscale ou de protection des données n'est revendiquée par cet export.

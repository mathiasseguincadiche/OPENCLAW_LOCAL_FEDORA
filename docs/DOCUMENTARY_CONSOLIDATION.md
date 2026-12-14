# Consolidation et excellence documentaire multiformat

**Statut : programme approuvé, réalisation progressive.** Les critères ci-dessous sont des objectifs de livraison, pas des preuves de fonctionnement. La référence opérationnelle reste [STATUS](../STATUS.md). Les qualifications C11/C12 restent obligatoires.

## Invariants

Sept rôles, trois modèles locaux, OpenClaw et Ollama, worker central, approbations humaines et séparation GitHub public / Notion privé. Aucun shell libre, aucun modèle distant, aucune publication automatique. Conserver les procédures d'installation et les sources Draw.io/SVG.

## Lots et critères de clôture

| Lot | Périmètre | Critère |
| --- | --- | --- |
| A01 | Cohérence sécurité et routage | Guides actifs alignés et test de non-régression |
| A02a | Intégrité des sauvegardes et accès Web | Restauration en zone privée avant publication, refus des archives ambiguës, tests négatifs |
| A02b1 | Copie chiffrée | Module opérateur age, restauration vérifiée, tests négatifs et recette native C12 |
| A02b2 | Dette et confidentialité | [Frontières de confiance](TRUST_BOUNDARIES.md), inventaire historique, tests adversariaux et clarification des guides |
| B | Contrat documentaire commun | [Contrat V1](DOCUMENT_SPEC_V1.md), validation stricte, sources et identité propres au projet |
| C1 | DOCX/PDF/ODT structurés | [Moteur imprimé](PRINT_DOCUMENTS.md), identité, listes, tableaux, source et manifeste |
| C2 | Composition imprimée | [Médias locaux et liens internes](PRINT_DOCUMENTS.md), finitions et pagination à qualifier en G |
| D1 | PPTX natif | [Moteur de présentation](PRESENTATION_DOCUMENTS.md), compositions et notes éditables |
| D2a | PPTX enrichi | Tableaux, médias locaux et graphiques natifs |
| D2b | Rendu PPTX | [Conversion PDF optionnelle](PRESENTATION_DOCUMENTS.md) et contrôles structurels |
| E | XLSX | [Feuilles, tableaux et graphiques](SPREADSHEET_DOCUMENTS.md), agrégats bornés et contrôle du cache ; recalcul Office à qualifier |
| F | Médias | Draw.io/SVG et images locales, légendes, alt et références |
| G | Recette visuelle | [Contrôles Atlas G1](validation/ATLAS_DOCUMENT_G1.md), rendu local puis revue Qwen bornée, corrections et revue humaine |
| H1 | Office géré | [PPTX/XLSX et sources JSON](MANAGED_OFFICE_EXPORTS.md), outil, collecte et reçus |
| H2a | Imprimés gérés | [DOCX/PDF/ODT Premium et source JSON](MANAGED_OFFICE_EXPORTS.md) |
| H2b | Médias gérés | [Paquet approuvé par tâche, sources et empreintes](MANAGED_DOCUMENT_MEDIA.md) |
| H2c | GitHub | [Markdown public issu du contrat V1](GITHUB_DOCUMENT_RENDER.md), sans publication |
| H2d | Notion | [Wiki privé issu de V1 et prévalidation native](NOTION_DOCUMENT_RENDER.md) |
| H2e | Cohérence | [Comparaison des reçus, blocs et sources](DOCUMENT_COHERENCE.md) |
| H2f | Validation | [Revue multiformat dans le circuit indépendant](DOCUMENT_COHERENCE.md), refus des PASS divergents et approbations |
| I | Non-régression | [Campagne Atlas multiformat](validation/ATLAS_DOCUMENTARY_I.md), sept supports, mutations et preuve CI liée au SHA |
| J | Réception native | C11/C12, [mission Atlas réelle à 18 cas](validation/EDITORIAL_ACCEPTANCE.md), contrôle Office, multiformat et revue humaine |

## Règles de livraison

Le moteur doit distinguer spécification, artefact éditable et rendu. Les générateurs PPTX et XLSX sont intégrés et contrôlés structurellement (lots D et E) ; distinguer cette preuve logicielle de la réception native du rendu, de l'édition et du recalcul. Ne pas confondre lecture textuelle et lecture visuelle. Aucun téléchargement implicite de ressources, aucun macro-code, aucun lien externe actif non approuvé, aucun écrasement des sources. Les dépendances doivent être verrouillées et auditées selon le contrat existant.

Pour le DOCX/PPTX, comparer le rendu local au document source ; pour XLSX, vérifier aussi les calculs avec un moteur approprié. Les alertes de vision restent consultatives. Les captures et preuves privées restent hors Git. Un contrôle structurel ou une CI verte ne certifie pas la qualité graphique.

La [campagne Atlas](validation/EDITORIAL_ACCEPTANCE.md) sert de base à la réception. Ne pas utiliser OpsDesk réel comme banc d'essai. Les notes de qualité cibles ne sont pas des résultats mesurés.

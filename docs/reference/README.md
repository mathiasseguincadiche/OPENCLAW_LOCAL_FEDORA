# Références techniques

Cette section s’adresse à une personne souhaitant vérifier **pourquoi** l’atelier est construit ainsi et **comment** ses protections fonctionnent. Pour l’installation quotidienne, préférer [le guide court](../INSTALLATION_SIMPLE_FEDORA45.md).

| Sujet | Document et source de vérité |
| --- | --- |
| Choix des trois modèles locaux | [Décision de modèles](../DECISION_MODELE.md) · [Modèles des rôles](../../config/core/agents.yaml) · [Politique d'inférence](../../config/core/model_routing.yaml) |
| OpenClaw et Ollama | [Intégrité de l’installation](../INSTALLATION_INTEGRITE.md) · [Versions déclarées](../../config/runtime_versions.yaml) |
| Dépendances Python | [Verrou des versions de production](../PYTHON_RUNTIME_LOCK.md) |
| Ancienne passerelle cloud (retirée) | [Archive de la passerelle](../archives/2026/PASSERELLE_CLOUD.md) · [Garde local uniquement](../../config/model_catalog.yaml) |
| Recherche Web privée | [Mode Web privé](../WEB_ACCESS_PRIVATE_MODE.md) |
| Recherche, preuves et citations | [Recherche locale et sources](../RECHERCHE_LOCALE_SOURCES.md) |
| Taille des prompts et outils | [Prompts](../PROMPTS.md) · [Sept rôles](../../config/core/agents.yaml) |
| Préférences d’apprentissage approuvées | [Guide Apprendre](../fiches/05-apprendre.md) · [Fiche mentor dans le code](../../src/clawfedora/mentor.py) |
| Contrats d’évaluation (technique et pédagogique) | [Sept scénarios techniques](../EVALUATION_AGENTS.md) · [Dialogues pédagogiques /20](../EVALUATION_PEDAGOGIE.md) · [Jeux de tests](../../config/evals) |
| Streaming expérimental | [SSE canary](../STREAMING_SSE_PREPARATION.md) |
| Fichiers et responsabilités | [Architecture expliquée](../fiches/11-comment-ca-marche.md) · [Sécurité](../../SECURITY.md) |

Pour l'état actuel, consulter [STATUS](../../STATUS.md). L'[audit du code source du 27 octobre 2026](../AUDIT_SOURCE_2026_10_27.md) conserve les constats de sa révision historique.
La [revue documentaire du 20 octobre](../archives/2026/AUDIT_DOCUMENTATION_2026_10.md) conserve son périmètre historique.

Les fichiers YAML/JSON du dossier `config/` et le code de `src/` font foi lorsqu’une version, un plafond ou un chemin change. La documentation doit suivre **la même PR**.

## Architecture, modèles et performance

- [Transition vers OpenClaw natif — étude G05-T0 et ADR-G05-001](../ARCHITECTURE_TRANSITION_OPENCLAW.md) : décision validée, réalisation non commencée.
- [Gestion des changements et cohérence documentaire — étude G11-0](../ARCHITECTURE_G11_GESTION_CHANGEMENTS.md) : proposition à valider, aucun code.

- [Qualification des trois modèles sur cible](../EXCELLENCE_NATIVE_QUALIFICATION.md)
- [Profils d'inférence](../EXCELLENCE_INFERENCE_PROFILES.md)
- [Sélection expérimentale des modèles](../EXCELLENCE_MODEL_SCREENING.md)
- [Comparaison des finalistes](../EXCELLENCE_FINALISTS.md)
- [Corpus de confirmation](../EXCELLENCE_HOLDOUT.md)
- [Amélioration des rôles](../EXCELLENCE_ROLE_COACHING.md)
- [Chaîne d'excellence](../EXCELLENCE_CHAIN.md)
- [Mesures historiques Qwen et Ornith](../PERFORMANCES_QWEN_ORNITH.md)
- [Comparatif CPU historique à deux modèles](../LOCAL_MODEL_COMPARISON.md)
- [Profils GPU facultatifs](../PROFILS_GPU_EXPERIMENTAUX.md)
- [Performance des projets longs](../PERFORMANCE_PROJETS_LONGS.md)
- [Continuité des projets](../PROJETS_LONGUE_DUREE.md)
- [Optimisation des agents et de la recherche](../OPTIMISATION_AGENTS_LOCAUX_INTERNET.md)
- [Qualification de la recherche locale](../QUALIFICATION_RECHERCHE_LOCALE.md)

## Documents, graphisme et production multiformat

- [Contrat documentaire V1](../DOCUMENT_SPEC_V1.md)
- [Cohérence entre supports](../DOCUMENT_COHERENCE.md)
- [Cohérence éditoriale](../EDITORIAL_COHERENCE.md)
- [Cycle de production et de revue](../EDITORIAL_CYCLE.md)
- [Documents imprimés PDF, DOCX et ODT](../PRINT_DOCUMENTS.md)
- [Présentations PPTX](../PRESENTATION_DOCUMENTS.md)
- [Tableurs XLSX](../SPREADSHEET_DOCUMENTS.md)
- [Exports Office gérés](../MANAGED_OFFICE_EXPORTS.md)
- [Médias documentaires gérés](../MANAGED_DOCUMENT_MEDIA.md)
- [Diagrammes et médias](../DOCUMENT_DIAGRAM_MEDIA.md)
- [Catalogue Draw.io local](../DRAWIO_CATALOGUE_LOCAL.md)
- [Exigences graphiques](../EXCELLENCE_GRAPHIQUE.md)
- [Studio graphique](../GRAPHIC_STUDIO.md)

## GitHub : préparation, contrôle et publication

- [Rendu documentaire GitHub](../GITHUB_DOCUMENT_RENDER.md)
- [Frontières documentaires](../GITHUB_DOCUMENTARY_BOUNDARIES.md)
- [Inventaire documentaire](../GITHUB_DOCUMENTARY_INVENTORY.md)
- [Contrôle des liens](../GITHUB_DOCUMENTARY_LINKS.md)
- [Cohérence des documents](../GITHUB_DOCUMENTARY_COHERENCE.md)
- [Corrections documentaires](../GITHUB_DOCUMENTARY_CORRECTIONS.md)
- [Vérification documentaire](../GITHUB_DOCUMENTARY_VERIFICATION.md)
- [Contrôles en CI](../GITHUB_DOCUMENTARY_CI.md)
- [PR et projet en cours](../GITHUB_PR_PROJET_EN_COURS.md)
- [Actualisation des snapshots](../GITHUB_SNAPSHOT_REFRESH.md)

## Notion : structure, contenu et revue

- [Parcours de formation](../NOTION_CURRICULUM.md)
- [Rendu de documents](../NOTION_DOCUMENT_RENDER.md)
- [Détection des doublons](../NOTION_DUPLICATES.md)
- [Enrichissement](../NOTION_ENRICH.md)
- [Inventaire natif](../NOTION_NATIVE_INVENTORY.md)
- [Non-régression](../NOTION_NON_REGRESSION.md)
- [Rationalisation](../NOTION_RATIONALIZATION.md)
- [Références](../NOTION_REFERENCES.md)
- [Édition riche à segment ciblé](../NOTION_RICH_TEXT.md)
- [Source de vérité](../NOTION_SOURCE_TRUTH.md)
- [Audit par le worker](../NOTION_WORKER_AUDIT.md)

## Exploitation, continuité et preuves

- [Copies de sauvegarde chiffrées](../ENCRYPTED_BACKUPS.md)
- [Image de validateurs hors réseau](../IMAGE_VALIDATEURS_OFFLINE.md)
- [Preuves de jalons InfraOps](../PREUVES_JALONS_INFRAOPS.md)
- [Streaming des discussions natives](../STREAMING_DISCUSSIONS_NATIVES.md)
- [Téléchargements des livrables](../TELECHARGEMENTS_DISCUSSIONS.md)

## Constats datés et résultats de campagnes

- [Audit de consolidation du 23 novembre](../AUDIT_CONSOLIDATION_20261123.md)
- [Audit de maintenance du 23 novembre](../AUDIT_MAINTENANCE_20261123.md)
- [Résultats de sélection, run 45769070175](../EXCELLENCE_SCREENING_RESULTS_45769070175.md)

Les résultats datés restent attachés à leur révision et à leur protocole. Pour les essais à réaliser, utiliser [l'index des recettes](../validation/README.md).

[← Sommaire de la documentation](../README.md)

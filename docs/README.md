# Documentation de l’Atelier IA

**Réception à réaliser sur le PC :** [recette globale de l’Atelier natif](RECETTE_GLOBALE.md).
Le mode plan ne déclenche aucune installation, inférence ou opération distante.

**Point d’entrée unique** : cette page oriente vers la procédure adaptée à ton besoin, sans demander de lire toute l’architecture. L’environnement cible est **Fedora 45 Workstation / GNOME 51**, avec les données de l’atelier sur le volume secondaire **`/data/IA/Openclaw/`**.

> **Règle de lecture :** un test de CI réussi n’équivaut pas à une réception du logiciel sur le PC Fedora/Intel Arc B580. Les fonctions facultatives ou expérimentales sont identifiées comme telles. L’état réel est dans [STATUS](../STATUS.md).

## Commencer simplement

| Je veux… | Ouvrir |
| --- | --- |
| Comprendre le projet en quelques minutes | [Présentation](../README.md) puis [Guide de découverte](GUIDE.md) |
| Savoir dans quel ordre le projet se termine | [Ordre de finalisation](PROGRAMME_CLAWFEDORA_EXCELLENCE.md#ordre-de-finalisation-décision-d1) : le logiciel d'abord, le PC en dernier |
| Vérifier le bilan final et les conditions de passage | [Bilan F06f](audits/2026-12-14/F06F.md) |
| Savoir si le logiciel est prêt, et ce qui reste à faire | [Qualification V1](validation/V1_QUALIFICATION.md) |
| Préparer ma campagne, de la référence gelée à la réception (dernière phase) | [Carnet opérateur E00](validation/EXCELLENCE_E00_CARNET.md) |
| Faire les essais sur le PC, commande par commande (dernière phase) | [Essais N01 à N16 et mesures B580](validation/RECEPTION_N01_N16.md) |
| Essayer Fedora sur la machine avant installation (recommandé, dernière phase) | [Live USB : contrôle matériel et limites](LIVE_USB_FEDORA45_PREQUALIFICATION.md) |
| Installer Fedora et l’atelier | [Installation simple et vérification unique](INSTALLATION_SIMPLE_FEDORA45.md) |
| Réceptionner l’atelier sur le PC, étape par étape | [Recette globale native](RECETTE_GLOBALE.md) |
| Vérifier que mon installation fonctionne | [Premiers essais](fiches/02-premier-essai.md) : **`./menu.sh --action quick-check`** |
| Discuter avec le mentor ou un spécialiste | [Fiche 03 — Discussion](fiches/03-discuter.md) |
| Créer ou reprendre un projet | [Fiche 04 — Atelier Projets](fiches/04-atelier-projets.md) |
| Suivre les conséquences documentaires d’un changement | [Dossier de changement, missions de mise à jour et publications suivies](G11_CHANGEMENT.md) |
| Savoir ce qui est réellement testé | [État et limites](../STATUS.md) |

## Les 11 fiches pédagogiques

Les fiches sont un **parcours de référence**, pas onze étapes obligatoires à exécuter.

| Découverte et utilisation | Configuration et maintenance |
| --- | --- |
| [01 — Installer](fiches/01-installer.md) | [07 — Rôles et outils](fiches/07-roles-et-outils.md) |
| [02 — Premier essai](fiches/02-premier-essai.md) | [08 — Réglages](fiches/08-reglages.md) |
| [03 — Discuter](fiches/03-discuter.md) | [09 — Entretenir et sauvegarder](fiches/09-entretenir.md) |
| [04 — Atelier Projets](fiches/04-atelier-projets.md) | [10 — Dépanner](fiches/10-depanner.md) |
| [05 — Apprendre](fiches/05-apprendre.md) | [11 — Architecture expliquée](fiches/11-comment-ca-marche.md) |
| [06 — Fichiers et schémas](fiches/06-fichiers-et-schemas.md) | |

## Trouver une référence ou une preuve

Pour une recherche approfondie, les trois index suivants évitent de parcourir tout le dépôt :

| Je cherche… | Index de référence |
| --- | --- |
| Les contrats, moteurs, outils et décisions techniques | [Références techniques par domaine](reference/README.md) |
| Les protocoles de test, campagnes et critères de réception | [Validation et preuves](validation/README.md) |
| Une décision ou une architecture ancienne | [Archives de conception](archives/2026/README.md) |

Les références expliquent le fonctionnement ; les recettes expliquent comment le vérifier. Les archives conservent leur périmètre historique. Aucun index ne constitue une preuve de réception sur le PC.

## Choisir les modèles selon le travail

[Architecture locale Qwen, Ornith et Gemma](ARCHITECTURE_LOCALE_QWEN_ORNITH.md)
décrit les sept rôles. Qwen sert le mentor et la vision, Ornith sert l’ingénieur
DevOps et Gemma est affecté aux cinq autres rôles.
La [boucle Ornith](BOUCLE_ORNITH_EDIT_TEST.md) nécessite une image
de validation locale approuvée ; aucune publication automatique.

## Sources de projets : GitHub et Notion

Les [frontières de confiance et composants historiques](TRUST_BOUNDARIES.md) distinguent données, propositions, preuves et autorisations. La recette adversariale native reste requise.

[Importer un commit GitHub ou des pages Notion en lecture seule](INTEGRATION_GITHUB_NOTION.md)
explique comment créer des snapshots vérifiables, conserver la séparation
code/portfolio et formation personnelle, et protéger les notes Notion
sur le PC, sans aucun modèle cloud. L'intégration nécessite un projet
`INTAKE_READY` et une action explicite en CLI ; le chat n'interroge
pas encore les API directement.

## Standard éditorial transversal

Les [simulations révisées Atlas](editorial-demo/after-d08/README.md) et la [revue de préparation après #505](audits/2026-12-12/README.md) relient la charte aux livrables générés. La [revue de finition F04](audits/2026-12-14/README.md) distingue les corrections documentaires et la qualification encore nécessaire. Les [démos synthétiques R14](validation/R14_SYNTHETIC_DEMOS.md) exercent le comparateur sans modèle ; les recettes [D08](validation/DRAWIO_D08_OFFLINE.md) et [R14 réelle](EXCELLENCE_REDACTIONNELLE.md) restent à réaliser sur cible.

[Programme de consolidation documentaire multiformat](DOCUMENTARY_CONSOLIDATION.md) : périmètre, priorités et critères de réception des prochains lots. Les capacités cibles restent distinctes des fonctions déjà intégrées et de leur réception native.

Le [schéma du secrétariat documentaire](SOCLE_EDITORIAL.md#secrétariat-documentaire) montre comment un gabarit prévalidé guide les livrables locaux, GitHub et Notion.

La [relecture linguistique R02/F03](validation/RELECTURE_LINGUISTIQUE_R02.md) documente la comparaison des correcteurs et les conditions d'une activation future. Aucun correcteur externe n'est activé par défaut.

Le [socle éditorial](SOCLE_EDITORIAL.md) fixe la palette, la typographie, les statuts et les règles communes à GitHub, Notion, Word, ODT, PowerPoint et aux tableurs. Le [standard d'excellence éditoriale V2](EXCELLENCE_EDITORIALE.md) réunit la grille pondérée, les critères bloquants, la séparation GitHub/Notion et les [démonstrations](editorial-demo/README.md). La [direction artistique Premium V2](EDITORIAL_PREMIUM_V2.md) ajoute un moteur d'identité graphique et de nouveaux blocs Notion. Le rendu natif reste une réception distincte.

La [bibliothèque pédagogique et le protocole de lecture](PEDAGOGIE_UNIVERSELLE.md) donnent des exemples rédigés et des critères de compréhension, de continuité et d'accessibilité sans classer le lecteur.

## Construire un wiki Notion premium

Le [studio Notion](NOTION_STUDIO.md) prépare un wiki neuf, ses médias locaux et sa base de suivi dynamique, avec validation opérateur.

La [charte universelle des wikis Notion](NOTION_WIKI_DESIGN_SYSTEM.md)
standardise la page d'accueil, les exercices, la navigation, les
illustrations et les preuves. Les [gabarits Notion](../templates/notion/accueil-wiki.md)
sont fournis pour préparer une proposition avant validation humaine.
Les sept agents actuels sont spécialisés sur la conception, la rédaction
et l'audit. Un [éditeur Notion à portée contrôlée](NOTION_CONTROLLED_WRITES.md)
propose un diff avant modification d'un bloc textuel simple, avec consentement
humain. Le [workflow multi-blocs](NOTION_MULTI_BLOCK.md) prépare ensuite
jusqu'à cinq corrections textuelles ciblées avec inventaire et approbation
commune du plan exact ; il ne crée pas de pages et ne modifie pas les blocs riches.
Le [panneau Notion local](NOTION_DASHBOARD.md) offre la consultation des blocs,
les diffs et l'approbation humaine depuis l'atelier.
Le [mode riche à segment ciblé](NOTION_RICH_TEXT.md) préserve les annotations, les liens
voisins et les icônes/couleurs des encadrés existants.
Le [mode tableaux et images](NOTION_TABLES_IMAGES.md) apporte l'inventaire
et la modification contrôlée d'une cellule ou d'une légende existante.
La [création éditoriale de page fille](NOTION_EDITORIAL_CREATION.md) ajoute un
plan JSON borné et une approbation opérateur ; pas de publication autonome.

## Méthodes d'amélioration des agents et des outils

Le [programme ClawFedora Excellence](PROGRAMME_CLAWFEDORA_EXCELLENCE.md) constitue la feuille de route E00–E13 pour les usages InfraOps. Il prolonge les chantiers existants, sans les remplacer : réception native, intelligence, recherche, mémoire, orchestration, documents, navigateur, bureau, DevOps, GitHub/Notion, pédagogie, performance et sécurité. Les objectifs restent distincts des preuves d'exécution.

Les [méthodes V26 adaptées aux sept agents](METHODES_V26_CLAWFEDORA.md)
décrivent les compositions Draw.io supplémentaires, l'audit d'impact
GitHub/Notion à partir d'un snapshot local, la revue des quatre parcours
de lecture et les contrats de passation/réception. Aucun Skill n'est
installé ; la validation sur Fedora reste une étape séparée.

## Interface unique : discussions et pilotage

[Transition vers OpenClaw natif — étude G05-T0 et ADR](ARCHITECTURE_TRANSITION_OPENCLAW.md) : décision de faire de la Control UI et de la TUI/CLI d'OpenClaw l'environnement utilisateur exclusif en cible. Le document fournit la cartographie, les risques et le plan G05-T1..T7. Décision validée, réalisation faite et répétée hors du poste, réception à faire (G05-T1, T2a, T2b, [T3](validation/G05_T3_PROJECTS_READ.md), [T4a](validation/G05_T4A_MISSIONS.md), [T4b](validation/G05_T4B_DIALOGUES.md), [T5a](validation/G05_T5A_INTEGRATIONS.md), [T5b](validation/G05_T5B_PIECES_JOINTES.md) et [T5c](validation/G05_T5C_COMPACTION.md) fusionnés ; [T5d](validation/G05_T5D_GITHUB_NOTION.md) fusionné ; [T6a](validation/G05_T6A_RELAIS.md) fusionné ; [T6b](validation/G05_T6B_BASCULE.md) fusionné ; [T7](validation/G05_T7_CONSOLIDATION.md) fusionné, avec ce qui est prouvé et ce qui manque) : l'Atelier ci-dessous reste l'interface actuelle.

[Registre des décisions d'architecture](REGISTRE_DECISIONS_ARCHITECTURE.md) : décisions prises par Mathias (R03, R04) et composants ajoutés par G05 (porte d'inférence, catalogue de modèles, garde local), avec versions, sauvegarde, reprise et maintenance, et décisions encore demandées.

[L'Atelier natif avec Ollama / OpenClaw](ATELIER_UNIQUE_CHAT_OLLAMA.md)
réunit les conversations, les sept agents, les projets et les espaces
GitHub/Notion dans une seule application sur `127.0.0.1:18890`.
Le diagnostic Fedora et l’inventaire Flatpak s’effectuent en lecture seule.
Le dossier de projet présente la mission et les contrôles de la
[reprise `!continuer`](validation/CONTINUITY_ACCEPTANCE.md).
Le tableau de bord présente les **Autorisations visuelles**.
[Observation dans Chromium](NAVIGATEUR_ISOLE.md) · [Bureau Wayland](BUREAU_WAYLAND.md) · [Revue visuelle locale et récupération](OBSERVATION_VISION.md).
Les actions restent approuvées individuellement ; les essais natifs restent C12.

## Interface moderne de l'atelier local

Le [design system InfraOps Studio](WORKBENCH_UI_DESIGN.md) unifie les
espaces Projets, GitHub et Notion : navigation claire, onglets accessibles,
formulaires mieux agencés et mode sombre. Aucun changement de privilèges.
Le rendu sur Fedora doit encore être réceptionné réellement.

## GitHub dans le tableau de bord et le chat

[Guide de l'intégration GitHub dans l'atelier](GITHUB_CHAT_DASHBOARD.md) : panneau local et manifestes approuvés. Aucun mot de passe n'est demandé dans le navigateur.

## Réception graphique réelle : navigateur Fedora, Notion et GitHub

La [recette visuelle native](validation/VISUAL_RECEPTION_NATIVE.md) propose
des captures Playwright opt-in en bureau clair/sombre et largeur mobile,
avec SHA-256, métriques DOM et grille de revue humaine. Aucune capture de
compte privé n'est intégrée à Git ou publiée automatiquement.

## Créer et protéger un dépôt GitHub

Le [guide de création GitHub et de protections](GITHUB_REMOTE_SETUP.md) présente les plans privés par défaut, les rulesets, l'audit des permissions et les limites d'accès GitHub. Les écritures nécessitent une empreinte de plan approuvée.

## Responsabilités et PR GitHub sous approbation

Le [workflow GitHub de l'atelier](GITHUB_PUBLICATION_WORKFLOW.md)
attribue les rôles : DevOps responsable du dépôt, rédacteur responsable
éditorial, auditeur pour la contre-vérification, utilisateur pour
l'autorisation et la fusion. Il documente
`clawfedora-github-scaffold` (création locale) et
`clawfedora-github-pr` (prévisualisation puis **PR brouillon** autorisée).
Sans `--apply`, aucune écriture distante n'est effectuée.

## Créer et auditer un dépôt GitHub premium

La [charte universelle GitHub](GITHUB_REPOSITORY_DESIGN_SYSTEM.md)
définit les sept gabarits, la lecture par niveaux, les schémas
Draw.io/SVG, les preuves et les protections avant PR.
L'outil local `clawfedora-github-audit --path /chemin/vers/depot`
inspecte **sans réseau ni écriture** les liens et signaux documentaires
d'un clone ou d'un snapshot GitHub importé.

Le rapport est un inventaire statique, pas une note de qualité absolue,
un état de CI, une validation de rendu GitHub ni un déploiement de VM.

## Référence métier InfraOps

[OpsDesk : architecture du laboratoire et besoins concrets des sept agents](CAS_USAGE_INFRAOPS_OPSDESK.md)
met en relation Terraform/libvirt, Rocky Linux, Docker Compose, K3s, CI/GHCR,
observabilité, restauration et preuves individuelles. La nouvelle suite
`clawfedora-evals --suite infraops --plan` fournit des cas synthétiques
spécialisés ; elle **n'exécute aucun modèle** et ne remplace pas une recette
sur Fedora.

La [fiche projet OpsDesk](projets/OPSDESK_FICHE_PROJET.md) se joint à la
création du projet dans l'atelier : architecture V3 figée à trois VM, frontière
entre GitHub public et Notion privé, signature, et règle « guider sans faire
l'exercice ».

## Travailler sans complexité inutile

Commencer par le mentor pour comprendre ou co-construire ; demander directement
un schéma, une recherche ou une rédaction si le besoin est borné. Ne mobiliser
que les spécialistes nécessaires. Pour une réalisation, approuver un plan court,
observer les preuves sur la cible et publier seulement après revue. Les anciens
parcours cloud (y compris FinOps) et Open WebUI ont été retirés ; leurs pages
sont dans les [archives de 2026](archives/2026/README.md). La qualification graphique et matérielle
reste celle de la recette globale.

## Approfondir, sans alourdir le premier démarrage

Les pages ci-dessous sont classées par **ce que tu cherches à faire**.

### Comprendre pourquoi c’est construit ainsi

- [Architecture de l’inférence locale](ARCHITECTURE_LOCALE_QWEN_ORNITH.md) avec trois modèles, sept rôles et un modèle résident à la fois.
- Décision active : [choix des trois modèles locaux](DECISION_MODELE.md).
- Archives de conception : [ancienne architecture hybride](archives/2026/ARCHITECTURE_HYBRIDE.md), [ancienne passerelle cloud](archives/2026/PASSERELLE_CLOUD.md) et [recette FinOps](archives/2026/FINOPS.md). Ces documents décrivent des fonctions retirées.
- [Schémas éditables](diagrams) : les fichiers `.drawio` sont la source, les `.svg` des aperçus.

### Faire une opération précise

- [Stockage EXT4 sur `/data`, permissions et sauvegarde](STOCKAGE_DATA.md).
- [Mode Web privé ou connecté](WEB_ACCESS_PRIVATE_MODE.md) : couper ou rétablir la recherche Web des rôles.
- [Actions Fedora en lecture seule](ACTIONS_FEDORA_LECTURE.md) : ressources, services, réseau et journaux, avec plan et approbation unique.
- [Assemblage de documents professionnels](ASSEMBLAGE_DOCUMENTS.md) : `clawfedora-doc-bundle`, de sections Markdown à un livrable.
- [Parcours DevOps de démonstration](EXEMPLE_PARCOURS_DEVOPS.md) : exemple pédagogique et non preuve d’un déploiement réel.

### Consulter une référence

- [Références d’ingénierie](reference/README.md) : intégrité des composants, sécurité, prompts, fonctionnement interne.
- [Verrou Python et empreintes](PYTHON_RUNTIME_LOCK.md) et [intégrité de l’installation](INSTALLATION_INTEGRITE.md).
- [Consignes pédagogiques et contrôles](PROMPTS.md).

### Vérifier et prouver

- [Réception native et diagnostics facultatifs](validation/README.md) pour le GPU, les sauvegardes et la qualité des agents.
- [Rapports et captures des chantiers C01 à C08](RECETTE_GLOBALE.md#preuves-logicielles-par-chantier) et [feuille de route de consolidation](NOTION_PREMIUM_AGENT_TOOLS.md#feuille-de-route-et-reprise).
- [Audit du code source — 27 octobre 2026](AUDIT_SOURCE_2026_10_27.md) : maturité, anomalies reproduites, priorités et périmètre du test Live.
- [Qualification pédagogique et comparaison des conversations](EVALUATION_PEDAGOGIE.md) : score humain /20, sans validation d’un modèle par la CI.
- [Preuves de CI GitHub et GitLab](PREUVES_CI_GITHUB_GITLAB.md) et [audits des dépendances](audits/2026-11-02/README.md).

### Expérimental ou historique

- Canaries facultatifs : [streaming SSE](STREAMING_SSE_PREPARATION.md), [vision locale](VISION_LOCALE_CANARY.md), [laboratoire DevOps isolé](LABORATOIRE_DEVOPS.md).
- [Plans, audits et décisions historiques de 2026](archives/2026/README.md), dont la [revue documentaire du 20 octobre 2026](archives/2026/AUDIT_DOCUMENTATION_2026_10.md) : un instantané des 43 pages alors présentes ; l’état courant est dans `STATUS.md`.

## Contribuer et vérifier

[Contribuer](../CONTRIBUTING.md) · [Politique de sécurité](../SECURITY.md) · [Historique des changements](../CHANGELOG.md) · [Code source](../src) · [Scripts](../scripts) · [Tests](../tests)

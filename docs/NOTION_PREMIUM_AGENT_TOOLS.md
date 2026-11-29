# Atelier Premium — outillage des agents et feuille de route

## Décision

OpsDesk inspire le standard de qualité, jamais un contenu à recopier. Les chartes universelles [Notion](NOTION_WIKI_DESIGN_SYSTEM.md), [GitHub](GITHUB_REPOSITORY_DESIGN_SYSTEM.md) et [Premium](EDITORIAL_PREMIUM_V2.md) restent les sources de référence. Les sept agents, trois modèles locaux et permissions sensibles restent inchangés.

| Rôle | Contribution |
| --- | --- |
| Chef | Périmètre, plan et critères de revue, inventaire |
| Recherche | Sources effectivement consultées et versions |
| Architecte | Navigation, structures, schémas et compilation de spécification |
| DevOps | Exactitude des commandes, code et preuves sur révision |
| Sécurité | Confidentialité, limites et partage |
| Rédacteur | Production native proposée, compilation, corrections |
| Audit | Inventaire, vérification indépendante, retour au producteur |

## Outils accessibles dans OpenClaw

- `clawfedora_notion_inventory` : pour les sept rôles. Scope relatif au workspace vers un dossier Notion importé contenant .source-provenance.json et les pages Markdown. Inventorie SHA, titres répétés, cinq intitulés de référence et emplacement de l'installation. Ne retourne pas les titres privés ou le contenu des pages ; retourner lire les lignes dans le snapshot si besoin. Les intitulés peuvent être adaptés : absence d'un titre exact est un signal, pas une preuve de défaut. Les répétitions de titres ne justifient aucune suppression. Le snapshot Markdown ne contient pas l'intégralité des données natives. Aucun accès réseau.
- `clawfedora_notion_studio_check` : architecte, rédacteur, auditeur. Utilise le vrai compilateur du studio via editorial_notion.parse/inspect, vérifie l'installation, les cinq espaces et le suivi unique. Entrée JSON au format studio dans content, jusqu'à 8000 octets. Résultat structurel uniquement ; un projet atypique peut justifier une adaptation. Pas de plan d'écriture, de token ou d'API.

Les outils sont enregistrés dans le manifeste natif, filtrés par rôle dans JavaScript et Python et déclarés dans la politique. Le statut d'outillage indique les outils autorisés en plus des validateurs disponibles. Les tests vérifient le refus hors rôle, chemins liés, conservation des octets et erreurs structurelles ; la CI ne démontre pas qu'un modèle sélectionne correctement son outil dans toutes les situations.

## Workflow

Importer la source Notion par le mécanisme existant, puis inventorier la version autorisée, lire les passages et proposer un plan de rationalisation. Le rédacteur prépare une spécification, l'architecte vérifie les espaces et l'auditeur la relit indépendamment. Utiliser le cycle éditorial borné déjà disponible et le studio opérateur avec approbation exacte. Aucune écriture, suppression ou validation d'autonomie par ces outils.

## Feuille de route et reprise

**Programme de consolidation v1.** ClawFedora accompagne l'apprentissage
InfraOps avec une interface native, OpenClaw et les trois modèles locaux
Qwen, Ornith et Gemma. Les choix actifs sont dans
[`model_routing.yaml`](../config/core/model_routing.yaml). Les preuves CI
s'attachent à un SHA. La recette matérielle reste soumise à la décision de
l'opérateur.

### C01 — Audit documentaire avancé dans Notion

| Lot | Livraison ou critère de clôture |
| --- | --- |
| 1. Outillage Premium | Inventaire Markdown et contrôle du studio par rôle livrés. [PR #298](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/pull/298). |
| 2. Inventaire natif | Capture opérateur en lecture seule avec pagination, portée, empreintes et limites. [PR #299](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/pull/299). |
| 3. Comparaison | [Comparateur hors ligne et rapport privé](NOTION_NATIVE_INVENTORY.md). Livré dans `main`. [PR #300](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/pull/300). |
| 4. Doublons | [Rapport opérateur hors ligne](NOTION_DUPLICATES.md), signaux distincts et contextes protégés. Livré dans `main`. [PR #301](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/pull/301). |
| 5. Liens et références | [Capture et audit des références](NOTION_REFERENCES.md). État structurel, expiration et observations opérateur. [PR #302](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/pull/302). |
| 6. Sources de vérité | [Contrôle des références canoniques](NOTION_SOURCE_TRUTH.md) et comparaison des preuves des copies. [PR #303](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/pull/303). |
| 7. Plans de rationalisation | [Plan de revue hors ligne](NOTION_RATIONALIZATION.md) avec preuves, impacts, approbations et contrôles de retour arrière. [PR #304](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/pull/304). |
| 8. Intégration au worker | [Audits locaux du worker](NOTION_WORKER_AUDIT.md), autorisations par tâche et preuves vérifiées. [PR #305](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/pull/305). |
| 9. Non-régression | [Audit avant/après](NOTION_NON_REGRESSION.md) sur une édition de texte autorisée, avec détection des écarts et protection des contenus. [PR #306](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/pull/306). |
| 10. Recette | [Recette synthétique Atlas](validation/NOTION_ATLAS_ACCEPTANCE.md) et rapport JSON lié au SHA testé. [PR #307](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/pull/307). |

**Référence avant le lot 10** — `main` à
[`9284a9a`](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/commit/9284a9acf379dc2c38339fa4c526c561fe756851), après fusion de la PR #306.
[CI](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/45954034017) et
[CodeQL](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/45954033762) sur ce SHA.

**Reprise** — C01 couvre la recette logicielle synthétique Atlas, livrée
sur [`a0136ca`](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/commit/a0136ca49d0a0986dc6b698a02c67e14db168329). Les
[preuves du SHA de `main`](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/45955352078)
sont rattachées à la CI. La réception Notion et la qualification Fedora
restent à planifier.

### C02 — Excellence documentaire GitHub

Le [premier lot](GITHUB_DOCUMENTARY_INVENTORY.md) est intégré à
[`main@9babca6`](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/commit/9babca6aa9f0cc79a7fb0eedefa52b90c4c16740).
Le [lot 2](GITHUB_DOCUMENTARY_LINKS.md) est intégré à
[`main@3dae57a`](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/commit/3dae57a1d87a74badaefe16b45b1339e7b97c2ba).
Le [lot 3](GITHUB_DOCUMENTARY_COHERENCE.md) est intégré à
[`main@e9023f8`](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/commit/e9023f84a96107e1aa60c181800d2938b6c48cd2).
Le [lot 4](GITHUB_DOCUMENTARY_CI.md) est intégré à
[`main@a8b3a54`](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/commit/a8b3a54400e31efd47040fc01a0eb0632037cc3c).
Le [lot 5](GITHUB_DOCUMENTARY_BOUNDARIES.md) est intégré à
[`main@8d54ff6`](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/commit/8d54ff6dcde9fa88315bebd4bdedf6840f1f65d8).
Le [lot 6](GITHUB_DOCUMENTARY_CORRECTIONS.md) est intégré à
[`main@898b0b5`](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/commit/898b0b5a0259aa30d6c31647a660d345c399021c).
Le [lot 7](GITHUB_DOCUMENTARY_VERIFICATION.md) est intégré à
[`main@1de3c86`](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/commit/1de3c86636bcf405ae585da55541da7d6eff9e80).
La [recette synthétique Atlas](validation/GITHUB_DOCUMENTARY_ACCEPTANCE.md)
clôt le périmètre logiciel C02. La CI vérifie les sept lots et
identifie le commit testé dans le rapport. La recette est intégrée à
[`main@ceef459`](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/commit/ceef459b9d504ed5fc540efe3c33620d24844dd2).

### C03 — Orchestration des agents

Le [lot 1](fiches/04-atelier-projets.md) est intégré à
[`main@cdb036f`](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/commit/cdb036f8b74a26f37312f00b38115fc7a28c7b6e).
Le [lot 2](fiches/04-atelier-projets.md#transmission-entre-les-tâches)
est intégré à
[`main@f93000f`](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/commit/f93000fccda923a96023873548b7f38588582b4a).
Le [lot 3](fiches/04-atelier-projets.md#reprendre-un-écart-daudit)
est intégré à
[`main@fdc7a8f`](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/commit/fdc7a8f3d7b270b2475300d140f264212b467b0a).
Le [lot 4](fiches/04-atelier-projets.md#reprendre-après-une-interruption)
est intégré à
[`main@6f2338f`](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/commit/6f2338f1a69fbd4b9992e4ee3921a69421f0c815).
La [recette synthétique Atlas](validation/ORCHESTRATION_ACCEPTANCE.md)
clôt le périmètre logiciel C03. La CI vérifie l'enchaînement des quatre
lots et publie le rapport lié au commit testé. La recette est intégrée à
[`main@6f8e284`](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/commit/6f8e28446a0da4f5fe0aa03fcc8c7dc812cdb3ea).

### C04 — Continuité des projets et des missions

Le [lot 1](PROJETS_LONGUE_DUREE.md#reprendre-dans-une-nouvelle-discussion)
présente l'état de la mission approuvée dans `!continuer` et en CLI.
Il rattache les tâches et la publication à reprendre au projet et aux
fichiers canoniques. [PR #321](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/pull/321)

Le [lot 2](PROJETS_LONGUE_DUREE.md#reprendre-dans-une-nouvelle-discussion)
rattache objectifs, décisions acceptées, reçus de jalons et audits à leurs
enregistrements datés. Les références incohérentes et les audits à renouveler
sont signalés dans la reprise explicite. [PR #322](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/pull/322)

Le [lot 3](PROJETS_LONGUE_DUREE.md#reprendre-dans-une-nouvelle-discussion)
sélectionne le contexte selon la question de l'opérateur et affiche les
clarifications ouvertes comme points à confirmer. Il réutilise les fichiers
locaux du projet et la recherche existante. [PR #323](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/pull/323)

Le [lot 4](validation/CONTINUITY_ACCEPTANCE.md) exerce la reprise d'une
même mission dans des fils de plusieurs rôles. La CI publie un rapport
synthétique associé au commit testé. Le chantier logiciel C04 couvre
désormais la reprise, la provenance et la sélection du contexte. C05
porte sur l'observation dans un navigateur isolé. [PR #324](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/pull/324)

### C05 — Navigateur isolé

Le [lot 1](NAVIGATEUR_ISOLE.md) réutilise Playwright pour examiner le HTML
public de documentations officielles. Chromium restitue le document dans
un contexte temporaire hors réseau. Le rapport associe les observations
du DOM et les captures à l'empreinte du HTML reçu. [PR #325](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/pull/325)

Le [lot 2](NAVIGATEUR_ISOLE.md#observer-un-panneau-de-clawfedora) capture
les rendus dynamiques des panneaux locaux en lecture seule. Le chargement
des interfaces et le périmètre réseau sont testés en CI avec des données
synthétiques. [PR #326](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/pull/326)

Le [lot 3](NAVIGATEUR_ISOLE.md#répéter-un-clic-approuvé-dans-chromium)
introduit une préparation privée et une approbation à usage unique
pour une interaction de recette. Chromium vérifie les états du DOM
avant et après le clic et enregistre les captures associées. [PR #327](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/pull/327)

Le [lot 4](NAVIGATEUR_ISOLE.md#vérifier-une-navigation-autorisée) ajoute
la navigation entre deux pages de recette approuvées. Elle est admise
une fois par adresse dans l'onglet choisi. La CI exerce les refus de
destination, d'onglet et de rejeu de navigation. [PR #328](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/pull/328)

Le [lot 5](NAVIGATEUR_ISOLE.md#reprendre-la-proposition-dun-rôle) donne
aux rôles DevOps et audit qualité un outil de proposition de recette.
L'opérateur vérifie le scénario et approuve sa propre session d'exécution. [PR #329](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/pull/329)

Le [lot 6](NAVIGATEUR_ISOLE.md#rapport-de-recette-c05) clôt la recette
logicielle C05 avec un rapport lié au commit testé. C06 porte sur les
contrats de contrôle du bureau Fedora.

### C06 — Bureau Fedora

Le [lot 1](BUREAU_WAYLAND.md) simule le consentement par fenêtre et par
mode, la révocation et la vérification d'une action locale. La recette
en CI utilise une fenêtre fictive. [PR #331](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/pull/331)

Le [lot 2](BUREAU_WAYLAND.md#lire-les-capacités-du-portail) ajoute une
lecture des capacités annoncées par le portail Wayland. [PR #332](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/pull/332)

Le [lot 3](BUREAU_WAYLAND.md#vérifier-la-simulation-à-partir-du-portail)
relie les capacités au scénario de consentement simulé et publie la
recette C06 dans la CI existante. C07 poursuit la consolidation de
l'interface. La qualification sur le poste cible relève de C12. [PR #333](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/pull/333)

### C07 — Interface de l'atelier

Le lot 1 rassemble la mission et les contrôles dans le dossier d'un projet.
La vue reprend l'état des tâches de la commande `!continuer`, renvoie aux
rapports et indique quand un verdict doit être renouvelé après une modification.
[PR #334](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/pull/334)

Le lot 2 affiche les autorisations visuelles dans le tableau de bord.
Il décrit la portée des recettes Chromium et du bureau, et permet de
lire les capacités annoncées du portail Wayland à la demande. Le parcours
est vérifié dans Chromium sur mobile. [PR #335](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/pull/335)

### C08 — Résilience et sécurité

Le lot 1 protège la consultation de l'atelier lorsque le journal
d'activité du worker est illisible. Le verrou indique toujours si une
session est active. Une nouvelle mise à jour réelle rétablit l'affichage
par remplacement atomique du journal. [PR #336](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/pull/336)

Le lot 2 distingue une erreur d'index documentaire d'une interruption
du worker. La tâche garde son budget de tentatives jusqu'à la reprise
après correction de l'index. [PR #337](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/pull/337)

Le lot 3 signale les erreurs de transmission des livrables et publie
`resilience-c08-synthetic` dans le job qualité. Le rapport relie au SHA
Git testé les régressions de préparation, d'interruption et de rejeu,
de concurrence et de réponses invalides, de protection locale et de
limites sur les intégrations distantes simulées. Cette recette clôt C08
côté logiciel. [PR #338](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/pull/338)

### C09 — Cohérence documentaire

[STATUS](../STATUS.md), le [sommaire](README.md) et les guides de premier
démarrage indiquent les trois modèles actifs et le parcours natif.
Les [preuves de CI par chantier](RECETTE_GLOBALE.md#preuves-logicielles-par-chantier)
donnent les jobs et artefacts à consulter. Les [archives 2026](archives/2026/README.md)
conservent les étapes précédentes, dont le parcours Open WebUI et OpenRouter.

### C10 — Recette logicielle globale

La [campagne C10](RECETTE_GLOBALE.md#campagne-globale-c10) rassemble les
contrôles exécutés sur Atlas et les autres fixtures synthétiques.
`global-c10-synthetic` vérifie le passage des scénarios attendus à partir du
JUnit du job qualité. Le job Chromium et les autres contrôles de la CI
complètent la preuve sur la même révision.

### Consolidation fonctionnelle complémentaire — programme v1.1

Les recettes C01–C10 établissent les capacités synthétiques livrées, pas une
autonomie complète sur les services réels. Après la PR #340, l'audit de reprise
retient les écarts suivants. Les lots complémentaires ne remplacent pas les
preuves précédentes et ne changent ni le routage des modèles ni les permissions
sensibles. Chaque clôture exige une PR, des tests et une preuve liée au SHA.

| Lot | Critère de clôture |
| --- | --- |
| F01 | Preuves CI historiques distinctes des preuves courantes ; SHA et état vérifiés. |
| F02 | Constats Notion détaillés accessibles dans un périmètre approuvé ; liens externes contrôlés sans fuite ; analyse sémantique assistée ; plan relié au circuit de correction. |
| F03 | Audits GitHub utilisables par les rôles autorisés avec rapports et approbations scellés. |
| F04 | Navigateur générique isolé, observation et actions bornées, sessions de test authentifiées et preuves ; pas de certification des comptes réels. |
| F05 | Adaptateur Wayland natif préparé et testé sur interfaces simulées ; consentement, révocation, capture et actions ; essais GNOME/B580 reportés. |
| F06 | Vision locale et pilotage des nouvelles capacités depuis l'interface, avec contrôle humain. |
| F07 | Désaccords entre rôles, erreurs réutilisables et réconciliation des opérations interrompues, dans les mécanismes existants. |
| F08 | Documentation active alignée, recette logicielle complète et limites consignées. |

**F01 livré** — [PR #341](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/pull/341).
**F02, lot 1** — [lecture détaillée des constats autorisés](NOTION_WORKER_AUDIT.md#autoriser-la-lecture-détaillée-des-constats-f02-lot-1).
**F02, lot 2** — [contrôle externe HTTPS sur sélection approuvée](NOTION_REFERENCES.md#vérifier-automatiquement-une-sélection-externe-approuvée-f02-lot-2).
**F02, lot 3** — [revue sémantique locale complémentaire](NOTION_DUPLICATES.md#revue-sémantique-locale-complémentaire-f02-lot-3).
**F02, lot 4** — intégration des verdicts au plan et [liaison contrôlée des corrections](NOTION_CONTROLLED_WRITES.md#relier-un-constat-à-une-correction-textuelle-f02-lot-4).
**F02 livré** — PR #342 à #345 fusionnées ; qualification native reportée.
Les revues sémantiques et externes restent déclenchées par l'opérateur.
**F03, lot 1** — [rapports GitHub accessibles aux agents](GITHUB_DOCUMENTARY_CORRECTIONS.md#relire-les-rapports-avec-les-agents-f03-lot-1).
**F03, lot 2** — [collecte contrôlée et liaison des corrections](GITHUB_DOCUMENTARY_CORRECTIONS.md#collecter-puis-préparer-une-correction-liée-à-la-tâche-f03-lot-2).
**F03 livré** — PR #346 et #347 fusionnées. Collecte déclenchée par l'opérateur.
**F04, lot 1** — [observation et navigation statique générique](NAVIGATEUR_ISOLE.md#observer-et-naviguer-dans-un-paquet-de-pages-statiques-f04-lot-1).
**F04, lot 2** — [simulation contrôlée des champs](NAVIGATEUR_ISOLE.md#simuler-des-champs-avec-approbation-f04-lot-2).
**F04, lot 3** — [recette de session authentifiée synthétique](NAVIGATEUR_ISOLE.md#recette-de-session-authentifiée-synthétique-f04-lot-3).
**F04, lot 4** — [propositions des agents liées à une observation approuvée](NAVIGATEUR_ISOLE.md#partager-une-observation-avec-un-agent-f04-lot-4).
**F04 livré** — PR #348 à #351 fusionnées ; navigateur et recette de connexion isolés.
**F05, lot 1** — [cycle de consentement natif Wayland](BUREAU_WAYLAND.md#ouvrir-une-session-native-temporaire-f05-lot-1).
**F05, lot 2** — [capture de fenêtre via PipeWire](BUREAU_WAYLAND.md#capturer-une-fenêtre-consentie-via-pipewire-f05-lot-2).
**F05, lot 3** — [déplacement absolu EIS approuvé](BUREAU_WAYLAND.md#déplacer-le-pointeur-via-eis-f05-lot-3).
**F05, lot 4** — [clic de recette et preuves avant/après](BUREAU_WAYLAND.md#clic-contrôlé-avec-preuves-avantaprès-f05-lot-4).
**F05, lot 5** — [dépendances et compilation natives Fedora](BUREAU_WAYLAND.md#installer-et-vérifier-les-dépendances-natives-f05-lot-5).
**F05 livré** — PR #352 à #356 fusionnées ; compilation Fedora validée en CI.
Les essais Gio, PipeWire et libei avec Mutter restent C12.
**F06, lot 1** — [revue locale des captures approuvées](OBSERVATION_VISION.md).
**F06, lot 2** — panneau de revue locale, aperçu et approbation exacte
dans ClawFedora. [PR #358](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/pull/358).
**F06 livré** — PR #357 et #358 fusionnées, CI réussie.
**F07, lot 1** — verrou jusqu'à publication du rapport, tentative persistante
et récupération hors ligne sans rejeu. [PR #359](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/pull/359).
**F07, lot 2** — rapports C05, C08 et C10 renforcés.
[PR #360](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/pull/360).
**F07 livré** — les désaccords sont traités par les constats d'audit,
les corrections ciblées et la nouvelle décision humaine du circuit C03 ;
les erreurs et interruptions restent explicites. Aucun arbitrage autonome
entre agents n'est revendiqué. Les résultats sont synthétiques.
**F08** — alignement du statut, des guides actifs et du plan de recette.
Clôturer seulement après validation de la PR documentaire et de sa CI.
Vérifier la CI et la fusion du lot courant
avant de démarrer le suivant. Ne pas présenter les résultats synthétiques
comme une réception native.

### Programme restant

| Chantier | Critère de clôture |
| --- | --- |
| C11 — Installation | Préparer et installer Fedora et ClawFedora après décision explicite de l'opérateur. |
| C12 — Qualification réelle | Mesurer le matériel et vérifier les sept agents, les outils, les intégrations et la restauration sur le poste cible. |

C11 et C12 sont reportés jusqu’à la préparation du poste Fedora.
Les limites de lecture du wiki figurent dans le
[guide d’inventaire](NOTION_NATIVE_INVENTORY.md). L’opérateur valide
les opérations sensibles et les fusions.

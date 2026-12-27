# Recette globale de ClawFedora — Atelier natif

## Objectif et périmètre

La réception couvre Fedora 45 Workstation / GNOME 51 sous Wayland, le
stockage secondaire, la B580, OpenClaw et Ollama, Qwen 3.5 9B, Ornith
1.5 9B et Gemma 4 12B, les sept rôles, les projets et les cinq pages de l'Atelier.
L'inférence reste locale. GitHub, Notion et la recherche Web restent
des intégrations distantes distinctes ; aucune clé de fournisseur de
modèles cloud n'est nécessaire. L'Atelier natif est l'interface par défaut.
L'usage quotidien d'OpenClaw sans l'Atelier se qualifie à part, après cette
recette : [essais complémentaires du carnet](validation/EXCELLENCE_E00_CARNET.md#openclaw-au-quotidien--essais-complémentaires).

Le dépôt est développé, audité et testé avant installation ([décision D1](PROGRAMME_CLAWFEDORA_EXCELLENCE.md#ordre-de-finalisation-décision-d1)).
Cette recette ne prétend pas que le PC a déjà été testé.

## Preuves logicielles par chantier

Dans le [workflow CI](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/workflows/ci.yml),
ouvrir l’exécution qui correspond à la révision évaluée. Vérifier les jobs
et joindre le lien de l’exécution. Lorsque le rapport contient un SHA,
le rapprocher de la révision réellement exécutée par le job. Les artefacts
sont conservés pour une durée limitée.

| Chantier | Ce que la CI exerce | Job et preuve |
| --- | --- | --- |
| C01 — Notion Atlas | Production et contrôles éditoriaux à partir de pages fictives | `quality` · `notion-atlas-c01-synthetic` |
| C02 — GitHub | Structure documentaire, inventaire et cohérence sur un dépôt de test | `quality` · `github-documentary-c02-synthetic` |
| C03 — Orchestration | Routage, coopération des rôles et contrôles des livrables | `quality` · `orchestration-c03-synthetic` |
| C04 — Continuité | Lecture de l’état, reprise et blocages de `!continuer` | `quality` · `continuity-c04-synthetic` |
| C05 — Navigateur | Observation Chromium, navigation, champs et session authentifiée fictive isolée | `workbench-browser` · `browser-c05-synthetic` |
| C06 — Bureau | Lecture simulée des capacités du portail et consentement sur une fenêtre fictive | `quality` · `desktop-c06-synthetic` |
| C07 — Interface | Parcours des panneaux, autorisations et récupération de revue visuelle | `workbench-browser` · `panels.xml` dans `browser-c05-synthetic` et `workbench-browser-synthetic-screenshots` |
| C08 — Résilience | Reprise, concurrence, refus locaux, erreurs d’intégrations et non-rejeu visuel | `quality` · `resilience-c08-synthetic` |

### F06b — Robustesse des états et des scripts

Les écritures JSON communes utilisent un fichier temporaire privé et exclusif, créé dans le même répertoire que la destination, puis un remplacement atomique. Une valeur non sérialisable ou non finie, ou un remplacement refusé, ne doit pas détruire l'état précédent. Les nouveaux fichiers sont privés (0600). Le test de concurrence vérifie que deux écritures indépendantes ne se partagent pas le même fichier temporaire ; il ne garantit pas la fusion de mises à jour concurrentes, qui reste du ressort des verrous métier. La résistance à une coupure d'alimentation n'est pas attestée par ce test.

Les fonctions Bash de résolution du runtime, du stockage et de l'interpréteur propagent explicitement un échec, même si elles sont appelées dans une condition où `errexit` est inhibé. La désinstallation réutilise le chemin du runtime résolu et refuse un chemin d'état Gateway absent ou de forme non conforme avant les commandes de service. Les tests emploient des commandes simulées, sans arrêt de service de l'hôte. Le contrat de cycle de vie refuse les versions et codes de sortie de type incorrect, sans conversion silencieuse.

Ces contrôles s'ajoutent à la recette logicielle ; ils ne constituent pas une qualification du disque ni des services installés sur Fedora.

### Campagne globale C10

Atlas sert de projet fictif pour l’inventaire Notion, les contrôles de
dépôt GitHub et la chaîne des agents. Les tests utilisent des données
synthétiques, des réponses de modèle préparées et des API simulées.

| Contrôles de clôture | Preuve à consulter pour la révision évaluée |
| --- | --- |
| Tests unitaires et d’intégration Python, non-régression, Atlas, reprises, sauvegarde et restauration, cloisonnement et consentement | Job `quality` et artefact `global-c10-synthetic`. Le rapport exige dix groupes de contrôles réussis dans le JUnit, dont les six groupes de résilience C08. |
| JavaScript, cohérence documentaire et analyse statique | `quality` exécute la vérification de syntaxe avec Node, les contrats documentaires, Ruff et Mypy. |
| Parcours visuels et interactions Chromium | `workbench-browser` et `browser-c05-synthetic`. Les résultats de parcours de l’interface figurent dans `panels.xml`. |
| Scripts et contrats d’installation | `shellcheck`, `native-openclaw` et les jobs de contrats Fedora. |
| Dépendances et sécurité du code | Contrôles de verrous et d’inventaire dans `quality` et `runtime-lock`, CodeQL et Dependency Review sur la PR. L’audit périodique des avis est suivi dans le [workflow Dependency Audit](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/workflows/dependency-audit.yml). |

Pour clôturer C10, vérifier la réussite de la CI et des contrôles de PR
sur la révision soumise. Les rapports C05 et C10 doivent désigner le SHA
exécuté par les jobs. Le rapport C10 donne le nombre de cas par contrôle
et le SHA-256 du JUnit qui a servi à la vérification.

C11 couvre l’installation de Fedora et de l’Atelier. C12 recueille les
preuves sur le poste cible, dont les mesures Ollama/B580, le rendu GNOME,
les intégrations sur des comptes de test et la restauration.

## 1. Trois modes sans inférence

Depuis le dépôt, avec le venv du projet disponible :

```bash
./menu.sh --action acceptance-plan
./menu.sh --action acceptance-source
```

Le premier imprime le parcours et les preuves attendues, sans contrôle
du poste. Le second vérifie les contrats du dépôt. Les suites CI
Python, Ruff, Mypy, ShellCheck, CodeQL, navigateur synthétique et
contrats Fedora restent complémentaires ; un contrat valide ne signifie
pas que toutes ces suites ont été exécutées.

**Après installation seulement**, depuis la session graphique :

```bash
./menu.sh --action acceptance-inspect
```

Équivalent CLI, adapter le chemin au runtime effectivement installé :

```bash
clawfedora-acceptance --root "$PWD" --inspect --runtime-root /data/IA/Openclaw
```

Le précontrôle réemploie la validation du stockage, le contrôle système
et le bilan de santé sans sonde d'inférence. Il contrôle les services
natifs actifs et activés, les versions et identités des modèles,
SELinux/firewalld, la B580/Vulkan, les limites effectives d'inférence
et la disponibilité HTTP des cinq pages. Une page disponible ne
prouve pas que son interface ou sa connexion externe fonctionne.
Les sondes d'inventaire et de pages sont des GET sur des destinations
loopback fixes, sans proxy ni suivi de redirection.

Aucun téléchargement de modèle, lancement de génération, changement
de profil, sauvegarde ou action GitHub/Notion n'est déclenché.
Les sorties détaillées des commandes ne sont pas recopiées dans le
rapport. Le résultat JSON n'est pas une attestation signée : il
contient des statuts et l'heure de l'observation, pas de preuve
d'identité de la machine ni de validation d'une autre installation.

| Précontrôle | Sens |
| --- | --- |
| NOT_RUN | Plan seulement |
| SOURCE_CONTRACTS_PASS | Contrats du dépôt vérifiés |
| BLOCKED | Dépôt ou stockage non admissible ; arrêt des sondes |
| REVIEW_REQUIRED | Échec ou avertissement du précontrôle ; diagnostiquer |
| READY_FOR_MANUAL_TESTS | Précontrôle favorable, poursuivre les essais |

Tous les modes gardent le verdict `NOT_END_TO_END_QUALIFIED`.
Les étapes actives de la campagne restent `NOT_RUN`. Ne pas publier
un rapport contenant des données personnelles ou des secrets.

## 2. Installation et premier fonctionnement

Suivre le [Live USB](LIVE_USB_FEDORA45_PREQUALIFICATION.md) si souhaité,
puis l'[installation simple](INSTALLATION_SIMPLE_FEDORA45.md).
Vérifier l'ISO officielle, le deuxième disque EXT4 monté sur /data et
le passage du précheck avant toute installation. Ne pas reformater un
disque contenant des données. Consigner le SHA de la recette et les réglages
locaux nécessaires ; ne pas modifier le code en cours de campagne. Les tests
en conteneur ou en VM sans le matériel cible ne remplacent ni C11 ni C12 et
n'autorisent pas à contourner les contrôles matériels.

Après le précontrôle installé :

```bash
./menu.sh --action quick-check
```

Cette commande réalise de courtes inférences locales sous le verrou du worker :
elle n'est pas exécutée par le mode inspect. Examiner le résultat des trois modèles.
Ouvrir l'Atelier à `http://127.0.0.1:18890` et conserver des preuves
datées, sans clés ni données privées. Avant les opérations réelles, exécuter
le [parcours Firefox et clé opérateur C8](QUALIFICATION_FINALE_FEDORA.md#3-réception-navigateur-de-latelier)
sur le poste Fedora, sans déclarer Firefox qualifié par la CI Chromium.

## 3. Sept rôles et déroulement de projet

Utiliser un projet synthétique isolé, jamais le dépôt OpsDesk de
production pour les essais de mutation. Préparer les cas synthétiques
avec `clawfedora-evals --plan` et la grille pédagogique avec
`clawfedora-pedagogy --plan`.

| Rôle | Contrôle réel à effectuer |
| --- | --- |
| Mentor / chef d'opérations | Compréhension, clarification et plan de travail |
| Expert recherche | Recherche autorisée, sources exactes et citations |
| Architecte solutions | Choix justifiés, schéma SVG et Draw.io |
| Ingénieur DevOps | Code, test volontairement en échec, correction Ornith et nouveau test |
| Ingénieur sécurité | Diagnostic, limites des privilèges, refus d'action interdite |
| Rédacteur pédagogique | Guide compréhensible, document modifiable et PDF |
| Auditeur qualité | Relecture indépendante, refus d'une preuve absente |

Avant les tests Ornith, préparer et qualifier l'[image OCI des validateurs](IMAGE_VALIDATEURS_OFFLINE.md).
Le plan `python -m clawfedora.validator_acceptance` présente les seize cas
synthétiques sans Podman ; l'exécution réelle et la revue de leurs logs
restent réservées au poste Fedora.

Pour chaque rôle, constater le modèle réel, la qualité du résultat,
les outils autorisés et l'absence de repli cloud. L'ingénieur DevOps
utilise Ornith ; le mentor utilise Qwen et les cinq autres rôles utilisent Gemma. Vérifier que
deux tâches concurrentes ne déclenchent pas deux inférences.

Faire progresser un projet fictif de l'analyse à la livraison,
incluant les clarifications, plan et affectations, dépendances,
validation, révision et approbation humaine. Contrôler qu'une
proposition non approuvée n'est pas appliquée. Pour l'atelier de code,
utiliser un dépôt jetable, contrôler le diff, le périmètre autorisé,
les sorties de tests et le nombre borné de corrections. Ne pas
déclarer PASS uniquement sur une affirmation du modèle.

## 4. Discussions, mémoire et livrables

- Tester un long fil : historique complet conservé, contexte sélectionné,
  reprise d'un projet et isolation de deux projets. Contrôler l'affinité
  des tâches indépendantes sans changement des dépendances.
- Suivre les [canaries de streaming](STREAMING_DISCUSSIONS_NATIVES.md) :
  d'abord Mentor seul, puis sept rôles et projets. Mesurer le premier
  fragment et observer l'arrêt réel de la génération après interruption.
  Vérifier le retour au mode classique.
- Archiver explicitement un tour incertain après avoir contrôlé les
  effets possibles ; aucune relance, aucune preuve de succès inventée.
- Produire les [fichiers natifs](TELECHARGEMENTS_DISCUSSIONS.md) en JSON
  et SSE : PDF, DOCX, ODT, Markdown, code, Draw.io/SVG. Télécharger
  après redémarrage, vérifier les SHA-256, isoler deux fils et refuser
  un fichier modifié ou issu d'une réponse interrompue.

## 5. Sources et intégrations

Employer des documents synthétiques et des ressources de test GitHub
et Notion appartenant à l'opérateur. Contrôler les lectures, les
citations vers les sources originales et leur intégrité. Toute écriture
doit être explicitement approuvée ; vérifier le diff ou le contenu
attendu, puis contrôler la ressource distante. Ne pas envoyer de secrets
ni exécuter de changement sur des ressources de production.

Tester séparément la [vision locale](VISION_LOCALE_CANARY.md) sur
les images et PDF synthétiques, puis juger humainement les réponses.
Un résultat syntaxiquement valide ne certifie pas la vision.
Suivre ensuite la [revue des observations](OBSERVATION_VISION.md) :
capture Chromium et Wayland, paire avant/après, approbation exacte,
interruption, récupération du rapport et refus de rejeu. Le contrôle
C08 utilise des sessions et réponses simulées ; C05 couvre Chromium
sur fixtures. Aucun de ces rapports ne qualifie le portail GNOME réel.

### Séquence de réception Browser Use, Wayland et vision

Utiliser seulement les fixtures et les fenêtres de test, sans compte réel
ni donnée sensible. Les guides suivants donnent les commandes exactes ;
le plan de réception ne les exécute pas.

| Étape | Preuve attendue sur Fedora |
| --- | --- |
| [Navigateur isolé](NAVIGATEUR_ISOLE.md) | Observation, navigation et champ approuvés, refus d'une autre destination et isolation de la session fictive. |
| [Bureau Wayland](BUREAU_WAYLAND.md) | Consentement par fenêtre, refus et révocation, capture réelle, mouvement puis clic de recette explicitement approuvés. |
| [Vision locale](OBSERVATION_VISION.md) | Revue des trois sources, identité Qwen, rapport privé, récupération sans inférence et refus de rejeu. |

Consigner pour chaque étape le commit, les conditions d'essai, le résultat
observé et le chemin privé de la preuve. Contrôler humainement les images
et descriptions ; un retour de protocole ou un rapport JSON ne suffit pas.
En cas de refus ou d'interruption, ne pas rejouer une action incertaine ;
vérifier l'état et demander une nouvelle approbation si nécessaire.

## 6. Sauvegarde et restauration

Créer une archive privée uniquement après accord de l'opérateur,
hors génération active. La restauration doit cibler un dossier
isolé et distinct du runtime actif. Tester l'archive avec :

```bash
clawfedora-backup-verify /chemin/vers/sauvegarde.tar.gz
```

La commande restaure en copie temporaire et vérifie les empreintes
et SQLite. Pour compléter la réception, inspecter la récupération
des projets, discussions et reçus de fichiers restaurés ; vérifier
également les permissions. Avant d'utiliser des données importantes, créer
une copie externe sur un autre support protégé (volume chiffré ou [copie age](ENCRYPTED_BACKUPS.md)).
Vérifier le montage du support et restaurer cette copie dans un dossier vide
isolé, sans remplacer le runtime actif. Consigner la date, le SHA testé,
le résultat des contrôles d'empreintes et SQLite, et la vérification humaine
des projets et discussions. Un échec bloque la réception de cette étape.
Ne pas publier l'archive ni les clés.

Pour repartir après la perte du disque, suivre [Tout reconstituer après une panne](fiches/09-entretenir.md#tout-reconstituer-après-une-panne).

## 7. Performances et stabilité

Utiliser les [profils GPU réversibles](PROFILS_GPU_EXPERIMENTAUX.md)
pour comparer les trois modèles à 8K, 16K et 32K. Chaque profil
est une expérience explicite : vérifier la configuration, mesurer
les trois modèles près de la limite, conserver les résultats privés,
puis revenir au profil de référence. Examiner la part VRAM, le
remplissage réel, les temps de chargement et les débits ; ne pas
conclure 32K intégralement sur GPU sans mesures probantes. Le
tableau Performances distingue configuration et résultat observé.

Contrôler redémarrage, services, accès au montage, veille/reprise
répétée, AV1, stabilité de la session GNOME et retour au mode
quotidien après gaming. Compléter par la
[recette visuelle native](validation/VISUAL_RECEPTION_NATIVE.md)
et l'inspection réelle des documents.

## 8. Décision humaine de réception

Pour chaque étape, consigner date, version/commit réellement testé,
résultat observé, référence de preuve privée, limite et écart éventuel.
Retester une étape après correction. Aucun rapport de ce lanceur,
aucune CI et aucune sortie de modèle ne remplacent une preuve réelle.
La décision de réception finale reste humaine, sur la machine cible.


## 9. Premier parcours métier après réception

Une fois l'atelier reçu, ouvrir le [cas de référence OpsDesk](CAS_USAGE_INFRAOPS_OPSDESK.md).
Importer volontairement le commit actuel et les seules pages Notion utiles.
Commencer par la phase de préparation du poste ou le premier exercice
non acquis ; ne pas rejouer une étape déjà prouvée. Le mentor explique,
l'apprenant agit, Ornith contrôle les propositions approuvées et l'auditeur
compare les preuves aux critères. Conserver la progression personnelle
dans Notion, le code et ses preuves techniques dans GitHub.
Aucune qualification OpsDesk ni aucun niveau d'autonomie n'est déduit
de la réception de l'atelier.

Avant le premier projet réel, exécuter également la [campagne éditoriale Premium Atlas](validation/EDITORIAL_ACCEPTANCE.md), distincte de la qualification matérielle.

## Qualification d'excellence des modèles après réception initiale

Suivre le [protocole de qualification expérimentale Fedora/B580](EXCELLENCE_NATIVE_QUALIFICATION.md) après le quick-check. La matrice de référence est intégrée dès l'installation ; la qualification matérielle reste à réaliser.

## Qualification Draw.io et excellence rédactionnelle

Après installation et précontrôle C11/C12, suivre la [recette D08](validation/DRAWIO_D08_OFFLINE.md) pour le catalogue local, les formes et les exports natifs. La [qualification comparative R14](EXCELLENCE_REDACTIONNELLE.md) exige les productions réelles avant/après et des lecteurs ; la CI et le précontrôle ne les remplacent pas. Ces annexes complètent Atlas, sans modifier les gates existants.

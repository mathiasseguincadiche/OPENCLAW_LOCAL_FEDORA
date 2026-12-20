# Transition vers OpenClaw natif — étude G05-T0 et ADR-G05-001

> **Nature du document.** Il s'agit d'une étude documentaire contradictoire et d'une décision d'architecture (ADR). **Rien n'est encore réalisé.** Aucun runtime, modèle, permission, dépendance, workflow ni composant n'est modifié par G05-T0. L'interface quotidienne **actuelle** reste l'Atelier sur `127.0.0.1:18890` (voir [Atelier unifié](ATELIER_UNIQUE_CHAT_OLLAMA.md)) tant que les lots G05-T1 à G05-T6 ne sont pas livrés, contre-audités et acceptés par Mathias. La réception Fedora/B580 reste `NOT_RUN`.

## 1. Référence examinée

| Élément | Valeur vérifiée | Preuve |
| --- | --- | --- |
| Base `main` | `617f999d0c76eb2f0ba032337d64c386026d71b7` (fusion de #569, 20 décembre 2026 à 19:18:27Z) | API GitHub ; aucune PR ouverte au démarrage |
| CI de la base | CI 50668625984, CodeQL 50668625796, Dependency Audit 50668625695, npm Tar8 Rebuild 50668626116 : verts. Le workflow CI compte 11 jobs ; l'ensemble des workflows présente 17 contrôles réussis et 1 contrôle `main only` ignoré (préparation de release brouillon) | Check-runs du SHA |
| OpenClaw | `2026.12.7`, verrou exact, mise à jour automatique désactivée | `config/runtime_versions.yaml`, `config/core/openclaw_policy.yaml` |
| Paquet amont examiné | `openclaw-2026.12.7.tgz` téléchargé depuis le registre npm, empreinte SHA-512 identique à `config/install_artifact_integrity.json` et au verrou `config/npm-runtime/package-lock.json` | Comparaison d'empreintes ; examen hors dépôt du paquet (documentation embarquée `docs/` et bundle `dist/control-ui/`) |
| Ollama | `0.40.19`, seul backend d'inférence | `config/runtime_versions.yaml` |
| Documents de mandat | Feuille de route Premium v2.0 et mandat de transition v1.1, fournis par Mathias | Hors dépôt ; non copiés |

**Niveaux de certitude utilisés dans ce document.** `CODE` : lu dans le dépôt au SHA de base. `CI` : couvert par un test exécuté en CI. `SYNTH` : démontré sur données synthétiques. `AMONT-DOC` : affirmé par la documentation embarquée du paquet 2026.12.7, **non éprouvé** dans un profil isolé. `HYPOTHÈSE` : déduction à vérifier. `NOT_RUN` : non exécuté. Aucune capacité amont n'a été lancée pendant G05-T0 : toutes les affirmations sur le natif sont au mieux `AMONT-DOC`.

## 2. Avis architectural indépendant

**Accord sur la cible, avec trois conditions préalables.** Le choix d'OpenClaw natif (Control UI, TUI et CLI) comme environnement utilisateur exclusif est faisable et réduit la dette : l'Atelier maison duplique la gestion des conversations, des sessions, du streaming et une partie de l'authentification que le Gateway fournit déjà. Il n'est pas réarbitré ici.

En revanche, l'étude du code et de la documentation amont fait apparaître des écarts qui doivent être levés **avant** toute bascule.

1. **L'admission ClawFedora n'est pas dans le Gateway** (`CODE`). Aujourd'hui, chaque génération passe par `project_worker.openclaw_runner` ou `chat_gateway`, qui vérifient la version d'OpenClaw, le roster (`openclaw config get agents`), l'identité des modèles (`model_identity.verify_model_lock`) et prennent le verrou `state/worker.lock` (`project_worker.worker_lock`) avant d'invoquer `openclaw agent`. Un message envoyé depuis la Control UI par `chat.send` atteint le Gateway sans passer par ces contrôles. Le verrou partagé avec la maintenance, le profil jeux et le worker n'est donc **pas** appliqué par construction. C'est un risque structurel (R01, P0), pas un incident observé : il doit être reproduit dans un profil isolé en G05-T1/T2.
2. **Les Projets natifs ne couvrent pas tous les projets métier** (`AMONT-DOC`). L'onglet Projects enregistre des checkouts Git sur l'hôte du Gateway (ou des clones GitHub) et des workspaces d'agents. L'enregistrement est réservé aux administrateurs (`operator.admin` pour supprimer un clone géré, `operator.write` pour voir les chemins). Un projet accordé par rôle s'ouvre toujours dans un nouveau Worktree, qui exige un commit initial. Les projets ClawFedora sous `/data/IA/Openclaw/projects/<id>/` ne sont pas des dépôts Git : leur identité, leur état et leurs preuves restent la propriété du worker. Le natif apporte la navigation (Sessions, groupes, Projects), pas le moteur métier.
3. **Plusieurs valeurs par défaut de la Control UI ouvrent des surfaces non souhaitées** (`AMONT-DOC`). Il s'agit de :
   - la récupération automatique des favicons et aperçus de liens (`controlUi.automaticallyFetchFavicons`, défaut `true`, appels réseau sortants) ;
   - la découverte des Templates ClawHub (`controlUi.experimental.templates`, défaut `true`, création d'agents) ;
   - l'interface native des plugins non sandboxée (`controlUi.experimental.customPlugins`, défaut `true`) ;
   - les agents CLI (`cliAgents.enabled`, défaut `true`) ;
   - les téléversements (`uploads.enabled`, défaut `true`) ;
   - la carte Communauté ;
   - le repli du jeton GitHub de la Control UI sur `GH_TOKEN`/`GITHUB_TOKEN`.

   La configuration générée par `openclaw_config.py` ne les fixe pas aujourd'hui (`CODE`). Les destinations cloud workers ne sont pas annoncées tant que `cloudWorkers` est absent (`AMONT-DOC`), ce qui est le cas.

**Conséquence.** La cible est réalisable **sans second moteur de projets ni seconde interface**, à condition de :
- (a) refuser ou admettre chaque trajet natif d'inférence par le même contrôle d'admission, en échec fermé ;
- (b) laisser le worker propriétaire des projets métier et exposer ses commandes dans OpenClaw par les mécanismes natifs (outils du plugin existant, commandes, groupes de sessions) ;
- (c) neutraliser explicitement les surfaces par défaut non nécessaires.

Si (a) se révèle impossible avec les hooks disponibles, G05-T1/T2 doit répondre `BLOCKED` pour la capacité concernée, et non contourner.

## 3. ADR-G05-001 — OpenClaw natif, interface utilisateur exclusive

| Champ | Contenu |
| --- | --- |
| Statut | **Décision validée par Mathias** (feuille de route v2.0, D01–D08). **Réalisation : non commencée.** Les points D09 et D10 restent à arbitrer ou à confirmer. |
| Date | 20 décembre 2026 (consignation G05-T0) |
| Contexte | L'Atelier maison (`dashboard.py`, `web/*`, `chat_gateway`) reproduit des fonctions natives du Gateway. Le programme vise moins de composants, sans perte de garanties. |
| Décision | (1) La Control UI et la TUI/CLI d'OpenClaw `2026.12.7` sont, en cible, les seules surfaces utilisateur quotidiennes. (2) Les sept agents, les trois modèles locaux et Ollama comme unique backend sont conservés. (3) Le worker ClawFedora reste propriétaire des projets métier, de leurs états, preuves et approbations. (4) Aucune reproduction ni parité écran par écran avec l'ancien Atelier. (5) Une extension métier minimale n'est ajoutée que si un mécanisme natif ne suffit pas. |
| Hors décision | Remplacement d'Ollama, nouveau provider, inférence distante, upgrade d'OpenClaw, activation de cloud workers, de Templates ClawHub ou de sous-agents natifs. |
| Conséquences | L'admission doit migrer d'une garde « par transport » vers une garde « par tour » côté Gateway, ou les trajets non couverts doivent être fermés. L'Atelier devient transitoire (D06), avec retrait seulement après preuve et rollback. |
| Critères de promotion | Voir §8 (T-01..T-27) et §9 (GO par lot). |
| Rollback temporaire | Pendant G05, l'Atelier `18890` reste la référence. Un candidat NO-GO revient à cette référence le temps de la correction, **sans** devenir un second portail permanent. |

### 3.1 Alternatives d'implémentation au sein de la cible

Seules des variantes de mise en œuvre de la cible native sont comparées.

| Besoin | Option A | Option B | Option C | Recommandation (à éprouver en T1/T2) |
| --- | --- | --- | --- | --- |
| Admission commune de chaque tour | Hook `before_agent_run` dans le plugin existant `clawfedora-toolkit` : refus si verrou, profil jeux, roster ou identité modèle invalides | Hook `before_model_request` (désactivé par défaut, exige `allowModelRequest`) | Fermer `chat.send` aux scopes quotidiens et passer par un outil worker uniquement | **A**, en échec fermé, avec C en repli. B n'est pas retenue : elle exige une permission supplémentaire et agit trop tard (après construction du prompt). A exige `plugins.entries.clawfedora-toolkit.hooks.allowConversationAccess: true` pour un plugin non fourni, ce qui est un **changement de permission** soumis à décision en T2. |
| Verrou partagé Gateway/worker | Le hook prend le même `flock` que `worker_lock` | Service d'admission IPC dédié | `maxConcurrent: 1` seul | **A**. B n'est envisagée que si A ne peut garantir la libération en fin de tour. C ne suffit pas : il ne voit ni le worker, ni la maintenance, ni le profil jeux. |
| Projets métier depuis l'UI | Outils `clawfedora_*` du plugin existant appelant `project_cli` (création, liste, reprise, état) | Groupes de sessions natifs (`sessions.groups.*`) nommés par identifiant projet canonique | Plugin UI natif (page dédiée) | **A + B**. C n'est retenue que si un besoin indispensable reste inaccessible : son code s'exécute dans l'origine de la Control UI avec l'autorité de l'opérateur, sans sandbox. |
| Projets Git (dépôts de code) | Projects natif en lecture, enregistrement par l'administrateur | Clone GitHub depuis l'UI | — | **A** pour les dépôts existants. Le clone GitHub reste désactivé tant que les jetons et le périmètre ne sont pas audités (G05-T5). |
| Approbations GitHub/Notion | Garder `chat_approvals` et les jetons opérateur côté Python, outil de proposition côté agent | Approbations natives (`operator.approvals`) | — | **A** au départ. B ne sera évaluée qu'en T4/T5 si l'approbation native se lie à la cible et à l'empreinte exactes. |

## 4. Gestion des projets : natif et métier

| Fonction attendue | Natif OpenClaw 2026.12.7 (`AMONT-DOC`) | Worker ClawFedora (`CODE`/`CI`) | Répartition proposée |
| --- | --- | --- | --- |
| Créer / initialiser | Register project : checkout Git ou clone GitHub, réservé aux administrateurs | `project_intake`, `project_cli` (`INTAKE_READY`, sources, objectif) | Worker propriétaire ; déclenchement depuis un outil ou une commande native |
| Retrouver / rouvrir | Onglet Projects (`projects.list`), Sessions groupées par projet, `/new` avec dossier de travail | `dashboard` `/api/project`, `project_resume`, `project_retrieval` | Navigation native ; état et reprise par le worker |
| Choisir les agents | Sélecteur d'agent natif, roster du Gateway | Contrats de rôles `config/core/agents.yaml` | Natif, roster figé par la configuration générée |
| Préparer / lancer / suivre une mission | Aucun moteur de mission natif équivalent documenté | `project_engine`, `project_queue`, `project_control`, `chat_run.run_command` | Worker uniquement ; exposition par outils |
| Fichiers, sources, décisions, livrables | Arborescence du workspace de session ; téléchargement de fichiers | `artifact_exchange`, `file_artifacts`, `project_proofs` | Lecture native du workspace, contrôle d'intégrité par le worker |
| Reprise après interruption | Reconnexion et reprise de session natives | `project_resume`, verrou worker, pas de reprise automatique d'une opération incertaine | Worker reste l'autorité ; la reprise native de session n'implique pas une reprise de mission |
| Isolement Git | Worktrees (commit initial requis) | Projets non Git | Worktrees réservés aux dépôts de code ; non applicables aux projets métier |

**À éprouver en T1/T3 :**
- rattachement d'une session native à un identifiant projet canonique sans que le texte du modèle décide de cet identifiant ;
- comportement de Projects avec un dossier non Git (attendu : refus) ;
- effets de `sessions.visibility: "self"` sur les groupes.

## 5. Cartographie code → contrôle → test → capacité amont

Statuts : **K** conserver ; **R** remplacer la présentation par le natif ; **A** adapter sans perte de garantie ; **H** historique/compatibilité ; **?** preuve manquante. Aucun fichier n'est supprimé en G05. Une responsabilité dupliquée ne condamne pas un fichier entier.

| Composant (chemin, symbole) | Responsabilité et appelants | Données / privilèges / réseau | Tests existants | Capacité amont | Statut | Preuve attendue, lot, rollback |
| --- | --- | --- | --- | --- | --- | --- |
| `config/core/agents.yaml`, `agents/`, `agents/_skills/` | Sept rôles, compétences | Lecture seule | `test_openclaw_config.py`, `test_agents.py`, `test_tool_roles_parity.py` | Roster natif | K | Roster exact à chaque tour (T-02, T2) |
| `config/model_catalog.yaml`, `config/core/model_routing.yaml`, `model_identity.verify_model_lock` | Identité exacte des trois modèles ; appelé par `project_worker`, `lifecycle`, `observation_vision`, `notion_semantic_review` | `state/` modèle verrouillé | `test_runtime_maintenance_restore.py`, `test_daily_observations.py`, `test_local_only_contracts.py` | Aucun contrôle d'empreinte natif documenté | K/A | Vérification avant génération sur trajet natif (T-03, T2) |
| `config/runtime_versions.yaml`, verrous npm/Python, `version_lock.py` | Versions exactes | — | `test_openclaw_version_lock.py`, `test_config_versions.py`, `test_worker_runtime_versions.py` | `update.auto` désactivable ; outil `gateway` refusé | K | Aucune mise à jour depuis l'UI (T-01/T-09) |
| `openclaw_config.build_openclaw_patch`, `scripts/linux/03_configure_openclaw.sh` | Configuration générée : loopback, provider Ollama seul, `maxConcurrent: 1`, outils refusés, cron désactivé, `chatCompletions` conditionné | Écrit le patch de configuration | `test_openclaw_config.py`, CI `native-openclaw` | Schéma 2026.12.7 | A | Ajout futur des neutralisations Control UI (§2 point 3), en T1 sur profil isolé puis T2 |
| `project_worker.worker_lock`, `maintenance_lock` (`state/worker.lock`) | Une génération ; maintenance et profil jeux exclusifs | `flock` sur fichier `0600` | `test_maintenance_lock.py`, `test_project_queue.py`, `test_project_pause.py`, `test_orchestration_acceptance.py` | Non connu du Gateway | K/A | Même verrou pris par le trajet natif (T-06, T2) ; bloquant |
| `project_worker.openclaw_runner` | Vérifie version, roster, modèles ; lance `openclaw agent --message-file` | Fichier de message privé (`prompt_transport`) | `test_openclaw_termination.py`, `test_project_engine.py` | `before_agent_run` documenté pour les runners embarqué/CLI | K | Non-régression G01 (T-04/T-07) |
| `chat_gateway.make_server`, `BridgeHandler` | Pont de chat éphémère loopback : admission, historique borné, verrou worker | Jeton éphémère, port temporaire | `test_chat_gateway.py`, `test_chat_gateway_stream.py`, `test_chat_termination.py` | `chat.send` WebSocket du Gateway | A | Contrôles transférés au hook d'admission avant retrait du transport (T4) |
| `atelier_chat.py`, `web/discussions.*`, `state/atelier-chats` | Conversations de l'Atelier, persistance JSON | Historique local | `test_atelier_chat.py`, `test_native_chat_recovery.py` | Sessions natives, historique, renommage, fork | R + H | Archive lecture seule ou export ; aucune suppression avant sauvegarde vérifiée (T-14/T-23, T4/T6) |
| `native_stream.py`, `atelier_chat_stream.py`, `chat_gateway_stream.py`, `stream_transport.py` | Streaming via `chatCompletions` sur approbation explicite | Jeton opérateur du Gateway lu côté Python | `test_native_stream.py`, `test_atelier_chat_stream.py`, `test_stream_transport.py` | Streaming natif de la Control UI | R/A | Fin attestée, aucune double génération (T-07) |
| `openclaw_reply.py`, `structured_response.py`, `prompt_transport.py` | Contrat de fin, refus des sorties partielles structurées | Fichiers privés tmpfs | `test_openclaw_termination.py`, `test_prompt_transport.py` | — | K/A | Non-régression G01 (T-07) |
| `operator_access.py` | Clé opérateur de l'Atelier (`18890`), publication atomique | Fichier de clé privé | `test_operator_access.py` | Scopes `operator.*`, appairage d'appareils | K/A | Scope quotidien sans `operator.admin` (T-08/T-09, T2) |
| `dashboard.py`, `web/dashboard.*`, `web/workbench.*`, `project_ui.py` | Routes HTTP `/api/*` : projets, chat, GitHub, Notion, vision, performance | Loopback `18890`, lectures locales | `test_dashboard*.py`, `test_project_ui.py`, `test_workbench_browser.py` | Control UI | R/A | Commandes métier exposées par outils ; aucune route conservée sans appelant (T6) |
| `chat_approvals.py` | Approbations liées à la cible et à l'empreinte | Jetons opérateur côté Python | `test_chat_approvals.py` | `operator.approvals` | K/A | Rejeu et cible modifiée refusés (T-16) |
| `project_engine`, `project_queue`, `project_control`, `project_intake`, `project_resume`, `project_revision`, `project_proofs`, `project_cli` | Domaine métier et orchestration déterministe | `/data/IA/Openclaw/projects/` | `test_project_*.py`, `test_multi_project_selection.py` | Aucun équivalent natif | K | Inchangés ; exposition par outils (T3/T4) |
| `artifact_exchange`, `file_artifacts`, `chat_artifacts`, `chat_files` | Collecte bornée, empreintes | Workspace et projet | `test_file_artifacts.py`, `test_native_chat_downloads.py` | Téléversements (`uploads.enabled`), téléchargement | K | Traversal/symlink refusés (T-13) |
| `document_*` (G03) | Studio documentaire, assemblage | Projet | Suites G03 | — | K | Non-régression (T-18, T5) |
| `research_*`, `web_access.py`, `knowledge.py` (G04) | Recherche, reçus, mode privé, FTS5 | `state/web-access`, SQLite | Suites G04, `test_knowledge.py` | `memory-core` désactivé ; recherche Web `parallel-free` | K | Mode privé respecté (T-11/T-17) |
| `plugins/clawfedora-toolkit/index.mjs` (20 outils `clawfedora_*`) | Outils par rôle via `execFile` de `clawfedora.agent_tools` | Environnement minimal, aucun shell | `test_tool_roles_parity.py`, `test_agents.py`, CI `native-openclaw` | API de plugins (outils, hooks, UI native expérimentale) | A | Support du hook d'admission et des outils projet (T2/T3) |
| `agent_environment.py` | Environnement minimal, jetons exclus | — | `test_agent_environment.py`, `test_trust_boundaries.py` | « SecretRef n'est pas une frontière OS » | K | Sentinelles absentes (T-10) |
| `github_*`, `notion_*`, `web/github.*`, `web/notion*` | Lecture, diff, approbation, écriture bornée | Jetons opérateur, réseau explicite | `test_dashboard_github.py`, `test_dashboard_notion.py` | GitHub natif de la Control UI (clone, aperçus) | K/A/R | Pas de jeton GitHub natif implicite (T-19, T5) |
| `devops_*`, `containers/` | Laboratoire Podman rootless sans réseau | Conteneurs | `test_devops_lab.py`, `test_devops_iteration.py`, `test_devops_sandbox.py` | — | K | Aucun shell hôte (T-20) |
| `desktop_*`, `browser_*`, `observation_vision`, `local_vision` | Wayland, consentement, navigateur isolé | Portail | `test_desktop_portal.py`, `test_desktop_native_session.py`, `test_browser_rehearsal.py` | `browser` refusé dans la configuration | K/A | T-21 ; aucune action réelle en CI |
| `ollama_api.py`, `gpu_*`, `lifecycle.py` | Inventaire, VRAM, santé | Loopback `11434` | `test_local_ollama_transport.py`, `test_ollama_profile_transaction.py`, `test_lifecycle.py` | Provider Ollama natif | K | T-24 en C12 uniquement |
| `storage.py`, `encrypted_backup.py`, `config/storage.json` | `/data/IA/Openclaw`, sauvegarde | Volume dédié | `test_storage.py`, `test_backup_atomic_restore.py` | — | K | Sauvegarde avant migration d'historique (T-23) |
| Open WebUI, OpenRouter, anciens chemins cloud | Retirés | — | `test_local_only_contracts.py` | Cloud workers absents si `cloudWorkers` non configuré | H/refus | Aucune réintroduction (T-11) |

Tous les tests cités ici, ainsi que ceux du mandat v1.1 §11, existent au SHA de base.

### 5.1 Surfaces natives à inventorier et décider (`AMONT-DOC`)

| Surface | Défaut amont | Décision proposée | Lot |
| --- | --- | --- | --- |
| Control UI servie par le Gateway (`gateway.controlUi.enabled`) | Servie | Activation **uniquement** sur profil isolé en T1 ; production inchangée jusqu'à T6 | T1/T6 |
| `chat.send` et historique WebSocket | Disponible pour `operator.write` | Admission commune (R01) ou refus | T2 |
| Endpoint HTTP `chatCompletions` | Contrôlé par `native_stream.opted_in` | Inchangé ; retrait en T4 si le streaming natif suffit | T4 |
| Favicons et aperçus de liens | Actifs (réseau sortant) | Désactiver | T1/T2 |
| Templates ClawHub | Actifs | Désactiver (création d'agents hors roster) | T1/T2 |
| UI native des plugins | Active, sans sandbox | Désactiver ; n'ouvrir que pour le plugin local revu si l'option C du §3.1 devient nécessaire | T2 |
| Agents CLI | Actifs | Désactiver | T2 |
| Téléversements | Actifs | Décider avec T-13 (taille, extension, projet) | T3 |
| Cloud workers, `/new` vers le cloud, `sessions.dispatch` | Non annoncés sans `cloudWorkers` | Ne pas configurer ; tester l'absence | T2 |
| Partage public de transcription | Document anonyme en lecture | Vérifier qu'aucune publication n'est possible avec les scopes quotidiens | T2 |
| Clone GitHub et jeton de la Control UI | Repli sur `GH_TOKEN`/`GITHUB_TOKEN` | Aucun jeton GitHub dans l'environnement du Gateway ; tester | T2/T5 |
| Approbations, questions, Talk | Scopes dédiés | Conserver hors du scope quotidien sauf besoin démontré | T2/T4 |
| Automatisations (`operator.cron`) | Incluses dans `operator.write` | `cron.enabled: false` déjà configuré ; vérifier l'effet sur l'UI | T2 |

## 6. Anomalies et imprécisions relevées dans les documents fournis

| N° | Constat | Nature | Traitement |
| --- | --- | --- | --- |
| AN-01 | Les deux documents confient G05-T0 à Mistral ; Mathias l'a confié à Claude | Attribution | Rapport rédigé par Claude ; contre-audit ChatGPT inchangé |
| AN-02 | « 11/11 jobs » sur `main` : exact pour le workflow CI, mais l'ensemble compte 17 contrôles réussis et 1 ignoré | Précision | Valeurs détaillées au §1 |
| AN-03 | `STATUS.md` présentait encore #567 en brouillon et ne consignait pas la fusion de #569 | Retard documentaire | Rapprochement ajouté sans effacer l'historique |
| AN-04 | D04 qualifie la gestion de projets de « capacité native documentée » : la documentation la limite aux checkouts Git et workspaces d'agents, enregistrés par un administrateur | Imprécision | §4 ; projets non Git restent métier |
| AN-05 | Le mandat cite `before_model_request` parmi les hooks à examiner : il est désactivé par défaut pour tous les plugins et exige `allowModelRequest`. Les hooks de conversation d'un plugin non fourni exigent `allowConversationAccess` | Prérequis non mentionné | Toute activation est un changement de permission, décidé en T2 |
| AN-06 | Le mandat traite la Control UI comme à activer ; la documentation amont indique qu'elle est servie par défaut par le Gateway. Son état effectif sur le poste n'est pas connu | Hypothèse à vérifier | T1 : inspection de la configuration effective, sans modification de production |
| AN-07 | Plusieurs défauts amont (favicons, Templates, UI de plugins, agents CLI, jeton GitHub) ne sont pas cités par le mandat | Lacune | Ajoutés au §5.1 et à R05–R07 |
| AN-08 | Liens vers une bibliothèque de fichiers externe dans la feuille de route | Source non vérifiable depuis le dépôt | Non reproduits dans le dépôt |

Les chemins cités au §6 du mandat (par exemple `src/clawfedora/web/discussions.*`, `config/core/knowledge_policy.yaml`, `scripts/linux/lib/runtime.sh`) existent tous au SHA de base.

## 7. Risques et mitigations

| ID | Gravité | Risque | Statut | Preuve | Impact | Lot | Réponse |
| --- | --- | --- | --- | --- | --- | --- | --- |
| R01 | P0 | `chat.send` (UI/TUI) déclenche une génération sans `worker.lock`, roster ni identité modèle | Structurel, non reproduit | `CODE` (contrôles dans `openclaw_runner`/`chat_gateway` seulement) | Double inférence, maintenance non protégée, modèle non vérifié | T1 (reproduction), T2 | Hook `before_agent_run` en échec fermé, ou fermeture du trajet ; bloquant pour toute bascule |
| R02 | P1 | Absence ou erreur du hook laisse passer le tour | Hypothèse | `AMONT-DOC` (couverture par runner variable) | Contournement | T2 | Test plugin absent, désactivé ou en exception (T-05) |
| R03 | P1 | Le scope quotidien inclut `operator.admin` (configuration, mises à jour, hooks natifs) | À vérifier | `AMONT-DOC` | Modification du roster ou des versions depuis l'UI | T2 | Appareil quotidien appairé sans `operator.admin` ; admin séparé (T-08/T-09) |
| R04 | P1 | Activer les hooks de conversation est un changement de permission | Confirmé (prérequis documenté) | `AMONT-DOC` | Plugin lisant les conversations | T2 | Décision explicite de Mathias, limitée à `clawfedora-toolkit` |
| R05 | P1 | Appels réseau sortants par défaut (favicons, aperçus, ClawHub) | Confirmé dans la documentation | `AMONT-DOC` | Divulgation, réseau non nécessaire | T1/T2 | Neutralisation explicite, puis test de trafic sans secret (T-11) |
| R06 | P1 | UI native de plugin non sandboxée, exécutée avec l'autorité de l'opérateur | Confirmé dans la documentation | `AMONT-DOC` | Escalade dans l'origine de la Control UI | T2 | `customPlugins: false` sauf besoin démontré et code revu |
| R07 | P1 | Jeton GitHub repris de l'environnement du Gateway | Hypothèse | `AMONT-DOC` | Écriture GitHub hors approbation | T2/T5 | Environnement du Gateway sans jeton (`agent_environment`), test de sentinelle (T-10) |
| R08 | P1 | Confusion projet/session : identifiant choisi par le modèle | Hypothèse | `CODE` + `AMONT-DOC` | Mélange de projets | T3 | Identifiant canonique fixé côté outil ; tests deux projets/deux rôles (T-12) |
| R09 | P1 | Perte d'historique `state/atelier-chats` lors du retrait | Hypothèse | `CODE` | Perte de données | T4/T6 | Sauvegarde, export idempotent, archive en lecture seule (T-14/T-23) |
| R10 | P1 | Fin de tour incertaine (déconnexion, abort) traitée comme terminée | Hypothèse | `CODE` (garanti par G01 sur le trajet actuel seulement) | Libération prématurée, sortie partielle promue | T2/T4 | Libération du verrou à la fin attestée du tour (T-07) |
| R11 | P2 | API de plugins et UI amont expérimentales, susceptibles de changer | Confirmé dans la documentation | `AMONT-DOC` | Dette de maintenance | T5/T7 | Version exacte figée ; tests natifs CI |
| R12 | P2 | Même UID : loopback n'isole pas d'un processus local hostile | Limite connue | [TRUST_BOUNDARIES](TRUST_BOUNDARIES.md) | Lecture locale | Hors G05 | Limite documentée ; décision dédiée si incompatible |
| R13 | P2 | Worktrees inapplicables aux projets non Git | Confirmé dans la documentation | `AMONT-DOC` | Attente utilisateur déçue | T3 | Documenter ; projets métier hors Worktrees |
| R14 | P3 | Ergonomie native différente de l'Atelier | Attendu | — | Habitudes | T5 | Non bloquant par décision (pas de parité) |

## 8. Plan de lots G05-T1..T7 et critères de réception

Les identifiants U01–U12 (parcours) et T-01..T-27 (cas de test) du mandat v1.1 sont conservés sans renumérotation. Chaque lot exige une PR dédiée, la CI verte sur le SHA exact, un contre-audit indépendant et la décision de Mathias. **Aucun lot ne démarre sans GO explicite.**

| Lot | Préconditions | Livrables | Réception (identifiants conservés) | Point d'arrêt humain |
| --- | --- | --- | --- | --- |
| T1 — Prototype isolé | GO T0 | Profil OpenClaw isolé (ports, état, configuration distincts), sans données ni comptes réels ; inventaire de la configuration effective ; reproduction ou réfutation de R01 | T-01, T-04, T-08, T-12 en préparation ; `CANDIDATE_SUPPORTED` ou `BLOCKED` par capacité | Décision sur R01/R04 |
| T2 — Admission et sécurité | GO T1 ; décision sur la permission des hooks | Hook d'admission en échec fermé, neutralisations du §5.1, matrice des surfaces | T-02..T-11, T-16 ; refus observés **sans effet**, plus témoin légitime | Aucune route active non protégée |
| T3 — Projets en lecture | GO T2 | Outils de liste, état et reprise de projet ; rattachement session ↔ projet canonique | U02, U03 (consultation), U04, U07, U12 ; T-12, T-13, T-22, T-26 | Isolement sur fixtures |
| T4 — Dialogues et missions | GO T3 | Création, mission, pause/reprise par outils ; plan de transfert de l'historique | U01–U05, U11, U12 ; T-07, T-12..T-16, T-23 ; non-régression G01–G03 | Aucune mutation non autorisée |
| T5 — Intégrations métier | GO T4 | Accès aux recherches, documents, GitHub/Notion, DevOps, bureau | U06–U10 ; T-17..T-22 | Capacités physiques `NOT_RUN` affichées |
| T6 — Bascule candidate | GO T5 | Bascule réversible, retrait préparé de l'Atelier, archive d'historique | T-23, T-25, T-27 ; rollback éprouvé | Décision de Mathias ; physique séparé |
| T7 — Consolidation | GO T6 logiciel | Guides, carnet C11/C12/E00 natif, rattachement des preuves | T-01..T-27 rattachés aux tests ; T-26 | `READY_FOR_NEXT_WORKSTREAM` logiciel |

T-24 (performance) et les volets physiques de T-03, T-19..T-25 relèvent de C12, après E00.

## 9. Liens avec le programme et arbitrages ouverts

- **Programme E00–E13.** Cette ADR est une décision d'interface. Elle ne réceptionne aucun chantier du [programme ClawFedora Excellence](PROGRAMME_CLAWFEDORA_EXCELLENCE.md). Avant E00, aucune capacité native n'est déclarée reçue ni mise en exploitation. G05-T2 alimente E12 ; G05-T3/T4 alimentent E04 ; G05-T5 alimente E02/E05.
- **D09 — Reprise de G04-8 : à arbitrer.** G04-8 reste suspendu. G05-T0 n'identifie aucune dépendance technique bloquante entre G04-8 et G05-T1/T2 : G04-8 concerne le domaine recherche, que la transition conserve (statut K). La reprise après G05-T7 reste une **recommandation**, non un ordre. Une reprise plus tôt est techniquement possible si elle ne touche ni l'admission ni les surfaces natives, sous réserve de la décision de Mathias.
- **D10 — Découpage G06–G10 : à confirmer.** Aucun lot G06–G10 n'est engagé ni réordonné par G05.
- **Questions à Mathias pour T1/T2.**
  1. Accepter le principe d'un appareil quotidien sans `operator.admin` et d'un accès administrateur séparé.
  2. Accepter, au moment de T2, la permission `allowConversationAccess` limitée à `clawfedora-toolkit` si le hook `before_agent_run` est retenu.
  3. Statuer sur D09.

## 10. Limites de cette étude

- Aucune exécution d'OpenClaw, du Gateway, de la Control UI ou de la TUI : les capacités natives sont `AMONT-DOC`.
- Le code source minifié du bundle `dist/control-ui/` n'a pas été audité ligne à ligne ; seule sa présence et ses modules ont été constatés.
- L'état effectif de la configuration sur le poste de Mathias est inconnu (`NOT_RUN`).
- La réception Fedora 45 / B580 / Wayland / SELinux est `NOT_RUN`. Le verdict du poste reste `NOT_END_TO_END_QUALIFIED`.

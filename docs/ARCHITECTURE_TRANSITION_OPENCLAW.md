# Transition vers OpenClaw natif — étude G05-T0 et ADR-G05-001

> **Nature du document.** Il s'agit d'une étude documentaire contradictoire et d'une décision d'architecture (ADR). **Rien n'est encore réalisé.** Aucun runtime, modèle, permission, dépendance, workflow ni composant n'est modifié par G05-T0. L'interface quotidienne **actuelle** reste l'Atelier sur `127.0.0.1:18890` (voir [Atelier unifié](ATELIER_UNIQUE_CHAT_OLLAMA.md)) tant que les lots G05-T1 à G05-T6 ne sont pas livrés, contre-audités et acceptés par Mathias. La réception Fedora/B580 reste `NOT_RUN`. Le prototype G05-T1 ([rapport](validation/G05_T1_NATIVE_SURFACES.md)) observe le candidat dans un profil jetable ; il ne modifie pas davantage le runtime.

## 1. Référence examinée

| Élément | Valeur vérifiée | Preuve |
| --- | --- | --- |
| Base `main` | `617f999d0c76eb2f0ba032337d64c386026d71b7` (fusion de #569, 20 décembre 2026 à 19:18:27Z) | API GitHub ; aucune PR ouverte au démarrage |
| CI de la base | CI 50668625984, CodeQL 50668625796, Dependency Audit 50668625695, npm Tar8 Rebuild 50668626116 : verts. Le workflow CI compte 11 jobs ; l'ensemble des workflows présente 17 contrôles réussis et 1 contrôle `main only` ignoré (préparation de release brouillon) | Check-runs du SHA |
| OpenClaw | `2026.12.7` pour cette étude ; `2026.12.21` depuis le 26 décembre 2026 ([registre](REGISTRE_DECISIONS_ARCHITECTURE.md)). Verrou exact, mise à jour automatique désactivée | `config/runtime_versions.yaml`, `config/core/openclaw_policy.yaml` |
| Paquet amont examiné | `openclaw-2026.12.7.tgz` téléchargé depuis le registre npm, empreinte SHA-512 identique à `config/install_artifact_integrity.json` et au verrou `config/npm-runtime/package-lock.json` | Comparaison d'empreintes ; examen hors dépôt de la documentation embarquée `docs/` et du bundle `dist/`. Fichiers et lignes exacts : [annexe B](#annexe-b--sources-amont-exactes) |
| Ollama | `0.40.19`, seul backend d'inférence | `config/runtime_versions.yaml` |
| Documents de mandat | Feuille de route Premium v2.0 et mandat de transition v1.1, fournis par Mathias | Hors dépôt ; non copiés |

**Niveaux de certitude utilisés dans ce document.** `CODE` : lu dans le dépôt au SHA de base. `CI` : couvert par un test exécuté en CI. `SYNTH` : démontré sur données synthétiques. `AMONT-DOC` : affirmé par la documentation embarquée du paquet 2026.12.7, **non éprouvé** dans un profil isolé. `HYPOTHÈSE` : déduction à vérifier. `NOT_RUN` : non exécuté. Aucune capacité amont n'a été lancée pendant G05-T0 : toutes les affirmations sur le natif sont au mieux `AMONT-DOC`.

## 2. Avis architectural indépendant

**Accord sur la cible, avec trois conditions préalables.** Le choix d'OpenClaw natif (Control UI, TUI et CLI) comme environnement utilisateur exclusif est faisable et réduit la dette : l'Atelier maison duplique la gestion des conversations, des sessions, du streaming et une partie de l'authentification que le Gateway fournit déjà. Il n'est pas réarbitré ici.

En revanche, l'étude du code et de la documentation amont fait apparaître des écarts qui doivent être levés **avant** toute bascule.

1. **L'admission ClawFedora n'est pas dans le Gateway** (`CODE`). Aujourd'hui, chaque génération passe par `project_worker.openclaw_runner` ou `chat_gateway`, qui vérifient la version d'OpenClaw, le roster (`openclaw config get agents`), l'identité des modèles (`model_identity.verify_model_lock`) et prennent le verrou `state/worker.lock` (`project_worker.worker_lock`) avant d'invoquer `openclaw agent`. Un message envoyé depuis la Control UI par `chat.send` atteint le Gateway sans passer par ces contrôles. Le verrou partagé avec la maintenance, le profil jeux et le worker n'est donc **pas** appliqué par construction. C'est un risque structurel (R01, P0). G05-T1 l'a confirmé dans un profil jetable, avec inférence simulée ([rapport T1](validation/G05_T1_NATIVE_SURFACES.md)) : l'état du verrou, mesuré à chaque requête, était tenu sur huit chemins, dont la Control UI, `sessions.send` et `openclaw agent --local` Gateway arrêté. Aucun incident n'est observé sur le poste. Le §3.2 précise les cas que toute solution devra traiter : tours déjà admis par le worker, double acquisition, fins incertaines, expiration des hooks et inférence directe vers Ollama. **G05-T2a** implémente l'admission commune dans le toolkit de production. Sur le même candidat, en profil jetable, les tours natifs sont refusés sans aucune requête modèle tant que le worker détient le verrou, et admis sinon en prenant ce verrou ([rapport T2a](validation/G05_T2A_NATIVE_ADMISSION.md), §3.2).
2. **Les Projets natifs ne couvrent pas tous les projets métier** (`AMONT-DOC`). L'onglet Projects enregistre des checkouts Git sur l'hôte du Gateway (ou des clones GitHub) et des workspaces d'agents. L'enregistrement est réservé aux administrateurs (`operator.admin` pour supprimer un clone géré, `operator.write` pour voir les chemins). Un projet accordé par rôle s'ouvre toujours dans un nouveau Worktree, qui exige un commit initial. Les projets ClawFedora sous `/data/IA/Openclaw/projects/<id>/` ne sont pas des dépôts Git : leur identité, leur état et leurs preuves restent la propriété du worker. Le natif apporte la navigation (Sessions, groupes, Projects), pas le moteur métier.
3. **Plusieurs valeurs par défaut de la Control UI ouvrent des surfaces non souhaitées** (`AMONT-DOC`). Il s'agit de :
   - la récupération automatique des favicons et aperçus de liens (`controlUi.automaticallyFetchFavicons`, défaut `true`, appels réseau sortants) ;
   - la découverte des Templates ClawHub (`controlUi.experimental.templates`, défaut `true`, création d'agents) ;
   - l'interface native des plugins non sandboxée (`controlUi.experimental.customPlugins`, défaut `true`) ;
   - les agents CLI (`cliAgents.enabled`, défaut `true`) ;
   - les téléversements (`uploads.enabled`, défaut `true`) ;
   - la carte Communauté ;
   - le repli du jeton GitHub de la Control UI sur `GH_TOKEN`/`GITHUB_TOKEN`.

   La configuration générée par `openclaw_config.py` ne les fixait pas avant T2b (`CODE`). **T2b** les fixe explicitement (rapport [T2b §2](validation/G05_T2B_NATIVE_SURFACES.md)). Les destinations cloud workers ne sont pas annoncées tant que `cloudWorkers` est absent (`AMONT-DOC`), ce qui est le cas.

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
| Critères de promotion | Voir §8, l'[annexe A](#annexe-a--parcours-u01u12-et-cas-t-01t-27) (U01–U12, T-01..T-27) et §9. |
| Rollback temporaire | Pendant G05, l'Atelier `18890` reste la référence. Un candidat NO-GO revient à cette référence le temps de la correction, **sans** devenir un second portail permanent. |

### 3.1 Alternatives d'implémentation au sein de la cible

Seules des variantes de mise en œuvre de la cible native sont comparées.

| Besoin | Option A | Option B | Option C | Recommandation (à éprouver en T1/T2) |
| --- | --- | --- | --- | --- |
| Admission commune de chaque tour | Hook `before_agent_run` dans le plugin existant `clawfedora-toolkit` : refus si verrou, profil jeux, roster ou identité modèle invalides | Hook `before_model_request` (désactivé par défaut, exige `allowModelRequest`) | Fermer `chat.send` aux scopes quotidiens et passer par un outil worker uniquement | **A**, en échec fermé, avec C en repli. B n'est pas retenue : elle exige une permission supplémentaire et agit trop tard (après construction du prompt). A exige `plugins.entries.clawfedora-toolkit.hooks.allowConversationAccess: true` pour un plugin non fourni, ce qui est un **changement de permission** soumis à décision en T2. |
| Verrou partagé Gateway/worker | Le hook prend le même verrou que `worker_lock`, avec reconnaissance d'une admission interne authentifiée pour les tours du worker (§3.2) | Service d'admission IPC dédié | `maxConcurrent: 1` seul | **A**, sous les conditions du §3.2. Sans reconnaissance des tours déjà admis, A bloque le worker lui-même (R15). B n'est envisagée que si A ne peut garantir la libération en fin de tour. C ne suffit pas : il ne voit ni le worker, ni la maintenance, ni le profil jeux. |
| Projets métier depuis l'UI | Outils `clawfedora_*` du plugin existant, limités à la lecture et à la proposition (liste, état, reprise proposée), jamais un relais de `project_cli` brut (§3.3) | Groupes de sessions natifs (`sessions.groups.*`) nommés par identifiant projet canonique | Plugin UI natif (page dédiée) | **A + B**. C n'est retenue que si un besoin indispensable reste inaccessible : son code s'exécute dans l'origine de la Control UI avec l'autorité de l'opérateur, sans sandbox. |
| Projets Git (dépôts de code) | Projects natif en lecture, enregistrement par l'administrateur | Clone GitHub depuis l'UI | — | **A** pour les dépôts existants. Le clone GitHub reste désactivé tant que les jetons et le périmètre ne sont pas audités (G05-T5). |
| Approbations GitHub/Notion | Garder `chat_approvals` et les jetons opérateur côté Python, outil de proposition côté agent | Approbations natives (`operator.approvals`) | — | **A** au départ. B ne sera évaluée qu'en T4/T5 si l'approbation native se lie à la cible et à l'empreinte exactes. |

### 3.2 Admission : tours du worker, tours natifs et inférence directe (CA-570-01)

Cette section fixe les **exigences** qu'une solution T1/T2 devra satisfaire. Elle ne choisit pas l'implémentation.

**Constat de double acquisition** (`CODE` + `AMONT-DOC`).
- Le worker prend `state/worker.lock` (`flock` exclusif non bloquant, `project_worker.worker_lock`), puis lance `openclaw agent` sans `--local`.
- D'après `docs/cli/agent.md`, cette commande exécute le tour **par le Gateway**. Un hook `before_agent_run` installé dans le Gateway serait donc aussi déclenché pour les tours du worker.
- S'il tente à son tour de prendre `worker.lock`, il ouvre une nouvelle description de fichier. L'acquisition échoue, puisque le worker détient déjà le verrou, et le hook bloque le tour légitime : le worker se bloque lui-même (R15).
- `maintenance_lock` évite déjà ce piège entre scripts de maintenance, par héritage du descripteur 9. Ce mécanisme ne s'applique pas à un processus Gateway distinct.

**Deux catégories de tours à distinguer :**

| Catégorie | Origine | Ce que le contrôle doit établir |
| --- | --- | --- |
| Tour déjà admis | Worker, `chat_gateway`, vision, revue sémantique, sous le verrou détenu par l'appelant | Que l'appelant détient réellement le verrou pour **ce** tour, au moyen d'une admission interne authentifiée. Ne pas reprendre le verrou. |
| Tour natif | `chat.send`, `sessions.send`, `sessions.create` avec message initial, RPC `agent`, TUI, `/v1/chat/completions` | Prendre le verrou commun, vérifier le roster, l'identité des modèles et le profil jeux, ou refuser. |

**Exigences pour l'admission interne authentifiée :**
1. Elle est liée à **un** tour : session, agent, empreinte du message, durée de validité courte, usage unique.
2. Elle est émise par l'appelant qui détient le verrou et vérifiée côté Gateway hors du texte du modèle : jamais dans le prompt, les arguments d'un outil, l'historique ou une variable d'environnement transmise aux outils.
3. Elle n'est pas réutilisable par un client natif. Un indicateur de requête ne suffit pas.
4. Son absence, son expiration ou une divergence provoque un refus, jamais un passage.

**Fin de tour incertaine et expiration des hooks** (`AMONT-DOC`, `docs/plugins/hooks/reference.md`) :
- `before_agent_run` dispose de 15 secondes par défaut. Une erreur ou un dépassement **bloque** le tour, ce qui constitue un échec fermé favorable.
- En revanche, l'expiration **n'annule ni le handler ni ses effets**. Un handler qui obtiendrait le verrou après l'expiration le conserverait pour un tour refusé. L'acquisition doit donc être immédiate et non bloquante, et tout verrou obtenu après décision doit être relâché.
- `agent_end` est un hook d'observation : 30 secondes par défaut, puis « log and continue ». Il ne peut pas être la seule garantie de libération : il peut ne pas arriver (crash, redémarrage, `sessions.abort`) ou expirer.
- La libération doit suivre la **fin attestée** du tour (contrat G01). Une fin incertaine laisse le verrou tenu, en échec fermé, avec une procédure de reprise explicite et sans rejeu automatique.
- Node.js ne fournit pas `flock` en standard. T2a confirme qu'un processus auxiliaire porteur du bail suffit, sans dépendance nouvelle : l'interpréteur Python du runtime, déjà utilisé par les outils du toolkit.

**Réalisation G05-T2a** (`CODE`, mesurée sur le candidat ; [rapport T2a](validation/G05_T2A_NATIVE_ADMISSION.md)), corrigée après les deux tours du contre-audit CA-572. La permission `allowConversationAccess` a été accordée par Mathias, **limitée à `clawfedora-toolkit`** (R04).
- **Point d'entrée unique.** Le toolkit, chargé au démarrage (`activation.onStartup: true`), enregistre `before_agent_run` et `agent_end`, et pas `gateway_stop` : un arrêt n'est pas une fin attestée. Pour chaque tour, quel que soit le client, `before_agent_run` lance `python -m clawfedora.native_admission` avec l'environnement restreint des outils, sans le jeton du Gateway. Le helper lit le contexte complet du tour (agent, clé et identifiant de session, `runId`, fournisseur et modèle, empreinte SHA-256 du message) et les champs d'origine que le Gateway place lui-même dans le contexte du hook. Il en déduit la surface : `cli`, `http`, ou `other` (`chat.send`, `sessions.send`, tout le reste). Puis il rend une décision.
- **Tour déjà admis (exigences 1 à 4).** L'appelant qui détient `worker.lock` (`openclaw_runner`, source SSE de l'Atelier) émet un ticket privé avant le tour. Il est écrit sous `state/admission/`, en 0600, dans un dossier 0700. Le ticket est lié **exactement** à sa surface (`cli` ou `http` ; un tour `other` ne correspond jamais, CA-572-05), à l'agent, à la clé de session (`agent:<rôle>:explicit:<session>` pour la CLI, `agent:<rôle>:openai-user:clawfedora-<session>` pour le HTTP), à l'identifiant de session pour la CLI (le Gateway tire lui-même celui du HTTP), à l'empreinte du message, au PID détenteur du verrou et à l'inode du verrou. Il est valable 120 s et à usage unique (consommé par suppression). Il est émis seulement si le détenteur du verrou, lu dans `/proc/locks`, est l'appelant ou l'un de ses ancêtres. Le Gateway le vérifie hors du texte du modèle. Un ticket qui correspond mais qui a expiré, ou dont le détenteur ne tient plus le verrou, est consommé puis **refusé**. Aucune correspondance partielle n'est admise (CA-572-02) : une requête native qui reprend tout sauf un champ laisse le ticket intact, ce qui est mesuré sur le candidat pour `chat.send`, la route HTTP et la CLI. Le worker ne reprend jamais son propre verrou (R15 levé).
- **Tour natif.** Sans ticket correspondant, le helper prend `worker.lock` sans attendre : s'il est occupé, le tour est refusé. Il refuse aussi le profil jeux. Il revérifie ensuite ce que vérifie le worker : version d'Ollama, version du paquet OpenClaw, empreintes adoptées des modèles, roster des sept rôles et outils en lecture (même fonction `verify_roster` que le runner). Le modèle du tour doit être exactement le modèle local épinglé du rôle. Le helper garde le verrou jusqu'à la fin attestée de **ce** tour (`agent_end` du même `runId`).
- **Échec fermé et délais (R02, R16).** Une erreur, une réponse invalide, un helper muet au-delà de 10 s (le budget du hook est de 14 s) ou un contexte incomplet bloquent le tour. Un helper hors délai est tué. Il ne garde donc pas de verrou après un refus.
- **Exclusivité jusqu'à la fin attestée (CA-572-01, R10, R16).** Chaque tour admis laisse un registre `state/admission/inflight-*.json` (contexte complet, détenteur, propriétaire avec heure de démarrage). Seul `agent_end` de ce tour, avec le même contexte, le retire. Le worker et la source SSE attendent cette attestation avant de rendre la main. Sans elle, ils lèvent une génération incertaine. Un registre qui survit à son tour (helper tué, CLI expirée, client SSE parti, Gateway planté) fait refuser `worker_lock`, l'émission de ticket, les tours natifs, `maintenance_lock` et `claw_lock_worker`, donc la maintenance et l'activation du profil jeux. Les mesures sur le candidat montrent deux comportements. Un client CLI tué laisse le tour aller à son terme sous verrou. Une déconnexion SSE et un arrêt SIGTERM du Gateway produisent un `agent_end` (fin attestée). Un plantage SIGKILL n'en produit pas : un nouveau Gateway refuse alors tout tour jusqu'à la récupération.
- **Fin corrélée (CA-572-04).** `agent_end` n'atteste un tour que si `event.runId`, `ctx.runId` et le contexte de l'événement (agent, clé et identifiant de session, fournisseur, modèle, champs d'origine) reprennent exactement ceux de l'admission. Le helper le revérifie contre le registre, empreinte et surface comprises. Sinon, rien n'est attesté et le registre reste. Mesuré sur le candidat : les 14 fins reprennent le contexte admis.
- **Relance (CA-572-03).** Une relance n'est jamais admise sur le seul `runId`. Elle exige le même contexte complet, le helper natif vivant, et la revérification par le helper du registre, du modèle et de la détention du verrou. Démontré par tests ; pas provoqué sur le candidat.
- **Récupération sécurisée.** `python -m clawfedora.native_admission recover`, sous `worker.lock`, est refusée tant que le propriétaire enregistré (PID et heure de démarrage) vit. Il faut d'abord arrêter le Gateway. Elle est aussi refusée tant qu'Ollama a un modèle chargé (`GET /api/ps` en lecture, CA-572-06) : une liste vide, ou un Ollama arrêté, atteste qu'aucune génération ne se poursuit. L'attestation est archivée. Elle archive les registres dans `state/admission/recovered.jsonl` et ne rejoue **aucun** tour : 0 requête modèle après récupération, mesuré.

**Inférence directe vers Ollama hors Gateway** (`CODE`). Ces chemins appellent `127.0.0.1:11434` sans passer par OpenClaw. Sur le SHA de base, tous ceux qui s'exécutent sur le poste prennent déjà le verrou :

| Chemin | Appel | Verrou et contrôles actuels |
| --- | --- | --- |
| `local_vision.local_vision` | `/api/show`, `/api/chat` (Qwen vision) | `worker_lock` puis préflight `openclaw_runner` (version, empreinte, roster) |
| `observation_vision` | `/api/chat` via `local_vision._local_json` | `worker_lock`, `verify_model_lock` |
| `notion_semantic_review` | `/api/generate` | `worker_lock`, `verify_model_lock` |
| `lifecycle.collect_health(probe=True)` | `/api/generate` (« Réponds OK ») | `ops_cli health --probe` sous `maintenance_lock`, profil jeux refusé |
| `context_probe.probe_context` | `/api/generate` | `ops_cli context-probe --apply` sous `worker_lock` |
| `local_model_comparison` | `/api/chat` | Exécuté seulement dans le workflow `local-model-comparison.yml`, sur un runner CI et non sur le poste |

La transition doit **conserver** ces verrous. Si le verrou commun change de forme en T2, ces chemins doivent être adaptés dans le même lot, avec des tests de concurrence entre tour natif et vision, et entre tour natif et revue sémantique (T-06). Le provider Ollama du Gateway appelle aussi `11434` directement : c'est précisément le trajet R01.

### 3.3 Outils accessibles aux modèles et commandes réservées aux humains (CA-570-03)

| Catégorie | Qui l'invoque | Exemples (`CODE`) | Règle |
| --- | --- | --- | --- |
| Outils de modèle | Un agent, pendant un tour | Les 21 outils `clawfedora_*` du plugin (20 avant T3), exécutés par `clawfedora.agent_tools` (`clawfedora.session_projects` pour `clawfedora_project`) avec un rôle et un workspace fixés par le contexte | Lecture, analyse et proposition seulement. Aucun paramètre d'approbation. Aucune transition d'état sensible. |
| Commandes opérateur | Un humain authentifié | `project_cli` (`--human-approved` sur `practice`, `revise`, `transition`), routes `/api/approve`, `/api/chat/recover`, `/api/complete` de `dashboard.py`, `mentor`, `chat_approvals` | Jamais exposées telles quelles comme outil de modèle. |

Règles retenues pour T3 à T5 :
1. **Aucun** outil de modèle ne doit accepter `human_approved`, `approved`, `approval`, `confirm`, `apply`, un jeton d'approbation ou un équivalent. Il ne doit pas non plus relayer une commande qui en accepte un. Sur le SHA de base, aucun des 20 outils n'en accepte (`CODE`, schémas de `plugins/clawfedora-toolkit/index.mjs` et `agent_tools.py`). Un test de non-régression le garantit depuis T3 (`test_no_model_tool_accepts_an_approval`).
2. Une approbation provient d'un canal humain lié à la cible et à l'empreinte exactes, avec un défi (`chat_approvals`). Le texte d'un modèle affirmant une approbation n'a aucune valeur (T-16).
3. Une surface native réservée à l'opérateur (commande, action de plugin) doit vérifier côté serveur un scope humain. Elle doit aussi refuser une invocation issue d'un tour d'agent, y compris par `POST /tools/invoke`. Cet endpoint est toujours actif et accorde un accès opérateur complet avec le jeton du Gateway (`AMONT-DOC`, R18).
4. Le jeton du Gateway n'est jamais transmis aux outils (`agent_environment.py`, `CODE`) ; cette garantie est conservée.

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

Statuts : **K** conserver ; **R** remplacer la présentation par le natif ; **A** adapter sans perte de garantie ; **H** historique/compatibilité ; **?** preuve manquante. Aucun fichier n'est supprimé en G05-T0. Un retrait ultérieur (T6/T7) exige l'absence d'appelant, le transfert des gardes, la sauvegarde des données, un rollback éprouvé et le GO de Mathias. Une responsabilité dupliquée ne condamne pas un fichier entier.

| Composant (chemin, symbole) | Responsabilité et appelants | Données / privilèges / réseau | Tests existants | Capacité amont | Statut | Preuve attendue, lot, rollback |
| --- | --- | --- | --- | --- | --- | --- |
| `config/core/agents.yaml`, `agents/`, `agents/_skills/` | Sept rôles, compétences | Lecture seule | `test_openclaw_config.py`, `test_agents.py`, `test_tool_roles_parity.py` | Roster natif | K | Roster exact à chaque tour (T-02, T2) |
| `config/model_catalog.yaml`, `config/core/model_routing.yaml`, `model_identity.verify_model_lock` | Identité exacte des trois modèles ; appelé par `project_worker`, `lifecycle`, `observation_vision`, `notion_semantic_review` | `state/` modèle verrouillé | `test_runtime_maintenance_restore.py`, `test_daily_observations.py`, `test_local_only_contracts.py` | Aucun contrôle d'empreinte natif documenté | K/A | Vérification avant génération sur trajet natif (T-03, T2) |
| `config/runtime_versions.yaml`, verrous npm/Python, `version_lock.py` | Versions exactes | — | `test_openclaw_version_lock.py`, `test_config_versions.py`, `test_worker_runtime_versions.py` | `update.auto` désactivable ; outil `gateway` refusé | K | Aucune mise à jour depuis l'UI (T-01/T-09) |
| `openclaw_config.build_openclaw_patch`, `scripts/linux/03_configure_openclaw.sh` | Configuration générée : loopback, provider Ollama seul, `maxConcurrent: 1`, outils refusés, cron désactivé, `chatCompletions` conditionné | Écrit le patch de configuration | `test_openclaw_config.py`, CI `native-openclaw` | Schéma 2026.12.7 | A | Neutralisations Control UI (§2 point 3) fixées en T2b, acceptées par le schéma du candidat |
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
| `artifact_exchange`, `file_artifacts`, `chat_artifacts`, `chat_files` | Collecte bornée, empreintes | Workspace et projet | `test_file_artifacts.py`, `test_native_chat_downloads.py`, `test_native_attachments.py` | Téléversements (`uploads.enabled`, filtrés par le toolkit), téléchargement | K | Traversal/symlink refusés (T-13) |
| `document_*` (G03) | Studio documentaire, assemblage | Projet | Suites G03 | — | K | Non-régression (T-18, T5) |
| `research_*`, `web_access.py`, `knowledge.py` (G04) | Recherche, reçus, mode privé, FTS5 | `state/web-access`, SQLite | Suites G04, `test_knowledge.py` | `memory-core` désactivé ; recherche Web `parallel-free` | K | Mode privé respecté (T-11/T-17) |
| `plugins/clawfedora-toolkit/index.mjs` (21 outils `clawfedora_*`) | Outils par rôle via `execFile` de `clawfedora.agent_tools` | Environnement minimal, aucun shell | `test_tool_roles_parity.py`, `test_agents.py`, CI `native-openclaw` | API de plugins (outils, hooks, UI native expérimentale) | A | Support du hook d'admission et des outils projet (T2/T3) |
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
| Control UI servie par le Gateway (`gateway.controlUi.enabled`) | Servie | Activation **uniquement** sur profil isolé en T1 ; production inchangée jusqu'à T6. T1 : servie par défaut sur loopback, aucun hôte externe demandé par la page | T1/T6 |
| `chat.send` et historique WebSocket | `operator.write` ; `/config set` et `/config unset` exigent en plus `operator.admin` | Admission commune (R01) ou refus. **T2a** : refus mesuré sous verrou, admission mesurée sinon | T2 |
| `sessions.create` | `operator.sessions.write` pour sa propre session, y compris avec `projectId` ; `operator.write` pour `deviceFolder` ; `operator.admin` pour `execNode` et les sessions incognito. Message initial possible, `model` et `thinkingLevel` persistés, `worktree: true` | Tour initial soumis à l'admission ; modèle hors `modelPolicy` refusé ; `deviceFolder` et `execNode` hors usage | T2/T3 |
| `projectGitUrl` (paramètre de création) | `operator.write` ; clone ou réutilise un dépôt avec l'identité GitHub du Gateway | Refus tant que T5 n'a pas audité jetons et périmètre | T2/T5 |
| `sessions.send` | Envoie un message dans une session existante ; scope minimal non isolé. T1 : infère avec `operator.read` + `operator.write`, `before_agent_run` émis | Même admission que `chat.send`. **T2a** : couvert par le même hook, non rejoué séparément | T2 |
| RPC `agent` (et `openclaw agent` CLI) | `operator.write` pour un tour ordinaire, `operator.admin` pour `/new` et `/reset` | Trajet du worker aujourd'hui ; admission interne authentifiée (§3.2). **T2a** : ticket mesuré pour le worker, refus natif sous verrou | T2 |
| `sessions.patch` / `sessions.patchMany` | `operator.write` pour l'organisation et les surcharges par session `model`, `thinkingLevel`, `fastMode` ; `operator.admin` pour la fenêtre de contexte, les outils et les autres surcharges privilégiées | Choix de modèle borné par `modelPolicy` ; vérifier en T2 qu'aucune surcharge ne sort du catalogue. **T2a** : l'admission refuse tout tour dont le modèle n'est pas celui du rôle (test unitaire) ; la surcharge elle-même relève de T2b | T2 |
| `projects.list` | `operator.sessions.read` (noms) ; chemins et origines à `operator.write` | Lecture admise | T3 |
| `projects.add` | `operator.write` et indicateur `controlPlaneWrite` | Refus pour l'usage quotidien tant que son effet n'est pas éprouvé | T1/T2 |
| `projects.register`, `projects.remove`, `projects.rename` | `operator.admin` | Administration séparée uniquement | T2 |
| `projects.searchRemote` et clones GitHub publics | `operator.read` ; la recherche et le clonage de dépôts **publics** fonctionnent anonymement | Désactiver ou refuser : réseau sortant et code externe non fiable dans l'espace du Gateway | T2/T5 |
| Talk (`talk.session.create`, `talk.client.*`, `talk.mode`) | `operator.talk`, inclus dans `operator.write` ; `operator.admin` pour `brain: "direct-tools"` ; `operator.talk.secrets` pour la configuration avec secrets | Aucun provider vocal configuré ; vérifier qu'aucun tour agent n'est lancé hors admission | T2 |
| `POST /tools/invoke` (HTTP) | Toujours actif, accès opérateur complet avec le jeton du Gateway | Jeton hors de portée des outils et du navigateur ; commandes opérateur non invocables par cette voie (§3.3) | T2 |
| `sessions.groups.*` | Lecture ; `operator.write` pour créer ou modifier ; chemins hors workspace à `operator.admin` | Utilisable pour regrouper par identifiant projet canonique | T3 |
| Endpoint HTTP `chatCompletions` | Contrôlé par `native_stream.opted_in` | Le streaming natif suffit aux dialogues natifs (mesuré en T4b) ; gardé pour l'Atelier, fermé dès que OpenClaw est la seule interface (T6b), retiré avec lui | T6 |
| Favicons et aperçus de liens | Actifs (réseau sortant) | Désactiver. **T2b** : `automaticallyFetchFavicons: false` (garde vérifié dans le code livré, effet non observable hors ligne) | T1/T2 |
| Templates ClawHub | Actifs | Désactiver (création d'agents hors roster). **T2b** : `experimental.templates: false`, refus mesuré avec témoin | T1/T2 |
| UI native des plugins | Active, sans sandbox | Désactiver ; n'ouvrir que pour le plugin local revu si l'option C du §3.1 devient nécessaire. **T2b** : `experimental.customPlugins: false` (configuration) | T2 |
| Agents CLI | Actifs | Désactiver. **T2b** : `cliAgents.enabled: false` (configuration) | T2 |
| Terminal de l'opérateur (`gateway.terminal`) | Actif pour `operator.admin` ; PTY de l'hôte qui hérite de l'environnement du Gateway (constat T2b) | **T2b** : `terminal.enabled: false`, refus mesuré avec témoin | T2 |
| Appairage local silencieux (`gateway.nodes.pairing.autoApproveLocal`) | Actif | **T2b** : désactivé avec `sshVerify` ; un navigateur local reste en attente d'approbation (mesuré) | T2 |
| `update.run` | `operator.admin` ; mise à jour et redémarrage d'OpenClaw, sans option de désactivation (constat T2b) | Réservé à l'identité administrateur de l'option C ; refusé à l'identité quotidienne (mesuré) | T2 |
| Inférence du Gateway vers Ollama | Directe | **T2b (CA-573-01)** : porte d'inférence fermée par défaut (`127.0.0.1:11435`) ; génération relayée seulement pour le tour admis qui tient `worker.lock`, depuis la connexion de son propriétaire, une à la fois jusqu'à l'arrêt attesté (CA-573-04/05) ; registre publié sous bail puis décision vérifiée à nouveau avant tout envoi, récupération refusée tant que la porte tient le bail (CA-573-07/08) ; tour épinglé à l'acceptation de la connexion et exigé aux deux vérifications, registre retiré sur toute erreur avant le relais (CA-573-09/10) ; configuration qui contourne la porte refusée avant le démarrage, après et à chaque tour (CA-573-06) | T2 |
| Catalogue de modèles hébergé (`models.catalogRefresh`) | Actif au démarrage et toutes les 6 h | **T2b (CA-573-02)** : désactivé | T2 |
| Téléversements | Actifs | **T3** : `uploads.enabled: false`, refus mesuré (fichier et image) ; réception contrôlée seulement ([rapport](validation/G05_T3_PROJECTS_READ.md)). **T5b** ([rapport](validation/G05_T5B_PIECES_JOINTES.md), fusionné) : `true`, filtré par le toolkit ; `tools.media` coupé | T3, T5b |
| Cloud workers, `/new` vers le cloud, `sessions.dispatch` | Non annoncés sans `cloudWorkers` | Ne pas configurer ; tester l'absence | T2 |
| Partage public de transcription | Document anonyme en lecture | Vérifier qu'aucune publication n'est possible avec les scopes quotidiens | T2 |
| Clone GitHub et jeton de la Control UI | Repli sur `GH_TOKEN`/`GITHUB_TOKEN` | Aucun jeton GitHub dans l'environnement du Gateway ; tester | T2/T5 |
| Approbations, questions, Talk | Scopes dédiés | Conserver hors du scope quotidien sauf besoin démontré | T2/T4 |
| Automatisations (`operator.cron`) | Incluses dans `operator.write` | `cron.enabled: false` déjà configuré ; vérifier l'effet sur l'UI | T2 |

**Portée implicite de `operator.write`** (`AMONT-DOC`, `docs/gateway/operator-scopes.md`). Ce scope inclut :
- `operator.read`, `operator.talk`, `operator.cron` et `operator.sessions.*` ;
- l'invocation d'outils, le relais de commandes de nœud et les actions d'écriture du plan de contrôle à l'échelle du Gateway ;
- l'accès à **tous** les projets enregistrés.

La documentation précise que les restrictions de session ne font pas de ce scope une frontière par personne. Un appareil quotidien doté de `operator.write` dispose donc de bien plus que l'envoi de messages. T1/T2 doivent évaluer un rôle limité à `operator.sessions.read` et `operator.sessions.write`, plus les scopes strictement nécessaires, et comparer sa couverture des parcours U01–U12 à celle de `operator.write`. T1 : avec `operator.sessions.write` seul, `chat.send` est refusé (« Session-scoped access requires a verified user profile ») ; un tel rôle suppose des profils utilisateur, à étudier en T2.

## 6. Anomalies et imprécisions relevées dans les documents fournis

| N° | Constat | Nature | Traitement |
| --- | --- | --- | --- |
| AN-01 | Les deux documents confient G05-T0 à Mistral ; Mathias l'a confié à Claude | Attribution | Rapport rédigé par Claude ; contre-audit ChatGPT inchangé |
| AN-02 | « 11/11 jobs » sur `main` : exact pour le workflow CI, mais l'ensemble compte 17 contrôles réussis et 1 ignoré | Précision | Valeurs détaillées au §1 |
| AN-03 | `STATUS.md` présentait encore #567 en brouillon et ne consignait pas la fusion de #569 | Retard documentaire | Rapprochement ajouté sans effacer l'historique |
| AN-04 | D04 qualifie la gestion de projets de « capacité native documentée » : la documentation la limite aux checkouts Git et workspaces d'agents, enregistrés par un administrateur | Imprécision | §4 ; projets non Git restent métier |
| AN-05 | Le mandat cite `before_model_request` parmi les hooks à examiner : il est désactivé par défaut pour tous les plugins et exige `allowModelRequest`. Les hooks de conversation d'un plugin non fourni exigent `allowConversationAccess` | Prérequis non mentionné | Toute activation est un changement de permission, décidé en T2 |
| AN-06 | Le mandat traite la Control UI comme à activer ; la documentation amont indique qu'elle est servie par défaut par le Gateway. Son état effectif sur le poste n'est pas connu | Levée pour le profil isolé (T1 : UI servie par défaut, `templates` expérimentaux actifs) ; état sur le poste toujours inconnu | Inspection en lecture seule sur le poste, sans modification de production |
| AN-07 | Plusieurs défauts amont (favicons, Templates, UI de plugins, agents CLI, jeton GitHub) ne sont pas cités par le mandat | Lacune | Ajoutés au §5.1 et à R05–R07 |
| AN-08 | Liens vers une bibliothèque de fichiers externe dans la feuille de route | Source non vérifiable depuis le dépôt | Non reproduits dans le dépôt |
| AN-09 | T1 : un projet accepté par `projects.register` n'apparaît pas dans `projects.list` (30 s, puis `includeObserved`), reproduit sur la distribution candidate | Anomalie observée, cause non établie | Identifier la source de `projects.list` en amont ou obtenir une liste cohérente sur une version corrigée ; d'ici là, ne pas s'appuyer sur la liste native ([rapport T1](validation/G05_T1_NATIVE_SURFACES.md) §10) |
| AN-10 | T1 : OpenClaw signale Node 24.18.0 (épinglé, fourni par Fedora) sous le correctif de sécurité recommandé 24.22.1 | Avertissement amont, non évalué sur le poste | Décision de version réservée à Mathias, puis requalification ; aucune modification dans G05-T1 |

Les chemins cités au §6 du mandat (par exemple `src/clawfedora/web/discussions.*`, `config/core/knowledge_policy.yaml`, `scripts/linux/lib/runtime.sh`) existent tous au SHA de base.

## 7. Risques et mitigations

| ID | Gravité | Risque | Statut | Preuve | Impact | Lot | Réponse |
| --- | --- | --- | --- | --- | --- | --- | --- |
| R01 | P0 | `chat.send` (UI/TUI) déclenche une génération sans `worker.lock`, roster ni identité modèle | Confirmé en T1 par mesure, sur données synthétiques : 8 chemins infèrent avec `worker.lock` tenu (Control UI, `chat.send`, `sessions.create`, `sessions.send`, `openclaw agent`, `/v1/chat/completions`, `--local` Gateway arrêté). **Fermé par T2a sur le candidat** (profil jetable, inférence simulée) : CLI via Gateway, HTTP, `chat.send` et `--local` Gateway arrêté sont refusés sans requête modèle sous verrou | `CODE` (`native_admission`, hook du toolkit) | Double inférence, maintenance non protégée, modèle non vérifié | T1 (reproduction), T2a | Hook `before_agent_run` en échec fermé, exclusivité jusqu'à la fin attestée et tickets à correspondance exacte (T2a après CA-572). Restent bloquants pour la bascule : T2b (surfaces et rôle quotidien), Control UI rejouée et réception physique |
| R02 | P1 | Absence ou erreur du hook laisse passer le tour | **Confirmé en T2b** : toolkit désactivé, absent, en erreur, sans hook ou sans permission, le Gateway démarre et infère sans admission (mesuré, contrôle sans porte). **CA-573-01** : porte d'inférence fermée par défaut entre le Gateway et Ollama ; dans les 6 variantes de défaillance du toolkit, sur 5 surfaces (CLI, HTTP, `chat.send`, `sessions.create`, `sessions.send`), et porte arrêtée : 0 requête modèle (mesuré sur le candidat, données synthétiques). Garde de démarrage local, défense complémentaire. **CA-573-04/05/06** : porte liée au propriétaire du tour (requête étrangère et registre orphelin refusés), une génération amont à la fois, suivie jusqu'à son arrêt attesté même interrompue avant les en-têtes, routage exclusif par la porte vérifié avant le démarrage, après et à chaque tour (mesuré sur le candidat, données synthétiques). **CA-573-07/08** : admission atomique et récupération sous bail (essais déterministes en CI, scénario candidat). **Non fermé** : qualification physique sous systemd et déchargement réel d'Ollama ; un processus du même compte peut écrire un registre d'admission (modèle de menace T2a) ; un `config.patch` administrateur à chaud n'est arrêté qu'au tour suivant (inférence annexe possible jusqu'au redémarrage) ; une inférence annexe du même Gateway arrivant exactement entre deux générations d'un tour admis serait relayée dans ce tour (non observée, rattachement par contenu impossible) | `CODE` (`inference_gate`, `gateway_guard`) | Contournement | T2 | Porte (contrôle) + garde (signal précoce) ; réception sur le poste |
| R03 | P1 | Le scope quotidien inclut `operator.admin` (configuration, mises à jour, hooks natifs) | **Décision de Mathias : option C** (registre [D-G05-R03](REGISTRE_DECISIONS_ARCHITECTURE.md)). Mesuré en T2b : en mode jeton, un navigateur limité n'est pas durable ; `trusted-proxy` en boucle locale est falsifiable sans secret (bloquant) ; `trusted-proxy` avec un proxy isolé dans son propre espace de noms réseau est **conforme sur le candidat** (13 verdicts, Chromium réel : identité quotidienne sans `operator.admin` après rechargement et redémarrage, administrateur séparé, en-têtes falsifiés refusés). **Intégré en T6a**, désactivé par défaut : vrai Caddy, démontré sur le candidat avec des données synthétiques. Services systemd, pare-feu, SELinux et essai sur le poste : `NOT_RUN` | `SYNTH` (prototype, proxy de substitution) | Modification du roster ou des versions depuis l'UI | T2 | PR d'intégration après décision des composants |
| R04 | P1 | Activer les hooks de conversation est un changement de permission | Confirmé (prérequis documenté). **Décidé par Mathias le 21 décembre 2026** : accordé à `clawfedora-toolkit` seul | `AMONT-DOC` + `CODE` (`openclaw_config`) | Plugin lisant les conversations | T2a | Permission limitée au toolkit, testée ; le hook ne lit que l'empreinte du message, jamais transmise ni stockée en clair |
| R05 | P1 | Appels réseau sortants par défaut (favicons, aperçus, ClawHub) | **T2b** : favicons, aperçus et Templates désactivés. **CA-573-02** : garde sans RPC ni réseau ; `models.catalogRefresh.enabled: false` supprime `catalog.openclaw.ai` ; démarrage hors ligne fonctionnel ; témoin réseau du démarrage : seul `clawhub.ai` (flux public de plugins lu par le préchauffage amont de la Control UI, sans réglage) ; aucun hôte pendant le garde (mesuré). **Ouvert** pour ce flux amont | `SYNTH` (témoin `net_witness.cjs`) | Divulgation, réseau non nécessaire | T1/T2 | Décision sur le flux ClawHub résiduel (registre, « À décider ») |
| R06 | P1 | UI native de plugin non sandboxée, exécutée avec l'autorité de l'opérateur | Confirmé dans la documentation. **T2b** : `customPlugins: false` | `AMONT-DOC` | Escalade dans l'origine de la Control UI | T2 | `customPlugins: false` sauf besoin démontré et code revu |
| R07 | P1 | Jeton GitHub repris de l'environnement du Gateway | **Confirmé et plus large** (T5a) : sans jeton, le Gateway exécute `gh auth token` et prend la connexion personnelle. Reprise automatique **fermée** par `gateway.github` sur la boucle locale. **Risque résiduel ouvert** : la connexion personnelle volontaire « My GitHub », refusée à `quotidien` (R18), ni fermée ni qualifiée pour `admin` ; la fermeture intégrale n'est pas démontrée | `MESURÉ` candidat, `gh` simulé | Écriture GitHub hors approbation | T2/T5 | Environnement du Gateway sans jeton (`agent_environment`), test de sentinelle ([T5a](validation/G05_T5A_INTEGRATIONS.md)) |
| R08 | P1 | Confusion projet/session : identifiant choisi par le modèle | **Traité en T3**, démontré sur le candidat (données synthétiques) | `CODE` + `AMONT-DOC` | Mélange de projets | T3 | Identifiant canonique fixé côté outil ; tests deux projets/deux rôles (T-12) |
| R09 | P1 | Perte d'historique `state/atelier-chats` lors du retrait | **Traité en T4b et T6b**, sur données synthétiques : archive vérifiée dans une sauvegarde restaurée avant toute bascule | `CODE` | Perte de données | T4/T6 | Sauvegarde, export idempotent, archive en lecture seule (T-14/T-23) |
| R10 | P1 | Fin de tour incertaine (déconnexion, abort) traitée comme terminée | **Traité en T2a, T2b et T4b**, mesuré sur le candidat : fin attestée, sortie partielle signalée | `CODE` (garanti par G01 sur le trajet actuel seulement) | Libération prématurée, sortie partielle promue | T2/T4 | Libération du verrou à la fin attestée du tour, voir §3.2 et R16 (T-07). **T2a (CA-572)** : registre des tours en cours, retiré seulement par `agent_end` ; fin incertaine bloquante jusqu'à récupération, mesurée sur le candidat. Promotion des sorties inchangée (G01) |
| R11 | P2 | API de plugins et UI amont expérimentales, susceptibles de changer | Confirmé dans la documentation | `AMONT-DOC` | Dette de maintenance | T5/T7 | Version exacte figée ; tests natifs CI |
| R12 | P2 | Même UID : loopback n'isole pas d'un processus local hostile | Limite connue | [TRUST_BOUNDARIES](TRUST_BOUNDARIES.md) | Lecture locale | Hors G05 | Limite documentée ; décision dédiée si incompatible |
| R13 | P2 | Worktrees inapplicables aux projets non Git | Confirmé dans la documentation | `AMONT-DOC` | Attente utilisateur déçue | T3 | Documenter ; projets métier hors Worktrees |
| R14 | P3 | Ergonomie native différente de l'Atelier | Attendu | — | Habitudes | T5 | Non bloquant par décision (pas de parité) |
| R15 | P1 | Un hook qui reprend `worker.lock` bloque les tours du worker, déjà admis sous ce verrou | Prémisse démontrée en T1. **Levé par T2a** : les tours du worker et de la source SSE sont admis par ticket, et le verrou est tenu par le worker lui-même à l'arrivée de la requête modèle. Après CA-572, le ticket exige une correspondance exacte et sa propre surface : les requêtes natives proches, dont un `chat.send` portant la clé et le message exacts d'un ticket HTTP, ne le consomment pas (mesuré). Une relance exige le même contexte et la détention du verrou (tests) | `CODE` (`native_admission.issue_ticket`) | Worker inutilisable, ou contournement ad hoc dangereux | T2a | Ticket par tour lié au détenteur du verrou (§3.2) ; tests des deux catégories |
| R16 | P1 | Verrou conservé après expiration du hook ou absence de `agent_end` | Confirmé en T1. **Traité par T2a après CA-572** : acquisition non bloquante, helper tué au-delà de 10 s, libération à `agent_end` mesurée à environ 0,01 s. Sans `agent_end` (helper tué, Gateway planté), le registre du tour reste et bloque toute génération, la maintenance et le profil jeux jusqu'à la récupération, mesuré sur le candidat. Arrêt SIGTERM : `agent_end` observé | `CODE` (`native_admission`, hook du toolkit, `worker_lock`, `claw_lock_worker`) | Maintenance bloquée ou libération prématurée | T2a | Fin attestée seulement par l'`agent_end` corrélé au tour (CA-572-04). Récupération refusée tant que le Gateway propriétaire vit ou qu'Ollama a un modèle chargé (CA-572-06) ; archivage sans rejeu (procédure §3.2 et rapport T2a §7.1). Vrai `/api/ps` après une génération interrompue : `NOT_RUN` |
| R17 | P1 | Régression des verrous sur les chemins d'inférence directe vers Ollama (vision, revue sémantique, sondes) lors du changement du verrou commun | **Vérifié en T7** : chaque appel direct du produit prend le verrou commun, inventaire tenu par un test. Les comparaisons de modèles des workflows GitHub ne le prennent pas | `CODE` (§3.2) | Double inférence GPU | T2 | Adapter ces chemins dans le même lot ; tests de concurrence (T-06) |
| R18 | P1 | `operator.write` et `POST /tools/invoke` donnent une autorité étendue au Gateway | Table lue dans le candidat (116 méthodes `operator.write`, matrice classée au rapport T2b §5). Toute inférence hors tour admis est refusée par la porte, y compris `chat.predict` et `transcripts.summarize` (par construction, non mesuré méthode par méthode). **Traité pour l'identité quotidienne** ([rapport](validation/G05_R18_DROITS_QUOTIDIENS.md)) : elle n'a plus que les droits sur ses conversations ; 538 méthodes de la table et 34 annoncées en plus, appelées une par une. `admin`, le terminal et le worker gardent tout | `AMONT-DOC` + table `SYNTH` | Invocation d'outils ou d'actions hors parcours | T2/T3 | Matrice §5 ; refus ou mesure par famille avant l'usage quotidien |
| R19 | P1 | Un modèle fournit lui-même une approbation via un outil | Prévenu sur le SHA de base | `CODE` (aucun outil ne l'accepte) | Mutation non autorisée | T3–T5 | Règles du §3.3 ; test de non-régression des schémas d'outils (T-16) |
| R20 | P1 | Clones et recherche GitHub publics anonymes, `projectGitUrl` | Confirmé dans la documentation. `projects.searchRemote` est atteignable par l'identité quotidienne (`operator.write`). **Fermé** en T5a : `gateway.github` décide aussi de la recherche et des clones | `MESURÉ` candidat | Réseau sortant, code externe dans l'espace du Gateway | T2/T5 | Refus en T2 ; réévaluation en T5 (T-11/T-19) |
| R21 | P1 | `update.run` (administrateur) met à jour et redémarre OpenClaw, sans option de désactivation | Constaté en T2b. Refusé à l'identité quotidienne, en mode jeton comme derrière le proxy isolé (mesuré). Reste ouvert à l'identité administrateur, ce qui est voulu | `SYNTH` | Version hors verrou, installation modifiée | T2 | Identité administrateur volontaire et séparée (option C) ; procédure de mise à jour ClawFedora |

## 8. Plan de lots G05-T1..T7 et critères de réception

Les identifiants U01–U12 (parcours) et T-01..T-27 (cas de test) du mandat v1.1 sont conservés sans renumérotation. Chaque lot exige une PR dédiée, la CI verte sur le SHA exact, un contre-audit indépendant et la décision de Mathias. **Aucun lot ne démarre sans GO explicite.**

| Lot | Préconditions | Livrables | Réception (identifiants conservés) | Point d'arrêt humain |
| --- | --- | --- | --- | --- |
| T1 — Prototype isolé ([rapport](validation/G05_T1_NATIVE_SURFACES.md)) | GO T0 | Profil OpenClaw isolé (ports, état, configuration distincts), sans données ni comptes réels ; inventaire de la configuration effective ; reproduction ou réfutation de R01 | T-01, T-04, T-08, T-12 en préparation ; `CANDIDATE_SUPPORTED` ou `BLOCKED` par capacité | Décision sur R01/R04 |
| T2 — Admission et sécurité, en deux PR | GO T1 ; R04 et R03 décidés le 21 décembre 2026 | **T2a** ([rapport](validation/G05_T2A_NATIVE_ADMISSION.md)) : admission commune en échec fermé (R01, R15, R16). **T2b** : neutralisations du §5.1, rôle quotidien sans `operator.admin` (R03), matrice des surfaces | T-02..T-11, T-16 ; refus observés **sans effet**, plus témoin légitime. **T2b** ([rapport](validation/G05_T2B_NATIVE_SURFACES.md)) : neutralisations, porte d'inférence fermée par défaut, garde de démarrage local, démarrage hors ligne sans catalogue de modèles, matrice des scopes ; option C (R03) démontrée sur le candidat, intégration soumise à décision | Aucune route active non protégée (après T2b) ; intégration de l'option C |
| T3 — Projets en lecture ([rapport](validation/G05_T3_PROJECTS_READ.md)) | GO T2 | Outils de liste, état et reprise de projet ; rattachement session ↔ projet canonique | U02, U03 (consultation), U04, U07, U12 ; T-12, T-13, T-22, T-26 | Isolement sur fixtures |
| T4 — Dialogues et missions, en deux PR | GO T3, donné le 24 décembre 2026 | **T4a** ([rapport](validation/G05_T4A_MISSIONS.md)) : création, cadrage, mission, pause, reprise et livraison par commandes humaines. **T4b** ([rapport](validation/G05_T4B_DIALOGUES.md)) : dialogues, terminal, état de l'atelier, archive de l'historique | U01–U05, U11, U12 ; T-07, T-12..T-16, T-23 ; non-régression G01–G03 | Aucune mutation non autorisée |
| T5 — Intégrations métier, en deux PR (découpage proposé) | GO T4, donné le 24 décembre 2026 | **T5a** ([rapport](validation/G05_T5A_INTEGRATIONS.md)) : recherche dans le projet, documents et fichiers, capacités affichées, GitHub fermé dans le Gateway. **T5d** ([rapport](validation/G05_T5D_GITHUB_NOTION.md), fusionné, PR #586) : lecture, aperçu et écriture approuvée GitHub/Notion depuis une conversation native | T5a : U06, U07, U08, U10 ; T-10, T-11, T-17, T-18, T-20, T-21. T5d : U09 ; T-19 | Capacités physiques `NOT_RUN` affichées. T5d : jeton lu par un processus détaché, décidé le 26 décembre 2026 |
| T5b — Pièces jointes natives ([rapport](validation/G05_T5B_PIECES_JOINTES.md), fusionné, PR #584) | GO T4 ; décision de Mathias du 24 décembre 2026 | Fichiers, documents, captures et images joints depuis la Control UI : rattachement canonique au projet ; formats, tailles et empreintes validés ; isolation ; traitement local ; multimodal selon les capacités réelles des modèles ; contenu traité comme non fiable ; aucune écriture ni exécution non autorisée. `uploads.enabled` reste `false` jusqu'à cette qualification ; la PR T5b le passe à `true` | U03, U07 ; T-12, T-13, T-16, T-22 | Décision de réouverture |
| T5c — Compaction des conversations ([rapport](validation/G05_T5C_COMPACTION.md), fusionné, PR #585) | GO T4 ; décision de Mathias du 24 décembre 2026 | Qualification de `/compact` et de la compaction automatique : génération admise comme un tour borné, isolation du projet, historique intact en cas d'échec. Refus sûr conservé d'ici là | U04, U12 ; T-02..T-11, T-14, T-23 | Décision d'activation |
| T6 — Bascule candidate, en deux PR | GO T5 (T5a et T5d), T5b et T5c ; donné le 26 décembre 2026 | **T6a** ([rapport](validation/G05_T6A_RELAIS.md), fusionné, PR #587) : relais local de l'option C, désactivé par défaut et réversible. **T6b** ([rapport](validation/G05_T6B_BASCULE.md), fusionné, PR #588) : bascule réversible, retrait préparé de l'Atelier, archive d'historique | T6a : T-25 (volet relais). T6b : T-23, T-25, T-27 ; rollback éprouvé | Décision de Mathias ; physique séparé |
| T7 — Consolidation ([rapport](validation/G05_T7_CONSOLIDATION.md), PR #589) | GO T6 logiciel ; donné le 26 décembre 2026 | Guides, carnet C11/C12/E00 natif, rattachement des preuves | T-01..T-27 rattachés aux tests ; T-26 | `READY_FOR_NEXT_WORKSTREAM` logiciel |

T-24 (performance) et les volets physiques de T-03 et T-19..T-25 relèvent de la réception physique C11/C12. Le programme E00–E13 l'appelle **E00** : E00 reprend C11/C12, il ne vient pas après. Ces volets restent hors de G05, qui ne les réceptionne pas.

## 9. Liens avec le programme et arbitrages ouverts

- **Programme E00–E13.** Cette ADR est une décision d'interface. Elle ne réceptionne aucun chantier du [programme ClawFedora Excellence](PROGRAMME_CLAWFEDORA_EXCELLENCE.md). Avant E00, aucune capacité native n'est déclarée reçue ni mise en exploitation. G05-T2 alimente E12 ; G05-T3/T4 alimentent E04 ; G05-T5 alimente E02/E05.
- **D09 — Reprise de G04-8 : à arbitrer.** G04-8 reste suspendu. G05-T0 n'identifie aucune dépendance technique bloquante entre G04-8 et G05-T1/T2 : G04-8 concerne le domaine recherche, que la transition conserve (statut K). La reprise après G05-T7 reste une **recommandation**, non un ordre. Une reprise plus tôt est techniquement possible si elle ne touche ni l'admission ni les surfaces natives, sous réserve de la décision de Mathias.
- **D10 — Découpage G06–G10 : à confirmer.** Aucun lot G06–G10 n'est engagé ni réordonné par G05.
- **Questions à Mathias pour T1/T2 (réponses du 21 décembre 2026).**
  1. Appareil quotidien sans `operator.admin` et accès administrateur séparé : **accepté**. Puis, après la contre-expertise de la PR #573 : « Option C validée par Mathias : utilisation quotidienne de la Control UI native OpenClaw, avec authentification exclusivement locale et séparation effective des privilèges entre identité quotidienne et identité administrateur. » Démontrée sur le candidat en T2b. Intégration décidée le 26 décembre 2026 et réalisée en T6a ([registre](REGISTRE_DECISIONS_ARCHITECTURE.md)).
  2. `allowConversationAccess` limitée à `clawfedora-toolkit` : **accordée**. Réalisée en T2a.
  3. D09 : toujours à arbitrer.

## 10. Limites de cette étude

- Aucune exécution d'OpenClaw, du Gateway, de la Control UI ou de la TUI : les capacités natives sont `AMONT-DOC`.
- Le code source minifié du bundle `dist/` n'a pas été audité ligne à ligne. Seules sa présence, ses modules et la présence de noms de méthodes (par exemple `projects.add` dans `dist/projects-*.mjs`) ont été constatés.
- Le tag Git `v2026.12.7` du dépôt amont n'a pas été consulté : l'accès de cette session est limité au dépôt ClawFedora. La référence est l'artefact npm verrouillé. La correspondance entre ce tag et l'artefact est une `HYPOTHÈSE` à vérifier en T1 (annexe B).
- L'état effectif de la configuration sur le poste de Mathias est inconnu (`NOT_RUN`).
- La réception Fedora 45 / B580 / Wayland / SELinux est `NOT_RUN`. Le verdict du poste reste `NOT_END_TO_END_QUALIFIED`.

## Annexe A — Parcours U01–U12 et cas T-01..T-27

Ces critères reprennent le mandat de transition v1.1, qui n'est pas versionné dans le dépôt. Ils sont reproduits ici pour être traçables. Les identifiants sont inchangés. La colonne « Ancrage dans le dépôt » cite les tests qui protégeaient déjà la garantie sur le trajet de l'Atelier avant G05. Les preuves du trajet natif, cas par cas, avec leur niveau et ce qui manque, sont dans le [rapport G05-T7](validation/G05_T7_CONSOLIDATION.md).

### A.1 Parcours métier

| ID | Parcours | Critère attendu | Lot |
| --- | --- | --- | --- |
| U01 | Discussion sans projet avec un rôle | Créer un fil, poser une question, voir une réponse progressive si qualifiée, l'arrêter, retrouver le fil après rafraîchissement ou redémarrage | T4 |
| U02 | Changement de rôle | Sélection claire ; nouveau contexte lorsqu'il est exigé, sans mélange arbitraire d'historique ni modification du roster | T3/T4 |
| U03 | Créer un projet InfraOps | Nom, objectif, sources et besoin ; affichage du projet canonique ; accès aux pièces d'origine et demandes de clarification | T3 (consultation), T4 (création) |
| U04 | Reprendre un ancien projet | Liste, recherche, état, dernière activité, tâches, décisions, fichiers et continuité ; aucune reprise automatique d'une opération incertaine | T3/T4 |
| U05 | Préparer et exécuter une mission | Plan proposé, aperçu des tâches, validation humaine, progression réelle, interruption et reprise maîtrisées, résultat et preuves | T4 |
| U06 | Recherche approfondie | Questions, sous-questions, sources et dates, contradictions, limites, niveau de vérification ; respect du mode privé ou connecté | T5 |
| U07 | Travail documentaire | Gabarit, contributions, relecture, rendus et exports selon les capacités actuelles ; aperçu et téléchargement avec provenance | T3/T5 |
| U08 | Laboratoire DevOps | Changement dans un périmètre approuvé, validateurs isolés, correction, diff et rapport ; jamais de shell hôte libre | T5 |
| U09 | GitHub/Notion | Lecture contrôlée, aperçu ou diff, approbation de publication, écriture limitée et preuve ; pas d'écriture en recette synthétique | T5 |
| U10 | Interaction Fedora et applications | Observation puis action bornée ; cible, périmètre et consentement affichés ; Wayland respecté ; échec explicite si non pris en charge | T5 |
| U11 | Terminal | Mêmes rôles et règles ; démarrage, arrêt et reprise autorisés ; aucune commande ne contourne l'admission ni l'approbation | T4 |
| U12 | Diagnostic et résilience | État du Gateway, modèles, GPU, tâches, mode privé, événements ; redémarrage, sauvegarde et restauration sans ambiguïté | T3/T4 |

### A.2 Cas de test

| ID | Objet | Critère | Lot | Ancrage dans le dépôt (trajet de l'Atelier, avant G05) |
| --- | --- | --- | --- | --- |
| T-01 | Versions, bundle, schéma | Version épinglée et configuration effective inspectée ; profil isolé ; pas d'upgrade implicite | T1/T2 | `test_openclaw_version_lock.py`, `test_config_versions.py`, CI `native-openclaw` |
| T-02 | Roster et routage | Sept agents exacts, aucune sélection interdite ni fallback cloud | T2 | `test_openclaw_config.py`, `test_agents.py` |
| T-03 | Intégrité des modèles | Version ou empreinte divergente : refus avant génération ; preuve réelle en C12 (E00) | T2/E00 | `test_runtime_maintenance_restore.py`, `test_daily_observations.py` |
| T-04 | Entrées d'inférence | UI, TUI, CLI et worker admis par un contrôle commun ; autre route refusée | T2 | `test_openclaw_termination.py`, `test_chat_gateway.py` |
| T-05 | Hook absent, en erreur ou refus | Échec fermé ; aucune inférence ni écriture non autorisée | T2 | — (nouveau) |
| T-06 | Concurrence et maintenance | Deux clients, worker, sauvegarde, profil jeux, vision : une seule génération ; pas de double verrou ni de libération précoce | T2 | `test_maintenance_lock.py`, `test_project_queue.py` |
| T-07 | Sortie partielle | Flood, timeout, abort, déconnexion : qualification honnête ; sortie structurée incomplète rejetée | T2/T4 | `test_openclaw_termination.py`, `test_chat_termination.py` |
| T-08 | Authentification et scopes | Client non authentifié, mauvais scope, faux Origin, rejeu : refus sans effet | T2 | `test_operator_access.py` |
| T-09 | Administration et modèles | Update, configuration, provider, plugin, modèle, scheduler, permissions : refus ou surface non exposée | T2 | `test_openclaw_config.py` |
| T-10 | Secrets et données | Sentinelles jamais dans prompt, log, URL, historique, export, navigateur ou environnement du toolkit | T2/T5 | `test_agent_environment.py`, `test_trust_boundaries.py` |
| T-11 | Vie privée | Mode privé : réseau interdit ; connecté : opérations explicites ; aucune inférence distante | T2/T5 | `test_local_only_contracts.py` |
| T-12 | Séparation des rôles et projets | Deux projets, deux rôles, session libre, identifiant falsifié : aucun mélange | T3/T4 | `test_multi_project_selection.py` |
| T-13 | Fichiers et artefacts | Traversal, symlink, fichier spécial, taille, extension, empreinte ou projet divergent : refus sans écriture partielle | T3/T4 | `test_file_artifacts.py`, `test_native_chat_downloads.py` |
| T-14 | Historique | Redémarrage, migration interrompue, import répété, contenu adversarial : pas de perte, doublon ni approbation héritée | T4 | `test_native_chat_recovery.py`, `test_atelier_chat.py` |
| T-15 | Workflow | Clarification, plan, ordonnancement, revue, correction et clôture conformes au moteur | T4 | `test_project_engine.py`, `test_orchestration_acceptance.py` |
| T-16 | Approbations | Faux texte de modèle, jeton rejoué, cible modifiée, approbation retardée : refus, état conservé | T2/T4/T5 | `test_chat_approvals.py` |
| T-17 | Recherche G04 | Rejeu, budgets, source, URL, digest ou date invalides, contradictions : états exacts | T5 | Suites G04, `test_knowledge.py` |
| T-18 | Documents G03 | Brief, paquet, génération partielle, staging et concurrence : non-régression | T5 | Suites G03 |
| T-19 | GitHub/Notion | Prévisualisation, refus sans accord, approbation exacte, diff, reçu ; réel uniquement en réception | T5/E00 | `test_dashboard_github.py`, `test_dashboard_notion.py` |
| T-20 | DevOps | Workspace et validateurs isolés, aucun shell hôte libre | T5/E00 | `test_devops_sandbox.py`, `test_devops_lab.py` |
| T-21 | Bureau et navigateur | Consentement Wayland, cible exacte, observation ou action, refus non autorisé ; aucune action réelle en CI | T5/E00 | `test_desktop_portal.py`, `test_browser_rehearsal.py` |
| T-22 | Accessibilité et UX | Clavier, thèmes, tailles, contenu long, erreurs, reprise ; rien de masqué | T3–T5/E00 | `test_workbench_browser.py` (Atelier actuel) |
| T-23 | Résilience | Redémarrage, panne, rollback, sauvegarde et restauration sur fixtures | T4/T6/E00 | `test_backup_atomic_restore.py`, `test_storage.py` |
| T-24 | Performance et ressources | Comparaison contrôlée, pas d'OOM ni de fallback silencieux, VRAM et débit observés | E00 (C12) | — (physique) |
| T-25 | Installation et retrait | Dry-run, refus d'environnement inadapté, retour arrière sans suppression de données | T6–T7/E00 | `test_linux_scripts.py` |
| T-26 | Documentation et certitude | Pas de confusion entre code, CI, simulation, essai amont, qualification et poste réel | T0–T7 | `test_documentation.py`, `test_documentation_accuracy.py` |
| T-27 | Cible native exclusive | Control UI et TUI/CLI seules surfaces quotidiennes en cible ; pas de portail parallèle ; rollback de maintenance documenté | T6–T7 | — (nouveau) |

## Annexe B — Sources amont exactes

**Artefact.** `https://registry.npmjs.org/openclaw/-/openclaw-2026.12.7.tgz`
- SHA-512 : `d8f21e3785e811af71cc787e9a0d975f9e2ec5a2d4ce99db4b2b0378fab1542d428a9afe4f7fe545630d3659a54038d91212876c7b6b53b977341328e22e8255`, identique à `config/install_artifact_integrity.json` ;
- SHA-256 : `5fd2b33b080d8dcc62c8ea2ede3937becff02390e1e4eb8d2da33ae20d3c2cdc`.

Le `package.json` déclare la version `2026.12.7` et le dépôt `github.com/openclaw/openclaw`, sans `gitHead`. Le tag `v2026.12.7` n'a pas été consulté (§10).

Les chemins ci-dessous sont relatifs à `package/` dans l'archive. Les numéros de ligne sont ceux de cet artefact.

| Fichier | Lignes | Faits utilisés |
| --- | --- | --- |
| `docs/web/control-ui.md` | 12–19 | Control UI servie par le Gateway, `gateway.controlUi.enabled` |
| `docs/web/control-ui/sessions-and-sidebar.md` | 1019–1045, 1070 | Onglet Projects, `projects.register` (admin), clones et recherche GitHub publics anonymes |
| `docs/web/control-ui/security-model.md` | 43–66 | Scopes de connexion, frontière des transcriptions publiques |
| `docs/web/control-ui/settings.md` | 755–779 | UI native des plugins non sandboxée |
| `docs/gateway/config-gateway.md` | 63–77, 201–208 | Défauts `controlUi.*`, `cliAgents`, jeton GitHub |
| `docs/gateway/operator-scopes.md` | 30–45, 632–646, 1080–1090, 1138–1170, 1235–1243, 1257 | Scopes, grants de projets, portée de `operator.write`, `agent`, `sessions.create`, `projectGitUrl`, RPC `projects.*`, `/config` |
| `docs/gateway/protocol/rpc-session-control.md` | 111, 117, 123, 145, 299–313 | `sessions.create`, `sessions.send`, `sessions.patch`, accusés d'admission, `deviceFolder` |
| `docs/gateway/protocol/rpc-talk-config-and-agents.md` | 16–32 | Méthodes Talk et scopes |
| `docs/gateway/tools-invoke-http-api.md` | 8–35 | `POST /tools/invoke` toujours actif, accès opérateur complet |
| `docs/gateway/config-cloud-workers.md` | 17 | Cloud workers non annoncés sans `cloudWorkers` |
| `docs/plugins/hooks.md` | 118–160, 168–205 | Permissions des hooks, couverture de `before_agent_run` |
| `docs/plugins/hooks/reference.md` | 42, 89–101 | Délais par défaut et politique d'échec des hooks |
| `docs/cli/agent.md` | 11, 26 | `openclaw agent` exécuté par le Gateway ; `--local` et `agent exec` embarqués |
| `dist/projects-*.mjs` | — | Présence des noms de méthodes `projects.*` dont `projects.add` |

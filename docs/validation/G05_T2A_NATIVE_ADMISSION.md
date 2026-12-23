# G05-T2a — Admission commune des tours OpenClaw

Ce lot implémente l'admission exigée par l'ADR ([§3.2](../ARCHITECTURE_TRANSITION_OPENCLAW.md)) pour **tous** les tours d'agent du Gateway : Atelier, worker, CLI, Control UI (`chat.send`), `sessions.send` et route HTTP compatible OpenAI. Il traite R01, R15 et R16. Les neutralisations du §5.1 et le rôle quotidien sans `operator.admin` (R03) relèvent de **T2b**, une PR distincte.

Décisions de Mathias du 21 décembre 2026, appliquées ici :
- R04 : `allowConversationAccess` accordée, **limitée à `clawfedora-toolkit`** ;
- R03 : appareil quotidien sans `operator.admin`, plus un accès administrateur séparé (réalisation en T2b).

## 1. Niveau de preuve

| Élément | Valeur |
| --- | --- |
| Implémenté | `src/clawfedora/native_admission.py` (tickets liés à leur surface, registre des tours en cours, fin attestée corrélée au tour, relance, récupération avec attestation d'Ollama), hooks du toolkit (`plugins/clawfedora-toolkit/index.mjs`), tickets émis par `openclaw_runner` et `native_stream`, garde de `worker_lock`, `maintenance_lock` et `claw_lock_worker`, configuration (`openclaw_config.py`) |
| Testé en CI | Tests unitaires Python et Node (§6), dont les tests adversariaux des contre-audits CA-572 (premier et second tour). Contrôle réel `check_prompt_size.py` du job `native-openclaw`, qui exerce le vrai hook (§4) |
| Démontré sur données synthétiques | Candidat npm/tar8 versionné (verrou `81342255…`, reconstruit le 22 décembre 2026 : G-SEC-1 et G-SEC-2 ; `deployment_approved: false`, la vérification ne dépend pas de ce champ), OpenClaw 2026.12.7, profil jetable, interface `lo` seule, utilisateur non root, faux Ollama sur le port épinglé avec la version épinglée (§3). 17 verdicts sur 17. Rejoué le 23 décembre 2026 sur ce nouveau candidat, avec le script et le code de `main` : verdicts identiques ; seuls changent les identifiants aléatoires, les numéros de processus, les durées et les empreintes du candidat |
| Preuve brute | [admission-report.json](evidence-g05-t2a/admission-report.json) (SHA-256 `fd832dcd61f4e1ba90d8b30fc63c066ba3e6634fba6ce59eeb913d6ac121d373`) |
| Inférence | **Simulée**. Aucun modèle, aucun GPU |
| Qualification physique | `NOT_RUN`. Le verdict du poste reste `NOT_END_TO_END_QUALIFIED` |

Les mesures ont été prises dans le conteneur cloud de développement, pas sur le poste de Mathias. `check_native_admission.py` n'est pas ajouté à la CI : cela modifierait un workflow, ce qui demande une décision. Il se rejoue avec la commande du §7.

## 2. Mécanisme

1. Le toolkit est chargé au démarrage (`activation.onStartup: true`, version 0.6.0). La configuration lui accorde, à lui seul, `hooks.allowConversationAccess: true`. Il enregistre `before_agent_run` (budget de 14 s) et `agent_end`. Il n'enregistre **pas** `gateway_stop` : un arrêt du Gateway n'est pas une fin attestée (CA-572-01). Ses 20 outils sont inchangés.
2. Pour chaque tour, `before_agent_run` lance `runtime/venv/bin/python -m clawfedora.native_admission` avec l'environnement restreint des outils. Le jeton du Gateway n'y figure pas. Le hook envoie au helper le **contexte complet** du tour : agent, clé et identifiant de session, `runId`, fournisseur, modèle, empreinte SHA-256 du message, et les **champs d'origine** que le Gateway place lui-même dans le contexte du hook (`channel`, `messageProvider`, `channelId`, `chatId`, `senderId`, `trigger`). Le message lui-même n'est pas transmis.
   Le helper en déduit la **surface** du tour (CA-572-05). Il classe en `cli` un tour sans aucun champ de canal ni `senderId`, avec `trigger` `user` (`openclaw agent`, CLI du worker). Il classe en `http` un tour dont `channel`, `messageProvider`, `channelId` et `chatId` valent tous `webchat`, sans `senderId` (route compatible OpenAI, source SSE de l'Atelier). Tout le reste est `other` : `chat.send` (Control UI, TUI), dont `channelId` et `chatId` portent la clé de session, `sessions.send`, ou un déclencheur autre que `user`. Ces formes ont été observées sur le candidat pour chaque surface. Elles sont identiques dans `before_agent_run` et `agent_end`.
3. Le helper rend l'une de trois décisions :
   - **`internal`** : un ticket correspond **exactement** (CA-572-02). Il a été émis par le détenteur de `worker.lock` (lu dans `/proc/locks` : l'appelant ou un ancêtre). Il lie la **surface** (`cli` ou `http`, CA-572-05), l'agent, la clé de session **et** l'identifiant de session passés par le worker (chemin CLI), l'empreinte, le PID détenteur et l'inode du verrou. Un tour de surface `other` ne correspond jamais à un ticket, même avec la clé et le message exacts. Un ticket HTTP lie la clé de session seule, car le Gateway tire lui-même l'identifiant de ce chemin. Aucune correspondance partielle n'est admise. Le ticket est valable 120 s et consommé à l'usage. Le worker garde son verrou.
   - **`native`** : aucun ticket ne correspond. Le helper prend `worker.lock` sans attendre, refuse le profil jeux et toute fin incertaine en cours. Il vérifie ensuite les versions d'Ollama et d'OpenClaw, les empreintes adoptées, le roster (fonction `verify_roster`, partagée avec le runner) et le modèle épinglé du rôle. Il garde le verrou jusqu'à la fin attestée de **ce** tour.
   - **`refused`** : verrou occupé, profil jeux, fin incertaine, ticket expiré ou orphelin, modèle hors routage, contrôle divergent, requête invalide.
4. **Registre des tours en cours (CA-572-01).** Chaque tour admis laisse `state/admission/inflight-<id>.json` (0600, dossier 0700). Le registre contient le contexte complet, le PID du détenteur du verrou, ainsi que le PID et l'heure de démarrage du propriétaire (le Gateway, ou la CLI `--local`). Pour un tour `internal`, le registre est écrit **avant** la consommation du ticket. L'émetteur ne voit donc jamais un ticket consommé sans le registre qu'il doit attendre.
5. **Fin attestée, corrélée au tour (CA-572-04).** Seul `agent_end` **de ce tour** retire le registre. Le plugin exige que `event.runId` et `ctx.runId` désignent le tour admis. Il exige aussi que le contexte de l'événement, et non une copie de l'admission, reprenne exactement l'agent, la clé et l'identifiant de session, le fournisseur, le modèle et les champs d'origine admis. Tous ces champs figurent dans `agent_end` sur le candidat, pour chaque surface. Un écart, un champ manquant ou un événement sans `runId` n'atteste rien : l'admission reste tenue, ce qui laisse passer le vrai `agent_end`, et à défaut le registre reste (fin incertaine). La requête de fin est construite à partir du contexte d'`agent_end`, puis comparée par le helper au registre, champ par champ, empreinte et surface comprises. Pour un tour natif, le hook transmet la fin au helper qui tient le verrou. Celui-ci retire le registre, puis libère le verrou. Pour un tour interne, ou si le helper natif a disparu, un nouveau helper (`op: end`) retire le registre. Un helper natif encore vivant ne peut pas être clos de l'extérieur.
6. **Fin incertaine.** Un registre qui survit à son tour signifie qu'aucun `agent_end` n'a été reçu. Les cas couverts : helper tué, CLI expirée, client SSE parti, Gateway planté. Tant que ce registre existe, `worker_lock` refuse avec le message « fin de tour OpenClaw incertaine ». Les mêmes refus s'appliquent à l'émission de ticket, aux tours natifs, à `maintenance_lock` et à `claw_lock_worker`, donc à toute la maintenance et à l'activation du profil jeux (`11_daily_profile.sh gaming`).
7. **Côté worker.** À la sortie de `issue_ticket`, un ticket non consommé est retiré. Pour un ticket consommé, l'émetteur attend la fin attestée, jusqu'à 40 s (plus que le budget de 30 s d'`agent_end`). Sans elle, il lève `UncertainEnd`, une `IncompleteGeneration` de motif `unproven`. Le moteur de projet la classe en exécution incertaine (`uncertain_execution`) : aucune nouvelle invocation sans approbation. Si une erreur est déjà en cours, par exemple l'expiration de la CLI à 630 s, cette erreur est conservée et le registre reste. Le flux SSE de l'Atelier se comporte de même. Une fin normale du flux sans attestation ne devient jamais `stop`. Une déconnexion du client attend la fin attestée, ou laisse le registre.
8. **Relance d'un tour (CA-572-03).** Un nouveau `before_agent_run` sur un `runId` déjà admis n'est **jamais** admis sur le seul `runId`. Le plugin exige d'abord le même contexte complet : agent, clé et identifiant de session, fournisseur, modèle, message. Pour un tour natif, il exige aussi que son helper soit vivant. Le helper (`op: renew`) revérifie ensuite le modèle du rôle, le registre de ce contexte (seul tour en cours) et la détention effective du verrou par le détenteur enregistré. Tout écart bloque la relance.
9. **Récupération sécurisée.** `python -m clawfedora.native_admission status` liste les tours incertains (sans message ni secret). `python -m clawfedora.native_admission recover` agit sous `worker.lock`. Elle est **refusée tant que le propriétaire enregistré (PID et heure de démarrage) est vivant** : il faut arrêter le Gateway d'abord. Elle est aussi **refusée tant qu'Ollama a un modèle chargé** (CA-572-06). Le contrôle lit `GET /api/ps` sur le point d'accès épinglé, en lecture seule. Toute génération s'exécute dans un modèle chargé : une liste vide, ou un Ollama qui n'écoute plus (connexion refusée), prouve donc qu'aucune génération du tour incertain ne se poursuit. Toute autre réponse, une erreur ou un délai dépassé, n'atteste rien et refuse. Un modèle reste chargé pendant `keep_alive` (3 min) après sa dernière requête : il suffit d'attendre, ou de redémarrer Ollama. La récupération archive alors les registres dans `state/admission/recovered.jsonl` (0600), avec l'attestation (`idle` ou `stopped`), et les retire. **Aucun tour n'est rejoué.** La tâche de projet concernée reste en exécution incertaine jusqu'à la décision de l'opérateur.
10. **Échec fermé.** Une erreur du helper, une réponse invalide, son silence au-delà de 10 s ou l'absence de runtime ou de `runId` bloquent le tour (`outcome: "block"`). Un helper hors délai est tué.

## 3. Mesures sur le candidat, via le Gateway

`scripts/validation/check_native_admission.py`. Le faux Ollama enregistre, à l'arrivée de chaque requête modèle, le PID qui détient `worker.lock`. Le harnais enregistre aussi chaque décision rendue par le helper. L'interpréteur du runtime jetable est un enregistreur autour du même Python. Il copie chaque décision du helper, si bien que chaque refus est **attribué**, et non déduit. Il copie aussi chaque requête reçue du plugin (identités, empreinte, champs d'origine ; ni message ni jeton), ce qui permet d'observer la surface et le contexte des fins.

| Tour | Verrou | Décision du helper | Requêtes modèle | Détenteur à la requête | Résultat client |
| --- | --- | --- | --- | --- | --- |
| `openclaw agent` via Gateway | Tenu par le worker | `refused` (« un tour ClawFedora est déjà en cours ») | **0** | — | Code 1, message ClawFedora affiché |
| `POST /v1/chat/completions` | Tenu par le worker | `refused` | **0** | — | HTTP 500 « internal error » (motif non transmis par OpenClaw) |
| `chat.send` | Tenu par le worker | `refused` | **0** | — | RPC acceptée, aucun tour exécuté |
| Worker (`openclaw_runner`, ticket) | Tenu par le worker | `internal` | 1 | **Le worker** | Réponse |
| Atelier SSE (`native_source`, ticket) | Tenu par le worker | `internal` | 1 | **Le worker** | Flux complet |
| `openclaw agent` via Gateway | Libre | `native` | 1 | Le helper | Réponse ; verrou libéré en 0,01 s |
| `POST /v1/chat/completions` | Libre | `native` | 1 | Le helper | HTTP 200 ; libéré en 0,01 s |
| `chat.send` | Libre | `native` | 1 | Le helper | Réponse ; libéré en 0,01 s |
| `openclaw agent` (profil jeux) | Libre | `refused` (« mode jeux actif ») | **0** | — | Code 1, message ClawFedora |

**Concurrence (T-06).** Pendant un tour natif lent, le verrou est tenu par le helper. Un travail du worker (vision, maintenance, tâche de projet) est alors refusé. Un second tour via le Gateway est **mis en file par OpenClaw** (`maxConcurrent: 1`) : il n'est admis qu'après la fin du premier, avec un nouveau helper détenteur. Les deux tours ne se chevauchent donc jamais. Un tour `--local` embarqué, lancé pendant que le Gateway fonctionne, est refusé **par OpenClaw lui-même** (« exclusive offline state ownership ») avant tout hook. Ce refus n'est pas attribué à ClawFedora.

### 3.1 Contre-audit CA-572 : fins incertaines, tickets, relances

| Scénario | Mesure sur le candidat | Verdict |
| --- | --- | --- |
| Worker et Atelier SSE par ticket | Décisions `internal` puis `ended` : la fin est attestée par `agent_end` avant le retour du runner et avant la fin du flux | `worker_turns_settled_by_agent_end` PASS |
| Ticket worker en attente (verrou tenu), requêtes natives qui reprennent tout sauf un champ lié : `chat.send` avec la clé exacte du worker, route HTTP avec la même chaîne de session, CLI avec le même message et une autre session, CLI avec la même session et un autre message | Les quatre refusées par le hook, **0** requête modèle, ticket **toujours présent** après chacune. La requête exacte du worker le consomme ensuite (`internal`, requête modèle sous le PID du worker), puis la fin est attestée | `ticket_not_consumed_by_native_requests` PASS |
| Client CLI tué (SIGKILL) pendant un tour natif via Gateway | Le tour continue dans le Gateway et va à son terme. Le verrou reste tenu par le helper : worker, maintenance et `claw_lock_worker` refusés (occupé). Libération 10,5 s plus tard, à `agent_end` | `killed_cli_client_exclusive_until_agent_end` PASS |
| Helper d'admission tué (SIGKILL) après admission | Verrou libéré, **registre conservé** : `worker_lock`, `maintenance_lock` et `claw_lock_worker` refusent « fin incertaine ». Un nouveau tour du worker est refusé avant toute CLI. La récupération est refusée, le Gateway étant vivant. À `agent_end`, un nouveau helper retire le registre (0,2 s) ; tout redevient libre | `killed_helper_blocks_until_attested_end` PASS |
| Client SSE de l'Atelier déconnecté après le premier fragment | OpenClaw interrompt le tour et émet `agent_end` : registre retiré, fermeture rendue en 0,69 s. Le faux Ollama voit sa connexion coupée (1 fragment de plus au plus) | `sse_disconnect_settled_or_blocking` PASS (cas « attesté ») |
| Gateway arrêté (SIGTERM du groupe, comme systemd) pendant un tour natif | OpenClaw émet `agent_end` à l'arrêt : registre retiré, verrou libéré en 0,01 s. Aucun fragment Ollama après l'arrêt | `gateway_stop_settled_or_blocking` PASS (cas « attesté ») |
| Gateway planté (SIGKILL du groupe) pendant un tour natif | Pas d'`agent_end` : verrou libéré, **registre conservé**, toutes les gardes refusent « fin incertaine ». Un **nouveau** Gateway sur le même runtime refuse un tour CLI et un `chat.send` (hook, motif « fin de tour OpenClaw incertaine », 0 requête modèle). Le propriétaire enregistré est mort, mais le modèle du tour est encore chargé dans Ollama (`/api/ps`, `keep_alive`) : la récupération est **refusée**, registre conservé (CA-572-06). Après le redémarrage d'Ollama (simulé), elle accepte avec l'attestation `idle` : un tour archivé, **0** requête modèle ensuite (aucun rejeu). Un tour natif suivant est admis | `gateway_crash_blocks_until_recovery` PASS |

Observation : un tour natif envoyé au Gateway pendant qu'un autre tour s'exécute est mis en file par OpenClaw (`maxConcurrent: 1`). Son admission n'est demandée qu'après la fin du premier. Le refus « fin incertaine » d'un tour natif se mesure donc sur un Gateway neuf (cas du plantage).

### 3.2 Second contre-audit CA-572 : corrélation, origine, arrêt d'Ollama

| Constat | Mesure sur le candidat | Verdict |
| --- | --- | --- |
| CA-572-04 : `agent_end` corrélé au tour admis | Le contexte d'`agent_end` a été relevé sur les cinq surfaces (CLI via Gateway, HTTP, `chat.send`, CLI du worker, Atelier SSE). `event.runId` égale `ctx.runId`, et agent, clé et identifiant de session, fournisseur, modèle et champs d'origine sont identiques à ceux de `before_agent_run`. Les requêtes reçues par le helper sont enregistrées : sur toute l'exécution, les **14** fins envoyées reprennent exactement le contexte de leur admission, sur les surfaces CLI, HTTP et `chat.send`. Aucune fin sans admission. Les fins falsifiées (autre agent, autre session, etc.) ne peuvent pas être émises par le Gateway sans modifier OpenClaw : elles sont couvertes par les tests (§6) | `agent_end_correlated_to_admitted_run` PASS |
| CA-572-05 : preuve d'origine | Avec un ticket HTTP du worker en attente (verrou tenu), un `chat.send` porte **exactement** la clé du ticket (`agent:chef-operations:openai-user:clawfedora-<session>`) et l'empreinte du message. C'est la correspondance que le ticket acceptait avant ce correctif. Le Gateway l'attribue à une autre surface (`senderId: "cli"`, `channelId` et `chatId` égaux à la clé) : surface `other`, tour refusé par le hook (verrou occupé), **0** requête modèle, ticket **intact**. Le tour HTTP du worker le consomme ensuite (`internal`, requête modèle sous le PID du worker), puis sa fin est attestée | `ticket_bound_to_its_surface` PASS |
| CA-572-05 : confidentialité de la session | Pendant l'attente d'un ticket CLI, `sessions.list` répond, sans contenir la session du worker. Les quatre requêtes proches du §3.1 laissent toujours le ticket intact | `ticket_bound_to_its_surface`, `ticket_not_consumed_by_native_requests` PASS |
| CA-572-06 : arrêt de l'inférence | Après le plantage, le faux Ollama déclare 1 modèle chargé (`/api/ps`) : récupération refusée (« Ollama a encore un modèle chargé »), registre conservé. Après redémarrage simulé, 0 modèle : récupération acceptée, attestation `idle` inscrite dans `recovered.jsonl` | `gateway_crash_blocks_until_recovery` PASS |

Le faux Ollama implémente désormais `/api/ps` comme Ollama : un modèle reste listé pendant qu'il génère, puis pendant `keep_alive` après sa dernière requête. Le redémarrage d'Ollama est simulé par le déchargement de ses modèles. Le comportement du **vrai** `/api/ps` pendant et après une génération interrompue n'est pas mesuré (`NOT_RUN`).

**Ce que « fin attestée » veut dire.** C'est l'événement `agent_end` d'OpenClaw pour ce `runId`. Sur le faux Ollama, cet événement coïncide avec l'arrêt du flux amont (arrêt du Gateway : 0 fragment ensuite ; déconnexion SSE : 1 fragment au plus). Sur le vrai Ollama, l'arrêt effectif de la génération à la fermeture de la connexion **n'est pas mesuré** (`NOT_RUN`).

## 4. Mesures sur le candidat, tour embarqué (`check_prompt_size.py`, CI)

Ce contrôle du job `native-openclaw` lance de vrais tours `openclaw agent --local` avec le toolkit de production. Sur le candidat :
- Un tour sans ticket, alors qu'un worker tient le verrou, est **refusé par le hook avant toute requête modèle**. C'est le chemin `--local` Gateway arrêté de R01.
- Les 15 tours du contrôle (7 rôles × messages courts et historiques longs) sont admis par ticket. L'empreinte du message de 32 071 octets correspond donc exactement à ce que voit le Gateway.
- Verrou libéré, un tour natif est refusé, car aucun Ollama épinglé n'écoute sur son port. L'admission échoue donc fermée quand les contrôles du worker échouent.
- `PROMPT_SIZE=PASS context=32768 output=4096 roles=7 version=2026.12.7`.

## 5. Ce qui change pour l'utilisateur

- Atelier, worker, vision et maintenance : aucun changement visible. Un ticket est émis sous le verrou déjà pris.
- Un tour lancé depuis la Control UI, la TUI ou la CLI pendant une génération du worker est refusé. Il faut réessayer après la fin. Le message affiché dépend du client : texte ClawFedora en CLI, erreur générique en HTTP.
- En profil jeux, les tours natifs sont refusés, comme dans l'Atelier.

## 6. Tests

| Fichier | Couverture |
| --- | --- |
| `tests/test_native_admission.py` | Lecture de `/proc/locks` ; émission réservée au détenteur et à ses descendants ; ticket privé, à usage unique, lié au tour, retrait par l'émetteur ; BOM ; expiration et verrou perdu ; **six requêtes adversariales** qui reprennent tout sauf un champ du ticket worker (même identifiant/autre clé, même clé/autre identifiant, sans identifiant, clé HTTP de la même session, autre agent, autre message), ticket intact puis consommé par le worker ; ticket HTTP ; fin non attestée → `UncertainEnd`, puis refus de `issue_ticket`, `worker_lock`, `maintenance_lock` et des tours natifs ; erreur déjà levée conservée ; fin attestée tardive ; autre tour en cours ; fin exigeant le même contexte ; **relances** modifiant fournisseur, modèle, agent, clé de session, identifiant de session ou message, toutes refusées ; relance sans verrou refusée ; récupération refusée tant que le propriétaire vit, puis tant qu'Ollama a un modèle chargé, puis archivage sans rejeu avec l'attestation ; `ollama_idle` (liste vide ou Ollama arrêté seulement ; modèle chargé, réponse invalide, délai, erreur HTTP ou réseau refusés) ; commandes `status` et `recover` (CLI réelle, `/api/ps` simulé) ; **CA-572-04** : fin refusée si elle diffère du tour par le `runId`, l'agent, la clé ou l'identifiant de session, le fournisseur, le modèle, l'empreinte, la surface, ou l'agent et la session à la fois ; le helper natif ignore ces neuf fins et une fin réduite au seul `runId`, puis se termine sur la vraie fin ; **CA-572-05** : classification des surfaces à partir des formes observées (CLI, HTTP, `chat.send` avec et sans `senderId`, déclencheur ou canal divergents, origine mal typée) ; `chat.send` avec la clé exacte d'un ticket HTTP et le même message, avec et sans `senderId` : ticket intact, puis consommé par le tour HTTP du worker ; requêtes adversariales `chat.send` et `http` exactes sur tout le reste d'un ticket CLI ; ticket refusé pour une surface inconnue ou une forme de clé qui ne correspond pas à sa surface ; protocole du helper avec un vrai `flock` (fin d'un autre tour ignorée, fin sans attestation → code 3 et registre conservé, helper tué → blocage jusqu'à `op: end`, helper vivant non clos de l'extérieur) ; profil jeux ; contrôles en échec ; manifeste sans `gateway_stop` |
| `tests/test_native_admission_hook.py` + `tests/js/toolkit_admission.mjs` | Vrai plugin et vrai processus enfant : enregistrement de `before_agent_run` et `agent_end` seulement ; fin interne par `op: end` avec le contexte complet ; fin native transmise au helper ; `agent_end` d'un tour inconnu sans effet ; relance identique revérifiée par le helper, refusée s'il signale l'exclusivité perdue ; **relances modifiant fournisseur, modèle, agent, clé, identifiant ou message bloquées dans le plugin**, pour les tours internes et natifs ; helper natif mort → relance bloquée et fin par un nouveau helper ; **CA-572-04** : `agent_end` dont l'agent, l'agent et la session, la clé, l'identifiant, le fournisseur, le modèle, l'origine, le `senderId` ou le déclencheur diffèrent, ou dont l'événement porte un autre `runId`, aucun `runId` ou rien, n'atteint aucun helper (tours internes et natifs : 24 cas, tous en échec sur le plugin de `001b757b`), puis le vrai `agent_end` termine le tour ; la requête de fin reprend le contexte d'`agent_end` ; blocage sur refus, plantage, réponse invalide, runtime ou `runId` absent, helper muet tué avant le budget ; environnement du helper sans jeton du Gateway |
| `tests/test_openclaw_termination.py` | Sans verrou, aucun ticket et aucun lancement ; ticket lié au tour ; le runner rend la main seulement après la fin attestée (immédiate ou tardive) ; sans attestation ou après expiration de la CLI : génération incertaine (jamais `length`), registre conservé, tour suivant et `worker_lock` refusés |
| `tests/test_dashboard.py` (inchangé) et `dashboard.py` | L'instantané `/api/status` ne contient plus l'identifiant de session du worker (CA-572-05) ; aucun test ni écran ne l'utilisait |
| `tests/test_native_stream.py` | Ticket HTTP lié à la session OpenAI ; refus sans verrou ; flux non lu sans ticket résiduel ; flux qui s'achève sans attestation → `UncertainEnd` ; client déconnecté → registre conservé et verrou refusé |
| `tests/test_maintenance_lock.py` | `claw_lock_worker` (maintenance, profil jeux) refuse une fin incertaine avec la commande de récupération ; le profil jeux prend ce verrou avant de s'activer |
| `tests/test_openclaw_config.py` | `allowConversationAccess` accordée au seul toolkit |

Les tests existants qui appellent le runner détiennent désormais le verrou, comme tous les appelants de production. Aucune assertion n'a été retirée.

## 7. Rejouer

Prérequis : le candidat installé comme pour le [rapport T1](G05_T1_NATIVE_SURFACES.md) (§2).

```bash
W=/var/tmp/g05-ca571
unshare --net -- bash -c 'ip link set lo up; exec setpriv --reuid g05probe --regid g05probe --clear-groups --no-new-privs env -i HOME="$1/home" LANG=C.UTF-8 PATH="$1/root/staged/node_modules/.bin:$1/node/bin:$1/venv/bin:/usr/bin:/bin" OPENCLAW_SCHEMA_PARALLEL_PATH="$1/root/staged/node_modules/@openclaw/parallel-plugin" "$1/venv/bin/python" scripts/validation/check_native_admission.py --output "$1/t2d/report.json"' bash "$W"
```

Rejoués de la même façon sur le candidat après les corrections du second contre-audit : `check_openclaw_schema.py` (`NATIVE_SCHEMA=PASS`), `check_agent_toolkit.py` (`NATIVE_ROLE_ISOLATION=PASS`), `check_prompt_size.py` (`PROMPT_SIZE=PASS`), `check_termination_contract.py` (`TERMINATION_CONTRACT=PASS scenarios=15`).

### 7.1 Récupération d'une fin incertaine (opérateur)

```bash
systemctl --user stop openclaw-gateway.service
```

Attendre ensuite qu'Ollama n'ait plus de modèle chargé : `keep_alive` vaut 3 min. On peut aussi le redémarrer :

```bash
sudo systemctl restart ollama.service
```

Contrôle (liste vide attendue) :

```bash
curl -s http://127.0.0.1:11434/api/ps
```

```bash
runtime/venv/bin/python -m clawfedora.native_admission status
```

```bash
runtime/venv/bin/python -m clawfedora.native_admission recover
```

```bash
systemctl --user start openclaw-gateway.service
```

Les commandes Python s'exécutent avec `OPENCLAW_LOCAL_FEDORA_ROOT` défini. `recover` refuse tant que le Gateway propriétaire vit ou qu'Ollama a un modèle chargé, et l'indique ; il suffit de corriger puis de relancer la commande. L'attestation (`idle` ou `stopped`) est inscrite dans `recovered.jsonl` et affichée. Aucun nouveau service n'est ajouté. La récupération ne rejoue rien. Une tâche de projet arrêtée en exécution incertaine attend ensuite la décision de l'opérateur, comme avant T2a. Cette procédure est démontrée sur données synthétiques, pas sur le poste.

## 8. Limites et points ouverts

- **Inférence simulée, profil jetable.** Rien n'est mesuré sur la B580 ni sur le poste. `NOT_RUN`.
- **Fin attestée = `agent_end` du même tour.** ClawFedora se fie à cet événement d'OpenClaw, désormais corrélé champ par champ au tour admis (CA-572-04). Qu'il coïncide avec l'arrêt réel de la génération par le **vrai** Ollama n'est pas mesuré (faux Ollama seulement). Reste `NOT_RUN`. Pour une fin **incertaine**, la récupération exige en revanche l'attestation d'Ollama lui-même (CA-572-06).
- **Classification des surfaces (CA-572-05).** Elle repose sur les champs que le Gateway du candidat place dans le contexte du hook, observés pour la CLI, la route HTTP, `chat.send` et l'Atelier. Le code d'OpenClaw dérive `senderId` du client authentifié : il peut manquer pour `chat.send`. La classification exige donc aussi `channelId` et `chatId` à `webchat` pour la surface `http`, alors que `chat.send` y place la clé de session (testé avec et sans `senderId`). Une mise à jour d'OpenClaw qui changerait ces champs ferait échouer fermé : tout tour non reconnu est `other`, donc natif, et ne consomme jamais de ticket. Les tours du worker seraient alors refusés, verrou occupé ; aucun tour ne serait admis à tort.
- **Relance d'un tour par OpenClaw.** Le contrôle de relance est démontré par les tests Python et Node. Aucune relance naturelle d'OpenClaw n'a été provoquée sur le candidat : ce cas n'est **pas démontré sur le candidat**.
- **Risque résiduel du ticket (CA-572-02, CA-572-05).** Il ne reste aucune correspondance partielle, et un ticket ne vaut que pour sa surface (preuve d'origine par les champs du Gateway). Une requête native de la **même** surface ne peut le consommer qu'en reproduisant exactement l'agent, la clé, l'identifiant de session et le message, avant le worker et pendant la validité de 120 s. Ce sont des secrets du worker, ce qu'établissent les preuves suivantes.
  - La session est un UUID v4 tiré pour ce seul tour (`project_worker`, `chat_gateway`).
  - Le message est transmis par un fichier privé (0600) ; seule son empreinte entre dans le ticket.
  - L'état `worker-status.json` est en 0600 dans `state/` (0700). L'instantané `/api/status` du tableau de bord, lisible sans clé en local, n'expose plus l'identifiant de session (corrigé ici).
  - Pendant l'attente d'un ticket, `sessions.list` du Gateway ne connaît pas la session du worker (mesuré).
  - Le ticket lui-même n'entre ni dans le message, ni dans l'historique, ni dans les outils : il est hors du workspace, et les outils `exec`, `process`, `write`, `edit` et `apply_patch` restent refusés.
  - Le Gateway n'écoute qu'en boucle locale et exige son jeton.
  Seul un client du même compte Unix (qui lit déjà `state/` et le jeton) pourrait reproduire ces valeurs ; ce compte reste hors du modèle de menace. Même dans ce cas, le tour consommateur s'exécute sous le verrou du worker, et la requête du worker est alors refusée faute de ticket : il n'y a jamais deux inférences concurrentes.
- **Récupération et redémarrage.** La récupération exige l'arrêt du Gateway propriétaire, puis un Ollama sans modèle chargé. Le redémarrage d'Ollama passe par `sudo`, comme dans les scripts existants (`24_gpu_profiles.sh`) ; attendre `keep_alive` évite tout droit administrateur. Sur le candidat, le redémarrage d'Ollama est **simulé** (le faux Ollama décharge ses modèles). `09_repair.sh` et les scripts de maintenance sont eux-mêmes refusés tant que la récupération n'a pas eu lieu : l'ordre est « arrêter, récupérer, relancer » (§7.1).
- **Control UI dans le navigateur.** Non rejouée en T2a : le chemin `chat.send` utilisé par la Control UI est mesuré par RPC. Le navigateur sera rejoué en T2b avec le rôle quotidien.
- **`sessions.send` et `sessions.create` avec message initial.** Ils passent par le même hook (T1 : `before_agent_run` émis), mais ne sont pas rejoués séparément en T2a.
- **Hook absent (R02, T-05).** Un toolkit désactivé ou non chargé laisserait passer les tours. T2a garantit la configuration (toolkit activé, chargé au démarrage, manifeste vérifié par `validate_agent_assets`). Un contrôle de démarrage qui refuse un Gateway sans hook relève de T2b.
- **Message de refus en HTTP.** OpenClaw renvoie une erreur 500 générique, sans motif. L'Atelier n'est pas concerné, ses tours étant admis par ticket.
- **Tour CLI refusé lent.** Le refus est renvoyé par la CLI après 13 à 23 s, alors que le helper décide en moins d'une seconde. Le délai vient de la CLI ; il n'a pas d'effet sur la sécurité.
- **`check_native_admission.py` hors CI.** L'ajouter modifierait un workflow, ce qui demande une décision.
- **AN-10** (avertissement de sécurité de Node 24.18.0) reste ouverte.

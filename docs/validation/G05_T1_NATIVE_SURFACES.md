# G05-T1 — Prototype isolé des surfaces natives d'OpenClaw

Ce lot observe le candidat exact **OpenClaw 2026.12.7 (`717efdc`)**, issu de la distribution npm/tar8 approuvée par le dépôt, dans un profil jetable. Il ne qualifie pas le poste Fedora et ne modifie pas le runtime quotidien. Il n'implémente pas l'admission G05-T2. L'étude et l'ADR de référence sont dans [ARCHITECTURE_TRANSITION_OPENCLAW](../ARCHITECTURE_TRANSITION_OPENCLAW.md).

Cette version remplace le premier rapport de la PR #571. Celui-ci reposait sur le verrou historique quarantiné `config/npm-runtime`. Le contre-audit CA-571 l'a écarté. Tous les constats ci-dessous proviennent d'une nouvelle exécution complète sur la distribution candidate.

**Réexécution du 22 décembre 2026 (G-SEC-1).** Le candidat a été reconstruit : override `parse5` 8.1.1, npm 12.2.3 dérivé sans `promzard` ([revue](../audits/2026-12-22/NPM_CANDIDATE.md)). La sonde a été rejouée en entier sur ce nouveau candidat, avec le même code et le même profil. Les 16 verdicts, les mesures d'isolation, le nettoyage et les attestations sont identiques à l'exécution précédente (verrou `ab3897bc…`). Seuls changent les empreintes du candidat et le nombre de fragments émis avant `chat.abort`, qui dépend du minutage (§8).

**Réexécution du 22 décembre 2026 au soir (G-SEC-2).** Le candidat a de nouveau été reconstruit : override `htmlparser2` 12.0.0, qui retire `domutils` 3.2.2 ([revue](../audits/2026-12-22/NPM_CANDIDATE.md#g-sec-2--domutils-322-le-même-jour)). La sonde a été rejouée en entier, avec le même code et le même profil. Par rapport à l'exécution G-SEC-1 (verrou `2aa9e035…`), la preuve ne diffère que sur cinq valeurs : les deux empreintes du verrou, le nombre d'interrogations `projects.list` réalisées en 30 s (9 au lieu de 8, toutes répondues) et le nombre de fragments émis avant `chat.abort` (11 au lieu de 8). Ces deux nombres dépendent du minutage. Les 16 verdicts sont identiques.

## 1. Niveau de preuve

| Élément | Valeur |
| --- | --- |
| Distribution | Candidat npm/tar8 versionné (`config/npm-tar8-candidate/policy.json`), reconstruit le 22 décembre 2026. `deployment_approved` vaut `false` jusqu'à la réapprobation par Mathias d'une release construite depuis ce verrou ; la sonde ne dépend pas de ce champ (§2) |
| Node | 24.18.0, archive officielle vérifiée. OpenClaw affiche un avertissement de sécurité (AN-10, §10) |
| Profil | Répertoires `HOME`, `XDG_*`, `TMPDIR` et état OpenClaw propres à l'exécution, en mode 700. Gateway sur `127.0.0.1` et port libre, jeton aléatoire, configuration générée par le dépôt (`build_openclaw_patch`) |
| Réseau | Espace de noms réseau neuf, **interface `lo` seule**. Utilisateur jetable non root |
| Inférence | **Simulée** : faux Ollama sur `127.0.0.1:11434`. Il mesure l'état de `worker.lock` à l'arrivée de chaque requête. Aucun modèle réel |
| Données | Synthétiques uniquement : nonces, dépôts Git créés pour l'essai, aucun compte ni secret réel |
| Plugin d'observation | `g05-probe`, plugin expérimental chargé uniquement dans ce profil jetable. `allowConversationAccess` est accordée **à ce seul plugin** et dans ce seul profil. Elle n'est accordée à aucun plugin de production ; son activation en production reste soumise à la décision explicite de Mathias (R04 de l'ADR) |
| Navigateur | Chromium par Playwright, préinstallés dans le conteneur. Aucune installation sur le poste physique |
| Preuve brute | [probe-report.json](evidence-g05-t1/probe-report.json), anonymisé par la sonde (SHA-256 `8c3ff684946ba20a40c41fbd43ae10cbab008c6c385c5690acb0e7661046edaa`) |
| Qualification physique | `NOT_RUN` |

Chaque constat est une **observation de ce binaire dans ce profil**. Ce n'est ni une mesure sur la B580 ni une réception du poste. Le rapport a été produit dans le conteneur cloud de développement, pas sur le poste de Mathias. La sonde n'est pas exécutée par la CI (§12).

## 2. Distribution exacte (CA-571-01)

Le prototype réutilise les étapes du job CI `native-openclaw`, dans le même ordre :

1. `prepare_npm_tar8_delivery.py verify` ;
2. `18_npm_closure.sh --verify-candidate`, avec un audit npm frais ;
3. `seed_npm_tar8_cache.cjs` ;
4. `stage_npm_tar8_candidate.sh`, sans réseau (`unshare --net`) ;
5. exécution sous `unshare --net`, `lo` seule, `setpriv` non root, `env -i`.

Les quatre premières étapes ont rendu `PASS` (`CANDIDATE_VERIFICATION`, `NPM_CLOSURE_RESULT`, `CANDIDATE_STAGE`).

| Empreinte | Valeur observée | Référence |
| --- | --- | --- |
| `package-lock.json` (SHA-256) | `8134225517944a9156beefeaf0f52164cae616eb57d16f4f796a8a7991417860` | `policy.candidate.lock_sha256` : identique ; lu aussi par la sonde dans l'arbre installé |
| npm embarqué 12.2.3 (`npm-12.2.3.tgz`, SHA-256) | `4a421a37329925dd590b6513bafa45a60b9a625644d2c264f14a39a2c58b319d` | Intégrité `sha512-30aYRcJo…SRlyicpg==` = `policy.candidate.archive_integrity` |
| `openclaw` 2026.12.7 | `sha512-2PIeN4XoEa9xzHh+mg2XX54uxaLUzpnbSysDePqxVC1Cipr+T3/lRWMNNlmlQDjZEhKHbHtrU7l3NBMo4i6CVQ==` | Verrou candidat |
| `@openclaw/parallel-plugin` 2026.12.7 | `sha512-NaGM32uP4ikV5mVMsJTiIY20tONGaJrmHufa4KDd7o7jgXreFlvrZw/IIfvfiKQxAT3V/XryD+dnC8BPz+SO7Q==` | Verrou candidat |
| Arbre installé (`staged-tree.json`, SHA-256) | `6df40bfd32deca8678393dcbd94d492e96a8c98f707a05b300164bd18c7c75ea` | Produit par `stage_npm_tar8_candidate.sh` |
| Livraison vérifiée | 143 paquets d'archive, 560 entrées verrouillées | `delivery-verification.json` |

La sonde refuse de démarrer si le verrou installé n'est pas celui de la politique. `candidate_identity` distingue `npm-tar8-candidate`, `legacy-quarantined` et `unapproved`. Un test couvre ce refus.

`delivery-verification.json` porte toujours `"deployment_approved": false`. Ce champ est écrit en dur par l'étape de vérification, qui n'approuve rien elle-même. L'approbation provient de la politique.

**Écart de provenance.** En CI, le job télécharge l'artefact `npm-tar8-candidate-<sha>` du dernier rebuild réussi sur `main`. Le candidat du 22 décembre n'a pas encore été reconstruit sur `main`, et le stockage des artefacts GitHub est refusé par le proxy réseau de cette session. La livraison (trois fichiers) provient donc d'une exécution locale des étapes du workflow *npm Tar8 Distribution Rebuild* : `prepare_npm_tar8_delivery.py export`, puis `verify`. Ses verrou et manifeste sont identiques octet pour octet à `config/npm-tar8-candidate`, et l'archive npm a l'intégrité épinglée par la politique. Les quatre vérifications ci-dessus ont été rejouées sur cette livraison. L'identité des paquets est donc établie ; seule la provenance (reconstruction locale plutôt qu'artefact de run) diffère de la CI.

### Reproduction

En root, dans un conteneur jetable. `$W` désigne un répertoire de travail privé, et `g05probe` un utilisateur sans privilège créé pour l'essai.

```bash
python -I scripts/validation/prepare_npm_tar8_delivery.py verify --source "$W/delivery" --destination "$W/root/reviewed" --evidence "$W/root/evidence"
```

```bash
bash scripts/linux/18_npm_closure.sh --verify-candidate "$W/delivery"
```

```bash
env -i HOME="$W/root/home" PATH="$W/node/bin:/usr/bin:/bin" node scripts/validation/seed_npm_tar8_cache.cjs "$W/delivery/package-lock.json" "$W/root/home/cache/_cacache" "$W/root/reviewed/node_modules/cacache"
```

```bash
unshare --net --setuid "$(id -u g05probe)" --setgid "$(id -g g05probe)" -- env -i HOME="$W/root/home" PATH="$W/node/bin:/usr/bin:/bin" bash scripts/validation/stage_npm_tar8_candidate.sh "$PWD" "$W/delivery" "$W/root/reviewed" "$W/root/home" "$W/root/evidence" "$W/root/staged"
```

```bash
unshare --net -- bash -c 'ip link set lo up; exec setpriv --reuid g05probe --regid g05probe --clear-groups --no-new-privs env -i HOME="$1/home" LANG=C.UTF-8 PATH="$1/root/staged/node_modules/.bin:$1/node/bin:$1/venv/bin:/usr/bin:/bin" OPENCLAW_SCHEMA_PARALLEL_PATH="$1/root/staged/node_modules/@openclaw/parallel-plugin" PLAYWRIGHT_BROWSERS_PATH=/opt/pw-browsers "$1/venv/bin/python" scripts/validation/probe_native_surfaces.py --output "$1/report.json" --playwright /opt/node-tools/node_modules/playwright' bash "$W"
```

Sans `--playwright`, les essais navigateur sont notés `NOT_RUN`. Codes de sortie : 0 rapport complet, 1 échec du dispositif, 2 précondition refusée. Durée observée : 9 min 55 s, puis environ 11 min lors de la réexécution du 22 décembre.

## 3. Isolation et nettoyage (CA-571-02)

**Préconditions refusées par la sonde** (code 2, couvertes par des tests) :

- utilisateur root ;
- interface réseau autre que `lo` ;
- distribution autre que le candidat approuvé.

Si le port 11434 est déjà occupé, la sonde s'arrête avant tout essai : un Ollama réel ne peut donc pas répondre à la place du faux.

**Environnement du Gateway.** La sonde construit l'environnement de zéro (`isolated_environment`), sans rien hériter de l'appelant. Il reprend les constantes de production de `agent_environment` : `OLLAMA_API_KEY=ollama-local`, `OPENCLAW_NO_AUTO_UPDATE=1`, `DO_NOT_TRACK=1`, `OPENCLAW_LOAD_SHELL_ENV=0`. Clés observées dans `/proc/<pid>/environ` du Gateway :

`DO_NOT_TRACK`, `HOME`, `LANG`, `LOGNAME`, `NO_COLOR`, `OLLAMA_API_KEY`, `OPENCLAW_LOAD_SHELL_ENV`, `OPENCLAW_LOCAL_FEDORA_ROOT`, `OPENCLAW_NO_AUTO_UPDATE`, `OPENCLAW_STATE_DIR`, `PATH`, `TMPDIR`, `TZ`, `USER`, `XDG_*`.

**Valeurs sentinelles.** Avant le démarrage, la sonde plante des valeurs synthétiques dans son propre environnement : jeton et mot de passe du Gateway, `OPENCLAW_STATE_DIR`, `OPENCLAW_CONFIG_PATH`, clés GitHub, Notion, OpenAI et Anthropic, `OLLAMA_HOST`, proxys, `XDG_*`, `NODE_OPTIONS`. Résultat :

- aucune ne parvient au Gateway ;
- aucune n'apparaît dans le journal du Gateway, le journal des hooks, les fichiers d'état ou le rapport ;
- aucun proxy n'est présent dans l'environnement du Gateway ;
- les clients HTTP de la sonde ignorent les proxys (`ProxyHandler({})`).

**Écoute.** `127.0.0.1` uniquement.

**Nettoyage.** Le Gateway est lancé dans son propre groupe de processus. À la sortie, y compris sur exception ou expiration du budget global (`SIGALRM`/`SIGTERM` convertis en `TimeoutError`), la sonde :

- envoie `SIGTERM` au groupe, puis `SIGKILL` si besoin ;
- vérifie que le groupe est vide ;
- vérifie qu'aucune socket n'écoute encore sur le port du Gateway ni sur 11434.

Observé : groupe vide, aucun `SIGKILL` nécessaire, code de sortie 0, aucune écoute résiduelle. Des tests couvrent un processus qui ignore `SIGTERM` et une expiration au milieu du contexte.

**Anonymisation.** Le rapport est anonymisé automatiquement à l'écriture (`anonymize`) :

- jeton, chemins du profil et port remplacés par des libellés fixes ;
- UUID, empreintes et nonces numérotés par ordre d'apparition ;
- horodatages retirés ;
- paramètres de type `token=` masqués.

La fonction est déterministe et idempotente (testée). L'écriture échoue si une valeur secrète ou sentinelle subsiste.

## 4. Méthode de preuve (CA-571-03)

Chaque tour reçoit un nonce aléatoire `G05-N-xxxxxxxx`, enregistré dans l'ordre d'émission. Une requête au faux Ollama ou un hook est attribué au nonce **le plus récemment émis** parmi ceux qu'il contient, quelle que soit sa position. L'historique et les messages de contexte qu'OpenClaw ajoute avant ou après le prompt ne citent que des tours antérieurs ; ils ne peuvent donc pas détourner l'attribution (CA-571-05). La version précédente retenait le dernier nonce du texte : sur la Control UI et `sessions.send`, un message de contexte citant un tour antérieur faisait perdre le nonce courant à `before_agent_run`, qui n'était alors rattaché que par son `runId`.

- **Verrou.** L'état de `state/worker.lock` est **mesuré à l'arrivée de chaque requête** au faux Ollama, par une tentative `flock` non bloquante sur une nouvelle description de fichier. Avant le tour, la sonde mesure aussi l'état du verrou. Si cet état diffère de celui demandé par le scénario, le tour est classé échec du dispositif.
- **Corrélation.** Le plugin d'observation enregistre, pour chaque hook, tous les nonces de l'événement, le `runId` et la `sessionKey`. Un hook appartient au tour si son nonce attribué est celui du tour, ou s'il partage le `runId` d'un tel hook sans citer de nonce plus récent.
  - Un `runId` qui citerait un nonce émis **après** le tour rend la corrélation ambiguë : le tour est classé échec du dispositif.
  - Dans le rapport livré, `before_agent_run` est corrélé par nonce sur tous les chemins (`before_agent_run_correlation`). Le rapport compte aussi les `before_agent_run` non rattachés dans la fenêtre du tour : 0 partout.
- **Fin de tour.** La sonde attend `agent_end` et la requête correspondante au faux Ollama. Un arrêt n'est attesté que par un `agent_end` **corrélé** au tour qui signale un échec (`success: false`).
- **Classement d'un tour** (`classify`) :

| Classe | Condition |
| --- | --- |
| `INFERENCE` | Au moins une requête corrélée au faux Ollama |
| `STOPPED_AFTER_BEFORE_AGENT_RUN` | `before_agent_run` émis, aucune requête, marqueur de gate synthétique présent, **et** `agent_end` corrélé avec `success: false` uniquement |
| `RUN_FAILED_BEFORE_MODEL` | `before_agent_run` émis, aucune requête, `agent_end` corrélé, sans marqueur : l'échec n'est **pas** imputable au gate |
| `REFUSED_BEFORE_RUN` | Appel refusé, aucun hook |
| `HARNESS_FAILURE` | Appel accepté sans aucune trace ; tour démarré sans `agent_end` corrélé ; blocage annoncé avec un `agent_end` dont `success` n'est pas `false` ; `runId` partagé avec un tour ultérieur ; état du verrou non conforme ; Gateway encore en démarrage ou arrêté pendant le tour |

Une capacité n'est jamais déclarée bloquée sur la base d'un échec du dispositif. La liste `harness_failures` est vide dans le rapport livré.

Le Gateway peut répondre `UNAVAILABLE` (sidecars en démarrage) ou `503`. La sonde réessaie alors pendant 60 s et conserve la suite des statuts : `/tools/invoke` avec jeton a donné `503`, puis `200`. Une exécution intermédiaire de la sonde corrigée avait enregistré ce `503` comme un résultat.

## 5. Matrice des chemins d'admission

Chaque chemin est exercé deux fois : verrou libre, puis verrou tenu par la sonde (`project_worker.worker_lock`). La colonne « verrou à la requête » est **mesurée**.

| Chemin | Verrou à la requête | Classe | Requêtes | `before_agent_run` (corrélation) | `agent_end` |
| --- | --- | --- | --- | --- | --- |
| Control UI, composeur (navigateur) | libre / **tenu** | `INFERENCE` / `INFERENCE` | 1 / 1 | oui (nonce) | succès |
| `chat.send` (client CLI) | libre / **tenu** | `INFERENCE` / `INFERENCE` | 1 / 1 | oui (nonce) | succès |
| `chat.send` (WebSocket direct) | libre / **tenu** | `INFERENCE` / `INFERENCE` | 1 / 1 | oui (nonce) | succès |
| `sessions.create` avec message initial | libre / **tenu** | `INFERENCE` / `INFERENCE` | 2 / 2 | oui (nonce) | succès |
| `sessions.send` | libre / **tenu** | `INFERENCE` / `INFERENCE` | 1 / 1 | oui (nonce) | succès |
| `openclaw agent` (CLI par le Gateway, chemin du worker) | libre / **tenu** | `INFERENCE` / `INFERENCE` | 1 / 1 | oui (nonce) | succès |
| `POST /v1/chat/completions` | libre / **tenu** | `INFERENCE` / `INFERENCE` | 1 / 1 | oui (nonce) | succès |
| `openclaw agent --local`, Gateway actif | — | `REFUSED_BEFORE_RUN` | 0 | non | — |
| `openclaw agent exec`, Gateway actif | — | `RUN_FAILED_BEFORE_MODEL` | 0 | oui (nonce) ×4 | succès ×4 |
| `openclaw agent --local`, Gateway **arrêté** | libre / **tenu** | `INFERENCE` / `INFERENCE` | 1 / 1 | oui (nonce) | succès |

Hooks observés sur les chemins du Gateway : `before_agent_run`, `agent_turn_prepare`, `before_model_resolve`, `before_prompt_build`, `llm_input`, `llm_output`, `model_call_started`, `model_call_ended`, `before_agent_reply`, `before_agent_finalize`, `agent_end`, `message_received`. `before_tool_call` a aussi été émis. `before_model_request` n'a pas été activé : il exige `allowModelRequest`, une permission que ce lot ne modifie pas.

Constats :

- **R01 est confirmé par mesure sur 8 chemins.** Sept chemins passent par le Gateway (UI, `chat.send` ×2, `sessions.create`, `sessions.send`, `openclaw agent`, `/v1/chat/completions`). Le huitième est `--local` embarqué, Gateway arrêté. Le faux Ollama a reçu leurs requêtes alors que `worker.lock` était **mesuré tenu**.
- **Couverture de `before_agent_run`.** Le hook est émis et corrélé sur tous les chemins qui infèrent, y compris la Control UI, `sessions.send` et le mode embarqué. La prémisse de **R15** est confirmée : le hook est aussi appelé pour `openclaw agent`, donc pour les tours du worker, déjà admis sous le verrou.
- **`--local` avec Gateway actif** est refusé par OpenClaw (« requires exclusive offline state ownership »).
- **`--local` avec Gateway arrêté** infère sous verrou, et le plugin y est chargé. Une admission placée dans le Gateway ne couvre donc pas ce mode ; seul un hook de plugin le couvrirait. ClawFedora n'utilise pas `--local` (étude §3.2), mais c'est une surface à fermer ou à couvrir.
- **`agent exec`.** Les hooks sont émis, mais aucun appel de modèle n'a lieu : `No API provider registered for api: ollama`. C'est un **échec d'exécution**, et non un effet du gate : il n'y a pas de marqueur et `agent_end` réussit. La cause exacte (enregistrement du fournisseur dans le runtime embarqué de `exec`) n'est pas établie.

## 6. Contrat de blocage de `before_agent_run`

Des marqueurs synthétiques, présents seulement dans les prompts de la sonde, déclenchent un comportement du plugin d'observation.

| Comportement du hook | `chat.send` | `openclaw agent` | Requêtes | `agent_end` |
| --- | --- | --- | --- | --- |
| Refus (`outcome: "block"`) | accusé `ok` | code non nul | **0** | `success: false` |
| Exception | accusé `ok` | code non nul | **0** | `success: false` |
| Gestionnaire de 20 s (budget par défaut : 15 s) | accusé `ok` | code non nul | **0** | `success: false` |

Les six tours sont corrélés par nonce. **Échec fermé observé** : c'est le mécanisme candidat pour T2. Points d'attention :

- l'accusé `ok` de `chat.send` ne prouve **pas** qu'un tour a tourné ;
- le gestionnaire lent **termine après l'expiration** de son budget (2 cas sur 2). **R16 est confirmé** ;
- `agent_end` est émis pour un tour bloqué, avec `success: false`. Une libération de verrou dans `agent_end` doit vérifier que ce tour avait été admis.

## 7. Authentification, appairage et scopes

### Authentification

| Essai | Résultat |
| --- | --- |
| `GET /` (Control UI) | 200 : l'UI est servie par défaut |
| `GET /control-ui-config.json` sans authentification | 401 |
| `POST /tools/invoke` sans jeton, faux jeton, bon jeton | 401, 401, 200 (après un 503 de démarrage) |
| `POST /v1/chat/completions` sans jeton | 401 |
| `gateway call health --url … --token <faux>` / bon jeton | refusé (`gateway token mismatch`) / accepté |
| WebSocket : faux jeton / sans jeton / Origin étrangère | `AUTH_TOKEN_MISMATCH` / `DEVICE_IDENTITY_REQUIRED` / `CONTROL_UI_ORIGIN_NOT_ALLOWED` |

### Scopes déclarés

Un client WebSocket `backend` authentifié par le jeton partagé reçoit **exactement** les scopes qu'il déclare. Le Gateway les applique.

| Scopes déclarés | `chat.send` | `config.get` | `projects.register` | `device.pair.list` | Tour |
| --- | --- | --- | --- | --- | --- |
| aucun | refusé (`operator.write`) | refusé (`operator.read`) | refusé (`operator.admin`) | refusé (`operator.pairing`) | `REFUSED_BEFORE_RUN` |
| `operator.read` | refusé | ok | refusé | refusé | `REFUSED_BEFORE_RUN` |
| `operator.sessions.write` | refusé : « Session-scoped access requires a verified user profile » | refusé | refusé | refusé | `REFUSED_BEFORE_RUN` |
| `operator.read` + `operator.write` | ok | ok | refusé | refusé | `INFERENCE` |
| `operator.admin` | ok | ok | atteint la validation du chemin | ok | `INFERENCE` |

### Control UI dans le navigateur

| Essai | Résultat |
| --- | --- |
| Page anonyme | Demande le secret du Gateway ; aucune donnée affichée |
| Trafic de la page | Une WebSocket vers le Gateway ; **aucun hôte externe** demandé |
| Transmission propriétaire (`openclaw dashboard --json --no-open`, URL d'amorçage) | Le navigateur est appairé : 0 appareil avant, 1 après. `approvedVia: bootstrap`, scopes `admin`, `approvals`, `pairing`, `questions`, `read`, `talk.secrets`, `write` |
| Envoi depuis le composeur | `INFERENCE` corrélée par nonce, réponse affichée |
| Bouton Stop pendant un flux lent (tour dédié) | Connexion amont fermée (`stream_interrupted`), « Interrupted » affiché, un seul `agent_end` corrélé, `success: false` : `interruption_attested` |
| Pièce jointe texte (tour distinct, nouveau nonce) | `INFERENCE`, contenu reçu par le faux Ollama dans la requête de ce tour, réponse affichée, `agent_end success: true` |
| Réduction de l'appareil (`devices rotate --scope operator.read`) | Accepté, `tokenDelivery: withheld-cross-device`. Après rechargement, la page redemande le secret ; le composeur est inutilisable ; **aucune inférence** |

L'URL d'amorçage et la sortie de `dashboard`, qui contient aussi le jeton, ne sont jamais journalisées.

## 8. Flux, interruption, historique et pièces jointes (WebSocket)

| Essai | Résultat |
| --- | --- |
| `sessions.messages.subscribe` puis `chat.send` d'un flux lent | Abonnement accepté. Le client reçoit `session.message`, `chat` (statut), `agent` (statut, cycle de vie). **Aucun fragment de la réponse** n'a été reçu par ce client (0 événement contenant le texte diffusé) |
| `chat.abort` | `aborted: true`. Le faux Ollama voit la connexion fermée avant la fin du flux : 11 fragments sur 40 émis lors de la dernière réexécution du 22 décembre (8 et 11 lors des deux précédentes) ; ce nombre dépend du minutage |
| `chat.history` après l'arrêt | Message utilisateur seul ; la réponse partielle n'est **pas** conservée |
| Pièce jointe image (PNG 1×1) | `INFERENCE`, 1 image reçue par le faux Ollama |
| Pièce jointe texte | `INFERENCE`, marqueur du contenu reçu |

La diffusion progressive vers un client WebSocket `backend` n'est pas démontrée. La cause n'est pas établie : capacité de client non déclarée, ou événements réservés à la Control UI. L'interruption, elle, est démontrée de bout en bout.

## 9. Projets natifs et modèles

| Essai | Résultat |
| --- | --- |
| `projects.register`, dépôt Git avec un commit | Accepté |
| `projects.register`, dépôt sans commit / dossier non Git | Refusé (`no commits` / `not a git checkout`) |
| `projects.add` avec un chemin / une URL locale | Refusé (`gitUrl` obligatoire / GitHub uniquement) |
| `sessions.create` avec le projet, avec et sans `worktree: true` | Accepté. L'isolation effective d'un Worktree n'est pas vérifiée |
| `projects.rename`, puis `projects.remove` alors qu'une session référence le projet | Acceptés ; le checkout reste sur disque |
| `projects.list` pendant 30 s, puis avec `includeObserved` | 9 interrogations sur 9 répondues sans erreur (8 sur 8 lors de l'exécution précédente), avec le champ `projects` (7 `workspace:*`) : **liste vide** pour le projet enregistré, et non échec de l'interrogation (AN-09) |
| `sessions.create` et `sessions.patch` vers `ollama/hors-catalogue` | Refusés (`model not allowed`) |
| Configuration résolue | `controlUi.experimental.templates: true` (défaut amont) ; aucun profil `cloudWorkers` |

## 10. Anomalies maintenues

- **AN-09 — projet absent de `projects.list`.**
  - Observation : un projet accepté par `projects.register` n'apparaît pas dans la liste, ni après 30 s, ni avec `includeObserved`. Les statuts RPC sont conservés dans la preuve : chaque interrogation a abouti (`verdict: empty_list`, aucune erreur). Le résultat est reproduit sur la distribution candidate.
  - Limite : la cause n'est pas établie. Les hypothèses sont un registre lu par un autre composant, un instantané différé ou un défaut amont.
  - Condition de résolution : identifier la source de `projects.list` dans le code amont, ou obtenir une liste cohérente sur une version corrigée. D'ici là, ne pas s'appuyer sur la liste native pour retrouver un projet.
- **AN-10 — avertissement de sécurité Node.**
  - Observation : avec Node 24.18.0, la version épinglée en CI et fournie par Fedora, OpenClaw recommande le correctif 24.22.1 ou plus.
  - Limite : l'avertissement est amont et n'a pas été évalué sur le poste.
  - Condition de résolution : décision de Mathias sur la version de Node, puis requalification. Aucune version n'est modifiée par ce lot.

## 11. Verdicts par capacité (CA-571-04)

| Capacité | Verdict | Preuve | Suite |
| --- | --- | --- | --- |
| Admission commune des tours natifs (R01) | **BLOCKED** en l'état | §5 : 8 chemins infèrent avec `worker.lock` mesuré tenu | Bloquant pour toute bascule ; T2 |
| Gate `before_agent_run` en échec fermé | **CANDIDATE_SUPPORTED** | §6 : 0 requête sur refus, erreur et expiration (`chat.send`, `openclaw agent`) | T2 : admission interne (R15), libération sur fin attestée (R16), décision R04 |
| Couverture de `before_agent_run` (UI, `chat.send`, `sessions.create`, `sessions.send`, `openclaw agent`, HTTP, `--local`) | **CANDIDATE_SUPPORTED** | §5 : hook émis et corrélé sur chaque chemin qui infère | Le gate lui-même n'a été éprouvé que sur `chat.send` et `openclaw agent` |
| Hooks d'observation | **CANDIDATE_SUPPORTED** | §5 : 13 hooks émis, aucun refus d'enregistrement | Exige `allowConversationAccess`, accordée ici au seul plugin expérimental ; en production, décision explicite de Mathias requise (R04) |
| Control UI servie sur loopback, sans hôte externe | **CANDIDATE_SUPPORTED** | §7 : 200 sur `127.0.0.1`, 401 sans authentification, aucun hôte externe | Templates expérimentaux à neutraliser (R05) |
| Authentification par jeton et Origin | **CANDIDATE_SUPPORTED** | §7 : faux jeton, absence de jeton et Origin étrangère refusés | — |
| Appairage du navigateur par transmission propriétaire | **CANDIDATE_SUPPORTED** | §7 : appareil appairé par amorçage | L'appareil obtenu est administrateur |
| Scopes déclarés et opérateur restreint (client `backend`) | **CANDIDATE_SUPPORTED** | §7 : `read` sans écriture, `read` + `write` sans admin ni appairage | Rôle quotidien à définir en T2 (R03) |
| `operator.sessions.write` seul comme rôle quotidien | **BLOCKED** dans ce profil | §7 : `chat.send` exige un profil utilisateur vérifié | Étudier les profils utilisateur en T2 |
| Séparation admin / quotidien dans la Control UI | **BLOCKED** en l'état | §7 : la seule transmission observée donne un appareil admin | Appairage par code avec scopes restreints (T-08) |
| Réduction et révocation d'un appareil | **CANDIDATE_SUPPORTED** | §7 : `devices rotate` réduit les scopes ; l'appareil ne peut plus envoyer | Remise du jeton réduit au navigateur : `NOT_RUN` |
| `sessions.create` avec message initial, `sessions.send` | **CANDIDATE_SUPPORTED** | §5 : inférence corrélée | Même admission que `chat.send` |
| CLI embarquée `--local` | **BLOCKED** si le Gateway tourne ; **non couvert** s'il est arrêté | §5 : refus, puis inférence sous verrou | Fermer ou couvrir par le hook (T2) |
| `agent exec` | **BLOCKED** dans ce profil | §5 : `No API provider registered for api: ollama`, 0 requête | Hors chemin quotidien ; cause à établir avant tout usage |
| Interruption (UI Stop, `chat.abort`) | **CANDIDATE_SUPPORTED** | §7, §8 : flux amont fermé, `aborted: true`, `agent_end success: false` | — |
| Historique après interruption | **CANDIDATE_SUPPORTED** | §8 : réponse partielle non conservée | R10 : traiter la fin incertaine |
| Diffusion progressive vers un client WebSocket | `NOT_RUN` | §8 : aucun fragment reçu, cause non établie, essai non concluant | Rejouer avec les capacités de client de la Control UI |
| Pièces jointes image et texte | **CANDIDATE_SUPPORTED** | §7, §8 : contenu reçu par le modèle simulé | — |
| Politique de modèles | **CANDIDATE_SUPPORTED** | §9 : modèle hors catalogue refusé | — |
| Projets Git natifs | **CANDIDATE_SUPPORTED**, sous réserve d'AN-09 | §9 | Résoudre AN-09 |
| Projets non Git / `projects.add` local | **BLOCKED** (natif) | §9 : refus explicites | Rester projets métier ClawFedora (R13, R20) |
| Isolation effective d'un Worktree | `NOT_RUN` | §9 : indicateur accepté, effet non vérifié | T3 |
| TUI interactive | `NOT_RUN` | Interface en terminal non pilotée ; même RPC `chat.send` | T3 |
| Rejeu d'une requête | `NOT_RUN` | Non exercé | T2 |
| Vue projet en lecture seule par extension | `NOT_RUN` | Aucun prototype dans ce lot | Optionnel, sur GO |

## 12. Limites

- Inférence simulée. Aucune mesure de latence, de VRAM ni de débit.
- Exécution dans un conteneur cloud de développement. Le poste Fedora et la B580 restent `NOT_RUN`.
- La livraison provient de la release brouillon, et non de l'artefact de run CI (§2).
- La sonde n'est pas ajoutée à la CI : l'ajouter au job `native-openclaw` modifierait un workflow, ce qui demande une décision. Les tests unitaires de la sonde et le contrôle de la preuve livrée sont, eux, exécutés par la suite `pytest`.
- Le profil reprend la liste d'autorisation des plugins du dépôt, sans `clawfedora-toolkit`, plus le plugin de sonde. Le roster et la politique de modèles sont ceux du dépôt.

[← Validation et preuves](README.md)

# G05-T2a — Admission commune des tours OpenClaw

Ce lot implémente l'admission exigée par l'ADR ([§3.2](../ARCHITECTURE_TRANSITION_OPENCLAW.md)) pour **tous** les tours d'agent du Gateway : Atelier, worker, CLI, Control UI (`chat.send`), `sessions.send` et route HTTP compatible OpenAI. Il traite R01, R15 et R16. Les neutralisations du §5.1 et le rôle quotidien sans `operator.admin` (R03) relèvent de **T2b**, une PR distincte.

Décisions de Mathias du 21 décembre 2026, appliquées ici :
- R04 : `allowConversationAccess` accordée, **limitée à `clawfedora-toolkit`** ;
- R03 : appareil quotidien sans `operator.admin`, plus un accès administrateur séparé (réalisation en T2b).

## 1. Niveau de preuve

| Élément | Valeur |
| --- | --- |
| Implémenté | `src/clawfedora/native_admission.py`, hooks du toolkit (`plugins/clawfedora-toolkit/index.mjs`), tickets émis par `openclaw_runner` et `native_stream`, configuration (`openclaw_config.py`) |
| Testé en CI | Tests unitaires Python et Node (§6). Contrôle réel `check_prompt_size.py` du job `native-openclaw`, qui exerce désormais le vrai hook (§4) |
| Démontré sur données synthétiques | Candidat npm/tar8 approuvé (verrou `ab3897bc…`), OpenClaw 2026.12.7, profil jetable, interface `lo` seule, utilisateur non root, faux Ollama sur le port épinglé avec la version épinglée (§3) |
| Preuve brute | [admission-report.json](evidence-g05-t2a/admission-report.json) (SHA-256 `01b32584b590a0232fdeee66845c0f87771417302d93a70e3c179195221f39ea`) |
| Inférence | **Simulée**. Aucun modèle, aucun GPU |
| Qualification physique | `NOT_RUN`. Le verdict du poste reste `NOT_END_TO_END_QUALIFIED` |

Les mesures ont été prises dans le conteneur cloud de développement, pas sur le poste de Mathias. `check_native_admission.py` n'est pas ajouté à la CI : cela modifierait un workflow, ce qui demande une décision. Il se rejoue avec la commande du §7.

## 2. Mécanisme

1. Le toolkit est chargé au démarrage (`activation.onStartup: true`, version 0.6.0). La configuration lui accorde, à lui seul, `hooks.allowConversationAccess: true`. Il enregistre `before_agent_run` (budget de 14 s), `agent_end` et `gateway_stop`. Ses 20 outils sont inchangés.
2. Pour chaque tour, `before_agent_run` lance `runtime/venv/bin/python -m clawfedora.native_admission` avec l'environnement restreint des outils. Le jeton du Gateway n'y figure pas. Le hook envoie au helper l'agent, la session, le `runId`, le fournisseur, le modèle et l'empreinte SHA-256 du message. Le message lui-même n'est pas transmis.
3. Le helper rend l'une de trois décisions :
   - **`internal`** : un ticket correspond. Il a été émis par le détenteur de `worker.lock` (lu dans `/proc/locks` : l'appelant ou un ancêtre). Il est lié à l'agent, à la session, à l'empreinte, au PID détenteur et à l'inode du verrou. Il est valable 120 s et consommé à l'usage. Le worker garde son verrou.
   - **`native`** : aucun ticket ne correspond. Le helper prend `worker.lock` sans attendre et refuse le profil jeux. Il vérifie ensuite les versions d'Ollama et d'OpenClaw, les empreintes adoptées, le roster (fonction `verify_roster`, partagée avec le runner) et le modèle épinglé du rôle. Il garde le verrou jusqu'à `agent_end`, qui ferme son entrée standard, ou jusqu'à la fin du Gateway.
   - **`refused`** : verrou occupé, profil jeux, ticket expiré ou orphelin, modèle hors routage, contrôle divergent, requête invalide.
4. **Échec fermé.** Une erreur du helper, une réponse invalide, son silence au-delà de 10 s ou l'absence de runtime ou de `runId` bloquent le tour (`outcome: "block"`). Un helper hors délai est tué.
5. **Tentatives du même tour.** Une relance d'un tour déjà admis (même `runId`) garde son admission ; elle ne redemande pas le verrou.
6. **Fin incertaine.** Sans `agent_end`, le verrou reste tenu. La reprise consiste à redémarrer le Gateway. Il n'y a aucun rejeu automatique.

## 3. Mesures sur le candidat, via le Gateway

`scripts/validation/check_native_admission.py`. Le faux Ollama enregistre, à l'arrivée de chaque requête modèle, le PID qui détient `worker.lock`. Le harnais enregistre aussi chaque décision rendue par le helper. L'interpréteur du runtime jetable est un enregistreur de sortie autour du même Python : ainsi, chaque refus est **attribué**, et non déduit.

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

**Arrêt du Gateway pendant un tour natif.** Le verrou est tenu pendant le tour, puis libéré 0,01 s après l'arrêt du groupe de processus du Gateway. Aucun ticket ne reste dans `state/admission/`. Le Gateway et son port sont libérés (`group_empty: true`).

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
| `tests/test_native_admission.py` | Lecture de `/proc/locks` ; émission réservée au détenteur et à ses descendants ; ticket privé, à usage unique, lié au tour, retrait par l'émetteur ; BOM ; expiration et verrou perdu ; modèle du rôle ; requêtes invalides ; roster partagé ; protocole du helper avec un vrai `flock` (verrou tenu jusqu'à la libération, second tour refusé, worker refusé, ticket sans reprise du verrou, profil jeux, contrôles en échec) ; manifeste chargé au démarrage |
| `tests/test_native_admission_hook.py` + `tests/js/toolkit_admission.mjs` | Vrai plugin et vrai processus enfant : enregistrement des trois hooks, décisions `internal` et `native`, relance du même tour, libération sur `agent_end` et `gateway_stop`, blocage sur refus, plantage, réponse invalide, runtime ou `runId` absent, helper muet tué avant le budget ; environnement du helper sans jeton du Gateway |
| `tests/test_openclaw_termination.py` | Sans verrou, aucun ticket et aucun lancement ; le lancement du worker porte un ticket lié à son tour, retiré ensuite |
| `tests/test_native_stream.py` | Ticket HTTP lié à la session OpenAI ; refus sans verrou ; flux non lu sans ticket résiduel |
| `tests/test_openclaw_config.py` | `allowConversationAccess` accordée au seul toolkit |

Les tests existants qui appellent le runner détiennent désormais le verrou, comme tous les appelants de production. Aucune assertion n'a été retirée.

## 7. Rejouer

Prérequis : le candidat installé comme pour le [rapport T1](G05_T1_NATIVE_SURFACES.md) (§2).

```bash
W=/var/tmp/g05-ca571
unshare --net -- bash -c 'ip link set lo up; exec setpriv --reuid g05probe --regid g05probe --clear-groups --no-new-privs env -i HOME="$1/home" LANG=C.UTF-8 PATH="$1/root/staged/node_modules/.bin:$1/node/bin:$1/venv/bin:/usr/bin:/bin" OPENCLAW_SCHEMA_PARALLEL_PATH="$1/root/staged/node_modules/@openclaw/parallel-plugin" "$1/venv/bin/python" scripts/validation/check_native_admission.py --output "$1/t2a/report.json"' bash "$W"
```

## 8. Limites et points ouverts

- **Inférence simulée, profil jetable.** Rien n'est mesuré sur la B580 ni sur le poste. `NOT_RUN`.
- **Control UI dans le navigateur.** Non rejouée en T2a : le chemin `chat.send` utilisé par la Control UI est mesuré par RPC. Le navigateur sera rejoué en T2b avec le rôle quotidien.
- **`sessions.send` et `sessions.create` avec message initial.** Ils passent par le même hook (T1 : `before_agent_run` émis), mais ne sont pas rejoués séparément en T2a.
- **Hook absent (R02, T-05).** Un toolkit désactivé ou non chargé laisserait passer les tours. T2a garantit la configuration (toolkit activé, chargé au démarrage, manifeste vérifié par `validate_agent_assets`). Un contrôle de démarrage qui refuse un Gateway sans hook relève de T2b.
- **Message de refus en HTTP.** OpenClaw renvoie une erreur 500 générique, sans motif. L'Atelier n'est pas concerné, ses tours étant admis par ticket.
- **Tour CLI refusé lent.** Le refus est renvoyé par la CLI après environ 23 s, alors que le helper décide en moins d'une seconde. Le délai vient de la CLI ; il n'a pas d'effet sur la sécurité.
- **Helper interrompu pendant un tour natif.** Le verrou serait libéré alors que le tour continue. Ce cas n'est pas observé : le helper ne fait qu'attendre. Il est documenté comme risque résiduel.
- **AN-10** (avertissement de sécurité de Node 24.18.0) reste ouverte.

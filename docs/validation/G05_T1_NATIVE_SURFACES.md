# G05-T1 — Prototype isolé des surfaces natives d'OpenClaw

Ce lot observe le candidat exact **OpenClaw 2026.12.7 (`717efdc`)** dans un profil jetable. Il ne qualifie pas le poste Fedora et ne modifie pas le runtime quotidien. Il n'implémente pas non plus l'admission G05-T2. L'étude et l'ADR de référence sont dans [ARCHITECTURE_TRANSITION_OPENCLAW](../ARCHITECTURE_TRANSITION_OPENCLAW.md).

## 1. Niveau de preuve

| Élément | Valeur |
| --- | --- |
| Binaire | OpenClaw 2026.12.7, installé depuis `config/npm-runtime` (`npm ci --ignore-scripts`) dans un répertoire temporaire |
| Node | 24.18.0 (archive officielle, SHA-256 vérifié). OpenClaw affiche un avertissement de sécurité : correctif recommandé 24.22.1 ou plus (§6) |
| Profil | Répertoire temporaire, Gateway sur `127.0.0.1` et port libre, authentification par jeton aléatoire, configuration générée par le dépôt (`build_openclaw_patch`) |
| Inférence | **Simulée** : faux Ollama local sur `127.0.0.1:11434`, qui compte les requêtes `/api/chat`. Aucun modèle réel |
| Données | Synthétiques uniquement : dépôts Git créés pour l'essai, aucun compte, aucun secret réel |
| Plugin d'observation | `g05-probe`, chargé uniquement dans ce profil avec `allowConversationAccess` |
| Reproduction | `scripts/validation/probe_native_surfaces.py --output rapport.json` ; preuve brute : [probe-report.json](evidence-g05-t1/probe-report.json) |
| Qualification physique | `NOT_RUN` |

Chaque constat ci-dessous est une **observation de ce binaire dans ce profil**. Ce n'est ni une mesure sur la B580 ni une réception du poste. La sonde refuse de démarrer si le port 11434 est occupé : elle ne peut donc pas tourner à côté d'un Ollama réel.

## 2. Matrice des chemins d'admission (T-04 en préparation)

Pour chaque chemin, deux tours ont été lancés : l'un avec `state/worker.lock` libre, l'autre avec le verrou tenu par la sonde au moyen de `project_worker.worker_lock`.

| Chemin | Verrou tenu | Appel accepté | Requêtes au faux Ollama | Hooks émis |
| --- | --- | --- | --- | --- |
| `chat.send` (WebSocket : Control UI, TUI) | non | oui | 1 | `before_agent_run`, `agent_end` |
| `openclaw agent` (CLI, chemin du worker) | non | oui | 1 | `before_agent_run`, `agent_end` |
| `POST /v1/chat/completions` (HTTP) | non | oui | 1 | `before_agent_run`, `agent_end` |
| `chat.send` | **oui** | oui | **1** | `before_agent_run`, `agent_end` |
| `openclaw agent` | **oui** | oui | **1** | `before_agent_run`, `agent_end` |
| `POST /v1/chat/completions` | **oui** | oui | **1** | `before_agent_run`, `agent_end` |

**R01 est reproduit sur données synthétiques.** Les trois chemins produisent une inférence alors que `worker.lock` est détenu. Le Gateway n'applique aujourd'hui aucun des contrôles d'admission ClawFedora.

Le hook `before_agent_run` est émis sur les trois chemins, y compris `openclaw agent`. La prémisse de **R15** est donc démontrée : un hook qui reprendrait `worker.lock` serait aussi appelé pour les tours du worker, déjà admis sous ce verrou. Le hook `before_tool_call` a également été observé.

Chemins internes (directs vers Ollama, hors Gateway) : non exercés par ce lot. Ils restent sous les verrous du dépôt (étude §3.2).

## 3. Contrat de blocage de `before_agent_run`

Trois marqueurs synthétiques, présents uniquement dans les prompts de la sonde, déclenchent un comportement du plugin d'observation.

| Comportement du hook | `chat.send` | `openclaw agent` | Inférence |
| --- | --- | --- | --- |
| Refus explicite (`outcome: "block"`) | accusé `ok` | code de sortie non nul | **0** |
| Exception | accusé `ok` | code de sortie non nul | **0** |
| Gestionnaire de 20 s (budget par défaut : 15 s) | accusé `ok` | code de sortie non nul | **0** |

Constats :

- **Échec fermé observé** pour le refus, l'erreur et l'expiration. Ce mécanisme est candidat pour T2 (T-05).
- L'accusé `ok` de `chat.send` ne prouve **pas** qu'un tour a tourné. Seule une fin attestée le prouve.
- Le gestionnaire lent **termine après l'expiration** de son budget (2 cas sur 2). **R16 est confirmé** : un verrou pris dans le hook peut survivre à un tour déjà refusé.
- `agent_end` est émis **même pour un tour bloqué**. Une libération de verrou dans `agent_end` doit vérifier que ce tour a bien été admis.

## 4. Authentification, scopes et mutations administratives (T-08 en préparation)

| Essai | Résultat |
| --- | --- |
| Écoute | `127.0.0.1` uniquement |
| `GET /` (Control UI) | 200, `text/html` : l'UI est servie par défaut (AN-06 levée pour ce profil) |
| `POST /tools/invoke` sans jeton, avec un faux jeton, avec le bon | 401, 401, 200 |
| `POST /v1/chat/completions` sans jeton | 401 |
| `gateway call health --url … --token <faux>` | Refusé : `gateway token mismatch` |
| Même appel avec le bon jeton | Accepté |
| Même appel sans `--url`, faux jeton seulement dans l'environnement | Accepté. Sans `--url`, la CLI reprend le jeton de la configuration du profil : ce n'est pas un contournement |
| `projects.register`, `projects.rename`, `projects.remove` avec le jeton du Gateway | Acceptés |
| `controlUi.experimental.templates` | `true` dans la configuration résolue (défaut amont, non neutralisé par le dépôt) |
| Profils `cloudWorkers` | Aucun |

Le jeton du Gateway porte l'autorité **administrateur**. **R03/R18 sont confirmés dans ce profil** : quiconque détient ce jeton peut enregistrer, renommer ou retirer des projets et invoquer des outils. Un rôle quotidien restreint, sans `operator.admin`, reste à prototyper. Rejeu et faux Origin : `NOT_RUN` (§7).

## 5. Projets natifs (T-12 en préparation)

| Essai | Résultat |
| --- | --- |
| `projects.register`, dépôt Git avec un commit | Accepté (`id`, `displayName`, `repoRoot`, `source`) |
| `projects.register`, dépôt Git sans commit | Refusé : `project checkout has no commits` |
| `projects.register`, dossier métier non Git | Refusé : `project path is not a git checkout` |
| `projects.add` avec un chemin | Refusé : `gitUrl` obligatoire |
| `projects.add` avec une URL `file://` | Refusé : seules les URL GitHub HTTPS ou `git@github.com` sont acceptées |
| `sessions.create` avec le `projectId` enregistré | Accepté |
| `projects.rename` | Accepté |
| `projects.remove` alors qu'une session référence le projet | Accepté ; le checkout reste sur disque |
| `projects.list` pendant 20 s, puis avec `includeObserved` | **Le projet enregistré n'apparaît pas** ; seuls les sept `workspace:*` sont listés |

Les projets non Git restent des projets métier ClawFedora, ce qui confirme l'étude §4 et R13. `projects.add` ne sert qu'aux dépôts GitHub (R20).

L'absence du projet enregistré dans `projects.list` est une **anomalie ouverte (AN-09)**. La cause n'est pas établie : registre lu par un worker en lecture seule, instantané différé ou défaut amont. Elle doit être résolue avant de s'appuyer sur la liste native pour retrouver un projet.

## 6. Modèles et environnement

- `sessions.create` et `sessions.patch` avec `ollama/hors-catalogue` : refusés (`model not allowed`). La politique de modèles générée par le dépôt est appliquée côté Gateway.
- **AN-10** : avec Node 24.18.0, la version épinglée en CI et fournie par Fedora (`nodejs24`), OpenClaw affiche un avertissement de sécurité. Il recommande le correctif 24.22.1 ou supérieur (incident TLS eMudhra). Aucune version n'est modifiée par ce lot : la décision revient à Mathias.

## 7. Verdicts par capacité

| Capacité | Verdict | Fondement | Suite |
| --- | --- | --- | --- |
| Admission commune des tours natifs (R01) | **BLOCKED** en l'état | Reproduit : 3 chemins sur 3 infèrent sous verrou | Bloquant pour toute bascule ; à traiter en T2 |
| Gate `before_agent_run` en échec fermé | **CANDIDATE_SUPPORTED** | 0 inférence sur refus, erreur et expiration, sur `chat.send` et `openclaw agent` | T2 : admission interne authentifiée (R15), libération sur fin attestée (R16), décision R04 |
| Hooks d'observation | **CANDIDATE_SUPPORTED** | `before_agent_run`, `agent_end` et `before_tool_call` émis | Exige `allowConversationAccess` (R04) |
| Control UI servie et bornée au loopback | **CANDIDATE_SUPPORTED** | 200 sur `127.0.0.1`, 401 sans jeton sur les routes HTTP | Templates expérimentaux à neutraliser (R05) |
| Authentification par jeton | **CANDIDATE_SUPPORTED** | Faux jeton refusé sur HTTP et WebSocket | — |
| Séparation admin / quotidien | **BLOCKED** en l'état | Le jeton unique a l'autorité admin | Prototyper un rôle restreint et l'appairage d'appareil (T-08) |
| Politique de modèles | **CANDIDATE_SUPPORTED** | Modèle hors catalogue refusé à la création et au changement | — |
| Projets Git natifs | **CANDIDATE_SUPPORTED**, sous réserve d'AN-09 | Enregistrement, session, renommage et retrait acceptés | Résoudre AN-09 |
| Projets non Git | **BLOCKED** (natif) | Refus explicite | Rester des projets métier ClawFedora (étude §4) |
| Ajout local par `projects.add` | **BLOCKED** | GitHub uniquement | Ne pas exposer (R20) |
| Rôle restreint, Worktree isolé, rejeu, faux Origin, pièces jointes, streaming/stop, historique dans l'UI | `NOT_RUN` | Non exercés par la sonde | Lot suivant ou T2 |
| Vue projet en lecture seule par extension | `NOT_RUN` | Aucun prototype livré dans ce lot | Optionnel, sur GO |

## 8. Limites

- Inférence simulée. Aucune mesure de latence, de VRAM ou de débit.
- Aucun navigateur n'a piloté l'UI : seuls la livraison du bundle et les RPC sous-jacentes sont observées.
- Seul le jeton administrateur du Gateway a été utilisé. Les scopes d'un appareil appairé restent à essayer.
- La sonde n'est pas ajoutée à la CI : l'ajout au job `native-openclaw` modifierait un workflow, ce qui demande une décision.
- Le profil reprend la liste d'autorisation des plugins du dépôt, sans `clawfedora-toolkit`, plus le plugin de sonde. Le roster et la politique de modèles sont ceux du dépôt.

[← Validation et preuves](README.md)

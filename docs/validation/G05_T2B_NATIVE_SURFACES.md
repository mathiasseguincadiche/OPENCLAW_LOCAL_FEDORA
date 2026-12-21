# G05-T2b — Neutralisations, démarrage sans admission et rôle quotidien

Ce lot est la seconde PR de T2 ([ADR §8](../ARCHITECTURE_TRANSITION_OPENCLAW.md)). Il couvre trois points :
- les **neutralisations** du §5.1 ;
- un **garde de démarrage** qui refuse un Gateway sans le hook d'admission de T2a (R02, T-05) ;
- la **mesure du rôle quotidien** sans `operator.admin` décidé par Mathias (R03), avec la **matrice des surfaces** lue dans le candidat lui-même.

L'admission commune (T2a) est inchangée.

**Résultat principal.** Sur ce candidat, la Control UI ne peut pas rester durablement un appareil sans `operator.admin` par les parcours qu'il prend en charge (§4). R03 n'est donc **pas réalisé** pour le navigateur : une décision de Mathias est nécessaire (§4.3). Le Gateway applique bien les scopes quotidiens (`operator.read` + `operator.write`) : les méthodes d'administration sont refusées sans effet, et le témoin légitime passe par l'admission (§4.1).

## 1. Niveau de preuve

| Élément | Valeur |
| --- | --- |
| Implémenté | Neutralisations dans `src/clawfedora/openclaw_config.py`. Garde `src/clawfedora/gateway_guard.py`, lancé en `ExecStartPost` du service `openclaw-gateway` (`scripts/linux/11_daily_profile.sh`) |
| Testé en CI | `tests/test_openclaw_config.py`, `tests/test_gateway_guard.py` (charges utiles de la forme mesurée sur le candidat), `tests/test_native_surfaces_check.py` (verdicts du contrôle et preuve) |
| Démontré sur données synthétiques | Candidat npm/tar8 approuvé (verrou `ab3897bc…`), OpenClaw 2026.12.7, six Gateways jetables successifs, interface `lo` seule, utilisateur non root, faux Ollama épinglé, Chromium par Playwright. 15 verdicts sur 15 |
| Preuve brute | [surfaces-report.json](evidence-g05-t2b/surfaces-report.json) (SHA-256 `842536bb7a8d258dbab4b2f726faa10e6d5481b9294b86fb7d32437129589834`) |
| Inférence | **Simulée**. Aucun modèle, aucun GPU |
| Qualification physique | `NOT_RUN`. Le verdict du poste reste `NOT_END_TO_END_QUALIFIED` |

Les mesures ont été prises dans le conteneur cloud de développement. `check_native_surfaces.py` n'est pas ajouté à la CI, car cela modifierait un workflow (décision requise, comme pour `check_native_admission.py`). Il se rejoue avec la commande du §7. Durée observée : environ 3 min 30 s.

## 2. Neutralisations du §5.1

Toutes les valeurs sont **explicites** : le patch de configuration est une fusion, et omettre une clé laisserait la valeur précédente. `openclaw config validate` du candidat les accepte sans avertissement (`config_neutralisations_valid`).

| Clé | Défaut amont | Valeur | Preuve de l'effet |
| --- | --- | --- | --- |
| `gateway.terminal.enabled` | `true` : PTY de l'hôte, réservé à l'admin, qui **hérite de l'environnement du Gateway** | `false` | **Mesuré.** `terminal.open` refusé (« terminal is disabled ») ; aux défauts amont, le même appel ouvre un terminal (témoin) |
| `gateway.controlUi.experimental.templates` | `true` : ClawHub, création d'agents hors roster | `false` | **Mesuré.** `templates.add.plan` refusé (« Templates is disabled ») ; aux défauts amont, la même requête atteint la validation du projet (témoin) |
| `gateway.controlUi.automaticallyFetchFavicons` | `true` : favicons et aperçus de liens (réseau sortant, R05) | `false` | **Code livré inspecté, non mesuré.** Le bac à sable n'a pas de DNS : les deux profils échouent de la même façon. Le garde `automaticallyFetchFavicons===false` est présent dans la route `link-favicon` et dans la RPC `controlUi.linkPreview` du candidat |
| `gateway.controlUi.experimental.customPlugins` | `true` : UI native de plugins, sans sandbox (R06) | `false` | Configuration seulement. Aucun plugin du profil n'a d'UI native (`hasNativeUi: false`) |
| `gateway.cliAgents.enabled` | `true` | `false` | Configuration seulement. Aucun fournisseur de catalogue n'est installé : la liste des catalogues est vide dans les deux profils |
| `gateway.controlUi.communityInvite` | `true` : carte avec liens externes | `false` | Configuration seulement (affichage) |
| `gateway.nodes.pairing.autoApproveLocal` | `true` : appairage local et élargissements de scopes silencieux | `false` | **Mesuré.** Un nouveau navigateur local qui saisit le secret reste **en attente d'approbation**. Aux défauts amont, il est appairé en silence avec les scopes d'administration (témoin) |
| `gateway.nodes.pairing.sshVerify` | `true` : approbation de nœuds vérifiée par SSH | `false` | Configuration seulement (aucun nœud) |

Les méthodes désactivées restent **annoncées** dans `hello-ok` (`terminal.*`, `templates.*`) : le refus a lieu à l'appel. Le plugin `github` livré est désactivé (`unloaded`). R07 (jeton GitHub) reste couvert par l'environnement en liste blanche du Gateway (`agent_environment`, tests existants). `cron.enabled: false`, `update.auto` et `telemetry` étaient déjà désactivés. `gateway.uploads` relève de T3 (T-13) et `gateway.controlUi.enabled` de T6.

## 3. Démarrage sans admission (R02, T-05)

**Constat mesuré, amont.** Sans le hook, le Gateway démarre quand même, et un `chat.send` atteint le modèle **sans aucune admission** (échec ouvert). C'est le cas dans trois variantes :
- toolkit désactivé ;
- toolkit en erreur au chargement ;
- permission `allowConversationAccess` retirée.

Aucune option du candidat ne rend un plugin obligatoire. La CLI `openclaw plugins list` affiche même `loaded` pour le plugin en erreur, parce qu'elle le charge dans son propre processus.

**Garde.** `python -m clawfedora.gateway_guard RUNTIME` interroge le Gateway en marche par deux RPC en lecture :
- `plugins.list` : le toolkit doit être activé, avec l'état d'exécution `active` ;
- `plugins.inspect` : `grants.hooks.allowConversationAccess.effective` doit valoir `true`.

Il attend le Gateway jusqu'à 150 s. Il est lancé en `ExecStartPost` du service, avec `TimeoutStartSec=240`. S'il échoue, systemd arrête le Gateway : l'échec est fermé. Il n'affiche ni message, ni jeton.

| Variante | Garde | Tour natif |
| --- | --- | --- |
| Production | `admission_hook_active` | Admis par le helper (`native`) |
| Toolkit désactivé | Refus : désactivé, non chargé | Inférence sans admission |
| Toolkit en erreur au chargement | Refus : non chargé (`unloaded`) | Inférence sans admission |
| Permission retirée | Refus : permission non effective | Inférence sans admission |
| Toolkit retiré de `plugins.allow` | `admission_hook_active` | **Admis** : le chemin de chargement explicite suffit, le hook fonctionne et le garde le dit |

Limite : le garde contrôle le **démarrage**. Une modification de configuration à chaud par un client `operator.admin` (`config.patch`) pourrait désactiver le toolkit pendant la vie du Gateway. Cela relève de R03 (§4).

## 4. Rôle quotidien sans `operator.admin` (R03)

### 4.1 Ce que le Gateway applique (mesuré)

Un client authentifié qui déclare `operator.read` + `operator.write` reçoit exactement ces scopes (`hello-ok`). Chaque méthode ci-dessous est refusée **sans effet** : le fichier de configuration est identique octet pour octet, aucune requête modèle n'est faite, aucun appareil n'est ajouté et aucun cycle de mise à jour n'est créé.

| Méthode | Refus |
| --- | --- |
| `config.patch`, `config.apply` | `missing scope: operator.admin` |
| `update.run` | `missing scope: operator.admin` |
| `projects.register` | `missing scope: operator.admin` |
| `terminal.open` | `missing scope: operator.admin` |
| `templates.add.plan` | « requires current operator-admin authority » |
| `users.setRole` | `missing scope: operator.admin` |
| `device.pair.approve` | `missing scope: operator.pairing` |
| `chat.send` « `/config set gateway.bind lan` » | Accepté comme message, aucun effet, aucune inférence |

Témoins :
- `config.get` (lecture) réussit ;
- `chat.send` ordinaire infère, **admis par le hook T2a** (`native`) ;
- le même `config.patch` avec les scopes d'administration réussit, ce qui montre que le refus tient au scope et non à la requête.

### 4.2 Ce que la Control UI permet (mesuré)

Le parcours mesuré dans Chromium, en profil durci :

1. `openclaw dashboard` (transmission propriétaire) appaire le navigateur avec les scopes **d'administration**.
2. L'administrateur réduit le jeton de l'appareil à `operator.read` + `operator.write` (`devices rotate`, depuis la CLI). Le nouveau jeton **n'est pas remis** au navigateur (`withheld-cross-device`).
3. Au rechargement, la page refuse l'ancien jeton (`AUTH_DEVICE_TOKEN_MISMATCH`) et redemande le secret du Gateway. Le compositeur est inutilisable, aucune inférence n'a lieu.
4. Si l'opérateur saisit alors le secret partagé une seule fois, le Gateway **réémet un jeton d'administration** (`operator.admin`, `operator.pairing`, etc.). `config.patch` réussit ensuite depuis ce navigateur. Le secret reste en `sessionStorage` (`openclaw.control.token.v1`) pendant la vie de l'onglet.

D'après le code livré :
- le bouton **Rotate** de la page Appareils conserve les scopes du jeton ;
- la page Profil propose seulement **Request admin**, jamais une réduction.

Un navigateur limité n'existe que sous un **plafond de rôle** (`gateway.roles`). Ce plafond exige une connexion avec identité vérifiée (proxy de confiance, Tailscale Serve, OpenClaw ID), donc une infrastructure supplémentaire que le mandat écarte.

**Conclusion.** Avec ce candidat et sans nouvelle infrastructure, le navigateur quotidien reste administrateur ou devient inutilisable. R03 reste **ouvert** pour la Control UI.

### 4.3 Décision demandée à Mathias

| Option | Effet | Coût |
| --- | --- | --- |
| **A (recommandée)** | Pas d'usage quotidien de la Control UI tant qu'un appareil limité durable n'est pas possible. L'Atelier reste l'interface quotidienne ; la Control UI sert à l'administration sur l'hôte (`openclaw dashboard`). Sa désactivation en production (`gateway.controlUi.enabled: false`) serait à trancher maintenant ou en T6 | Aucune infrastructure. Retarde l'usage natif quotidien (T5/T6) |
| B | Utiliser la Control UI administrateur au quotidien, avec les neutralisations du §2 et le garde du §3. R03 est accepté comme risque résiduel documenté | Une page du navigateur garde l'autorité d'administration : configuration, `update.run`, appareils |
| C | Connexion avec identité vérifiée et rôles nommés | Proxy de confiance ou Tailscale, contraire à « pas de complexité d'infrastructure » |

Rien n'a été désactivé de plus en production en attendant cette décision.

## 5. Matrice des surfaces

La table méthode → scope est **lue dans le candidat** (`core-method-policy`, 554 méthodes), non supposée :

| Scope | Méthodes |
| --- | --- |
| `operator.admin` | 177 |
| `operator.read` | 196 |
| `operator.write` | 116 |
| `operator.talk` | 18 |
| `operator.pairing` | 14 |
| dynamique (selon les paramètres : `sessions.create`, `sessions.patch`, `agent`…) | 14 |
| `node` | 11 |
| `operator.sessions.read` / `.write` / `operator.approvals` | 7 / 1 / 2 |

La table complète est dans la preuve (`method_scopes.table`). Elle confirme la portée large d'`operator.write` relevée par l'ADR, qui comprend notamment :
- `chat.send`, `sessions.send` (admis par T2a) ;
- `tools.invoke`, `skills.library.*`, `mcp.app.*`, `computer.invoke` ;
- `worktrees.create`, `projects.add`, `projects.searchRemote` (R20) ;
- `session.publicShare.set`, `send`/`message.action` (aucun canal configuré).

| Surface (§5.1) | État après T2b |
| --- | --- |
| Tours d'agent (CLI, HTTP, `chat.send`, `sessions.send`, worker, Atelier) | Admission commune T2a ; garde de démarrage (§3) |
| Terminal de l'hôte | Désactivé, mesuré |
| Templates ClawHub | Désactivés, mesuré |
| Favicons et aperçus de liens | Désactivés (code inspecté) |
| UI native de plugins, agents CLI, carte Communauté | Désactivés (configuration) |
| Appairage local silencieux | Désactivé, mesuré |
| Administration (`config.*`, `update.run`, `projects.register`, `users.*`, plugins, appareils) | Refusée au scope quotidien, mesuré ; **ouverte à tout navigateur appairé par `openclaw dashboard`** (R03, §4) |
| `update.run` (mise à jour d'OpenClaw et redémarrage) | `operator.admin` seulement ; aucune option pour la désactiver. Contraire au verrou de version si un administrateur l'appelle. Réservé à la décision R03 |
| `plugins.list` (`operator.read`) | Tente une requête vers `clawhub.ai` (catalogue officiel), observée hors ligne (`EAI_AGAIN`). Aucune option trouvée. Lecture seule, réseau sortant (R05) |
| `projects.searchRemote` (`operator.write`) | Aucune option. Inchangé, réévaluation en T5 (R20) |
| `POST /tools/invoke` (jeton partagé) | Inchangé : le jeton reste hors de portée des outils et du navigateur quotidien (R18) |
| Téléversements, Control UI en production | T3 (T-13) et T6 |

## 6. Tests

- `tests/test_openclaw_config.py` : les huit valeurs du §2 dans le patch de production.
- `tests/test_gateway_guard.py` : un toolkit actif passe ; chaque cas sans hook est refusé (désactivé, non chargé, permission absente ou non booléenne, toolkit absent, réponse malformée). Attente d'un Gateway qui démarre, échec fermé d'un Gateway muet, appel CLI et erreurs, sortie JSON, ligne `ExecStartPost` et délai de démarrage.
- `tests/test_native_surfaces_check.py` : lecture de la table de scopes, inspection des gardes de favicons, chaque condition manquante fait échouer son verdict, et la preuve committée est complète et sans secret.

## 7. Reproduction

Mêmes préconditions que T2a (rapport T2a §7). Commande :

```bash
unshare --net -- bash -c 'ip link set lo up; exec setpriv --reuid g05probe --regid g05probe --clear-groups --no-new-privs env -i HOME="$1/home" LANG=C.UTF-8 PATH="$1/root/staged/node_modules/.bin:$1/node/bin:$1/venv/bin:/usr/bin:/bin" OPENCLAW_SCHEMA_PARALLEL_PATH="$1/root/staged/node_modules/@openclaw/parallel-plugin" PLAYWRIGHT_BROWSERS_PATH=/opt/pw-browsers "$1/venv/bin/python" scripts/validation/check_native_surfaces.py --output "$1/surfaces-report.json" --playwright /opt/node-tools/node_modules/playwright' bash /var/tmp/g05-ca571
```

Sans `--playwright`, les deux essais navigateur sont `NOT_RUN` et leurs verdicts absents. Code de sortie 0 si tous les verdicts sont PASS.

## 8. Limites

- Inférence simulée ; aucune mesure sur le poste Fedora. Le garde `ExecStartPost` n'a pas été exercé sous systemd : il est testé comme module et mesuré contre un Gateway réel.
- Les favicons et aperçus ne sont prouvés désactivés que par inspection du code livré.
- `customPlugins`, `cliAgents`, `communityInvite` et `sshVerify` : configuration acceptée, effet non observable dans ce profil.
- Le garde ne couvre pas une désactivation à chaud du toolkit par un administrateur (§3) ; R03 reste ouvert (§4).
- Les essais navigateur dépendent du libellé « Connected » et de l'écran de saisie du secret de la Control UI 2026.12.7.

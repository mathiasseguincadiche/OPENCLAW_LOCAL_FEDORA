# Registre des décisions d'architecture

Ce registre consigne les décisions d'architecture prises par Mathias et les composants qu'elles introduisent. Pour chacun, il indique les dépendances, les versions, la maintenance, la sauvegarde et la reprise. L'étude de référence est l'[ADR-G05-001](ARCHITECTURE_TRANSITION_OPENCLAW.md). Les preuves sont dans [docs/validation](validation/README.md).

Statuts employés :
- **décidée** : choix de Mathias, à ne plus rediscuter sauf impossibilité technique démontrée ;
- **en vigueur** : intégrée au code de production du dépôt ;
- **démontrée** : prouvée sur le candidat avec des données synthétiques, non intégrée ;
- **à décider** : arbitrage attendu.

## D-G05-R04 — Accès conversationnel des hooks (décidée le 21 décembre 2026, en vigueur)

`plugins.entries.clawfedora-toolkit.hooks.allowConversationAccess: true`, pour le toolkit seulement. Le hook `before_agent_run` voit ainsi chaque tour (G05-T2a, [rapport](validation/G05_T2A_NATIVE_ADMISSION.md)).

## D-G05-R03 — Usage quotidien de la Control UI native (décidée, intégrée en lot T6a, PR #587)

**Décision, texte exact :**

> « Option C validée par Mathias : utilisation quotidienne de la Control UI native OpenClaw, avec authentification exclusivement locale et séparation effective des privilèges entre identité quotidienne et identité administrateur. »

Les options A (pas d'usage quotidien de la Control UI) et B (Control UI administrateur au quotidien) sont écartées.

**État au 26 décembre 2026 : intégrée en lot T6a, désactivée par défaut** ([D-G05-T6A-01](#d-g05-t6a-01--relais-local-de-la-control-ui-en-vigueur-pr-587)). Ce qui suit est le constat du 21 décembre. Rapport : [G05-T2b §4](validation/G05_T2B_NATIVE_SURFACES.md).

Faits mesurés sur OpenClaw 2026.12.7 avec des données synthétiques :

1. **Mode jeton (actuel).** Un navigateur limité n'est pas durable.
   - Le code d'appairage `openclaw qr --limited` donne au premier accès les scopes réduits.
   - La reconnexion suivante est refusée (`AUTH_DEVICE_TOKEN_MISMATCH`) : le Gateway n'accepte les jetons d'appareil d'un navigateur qu'émis sous authentification par secret partagé.
   - La saisie du secret partagé réémet l'administration.
2. **Mode `trusted-proxy` natif avec un proxy sur le même hôte (boucle locale).** Ce mode est rejeté.
   - Sans `allowLoopback`, un proxy local est refusé.
   - Avec `allowLoopback`, n'importe quel processus local, y compris un outil d'agent, obtient `operator.admin` en envoyant l'en-tête d'identité, **sans aucun secret**.
3. **Mode `trusted-proxy` avec un proxy isolé dans son propre espace de noms réseau.** Ce mode est conforme sur le candidat.
   - Le Gateway ne fait confiance qu'à l'adresse du proxy (`trustedProxies`), joignable par un lien veth privé.
   - Un en-tête d'identité envoyé directement au Gateway, par veth ou par boucle locale, est refusé à la connexion.
   - Le proxy exige une authentification par port d'identité et remplace les en-têtes du client.
   - Le navigateur quotidien réel (Chromium et Control UI) obtient `operator.read`, `operator.write`, `operator.approvals` et `operator.questions`. Il n'a pas `operator.admin`, même après rechargement et après redémarrage du Gateway.
   - `config.patch`, `update.run` et `device.pair.list` sont refusés à l'identité quotidienne. Les tours passent par l'admission.
   - L'identité administrateur, sur un autre port et avec d'autres identifiants, obtient `operator.admin`.
   - Le chemin par mot de passe en boucle locale du worker et de la CLI est conservé.

La preuve a été faite avec un **proxy de substitution de test** (`scripts/validation/native_probe/identity_proxy.py`), jamais installé.

**Composants d'une intégration de production** (liste établie en T2b ; réalisation et écarts : D-G05-T6A-01) :

| Composant | Rôle | Dépendance et version | Décision nécessaire |
| --- | --- | --- | --- |
| Proxy authentifiant local | Deux ports (quotidien, administrateur), authentification HTTP Basic à mots de passe hachés, en-têtes d'identité retirés puis réécrits, WebSocket | Nouveau paquet Fedora (par exemple `caddy`, version du dépôt Fedora 45 à épingler), ou un module Python local à maintenir | Ajout de dépendance ; choix du composant |
| Espace de noms réseau du proxy et lien veth | Seul pair de confiance du Gateway, inaccessible aux autres processus du compte | Outils `iproute2` déjà présents ; unité système root au démarrage | Configuration réseau privilégiée au démarrage |
| Règle de pare-feu | Le réseau local ne doit pas joindre l'adresse veth de l'hôte (modèle d'hôte faible de Linux ; le profil firewalld FedoraWorkstation ouvre 1025-65535) | firewalld | Modification du pare-feu |
| Bascule d'authentification du Gateway | `trusted-proxy` avec mot de passe pour les appelants locaux (worker, CLI, TUI) | Aucune | Le flux SSE de l'Atelier (`native_stream.py`) exige aujourd'hui le mode jeton : à adapter ; le worker et la CLI passent au mot de passe |
| SELinux | Contexte du proxy et de son port | Politique à écrire ou à vérifier | Qualification sur le poste |

Résidus connus, même après intégration :
- La TUI et la CLI restent administrateur. Elles se connectent en boucle locale avec le mot de passe local.
- Le mot de passe du Gateway est lisible par le compte Unix, comme le jeton aujourd'hui. Le modèle de menace ne s'étend pas au compte Unix lui-même (CA-572).

**Ce qui est en vigueur dès maintenant**, indépendamment de l'intégration :
- la porte d'inférence (D-G05-T2B-01) ;
- les neutralisations du §5.1 ;
- l'appairage local silencieux désactivé.

## D-G05-T2B-01 — Porte d'inférence fermée par défaut (en vigueur, PR #573)

Le Gateway n'atteint plus Ollama directement. Son unique fournisseur pointe sur `127.0.0.1:11435`, le service utilisateur `clawfedora-inference-gate`, qui relaie vers Ollama (`127.0.0.1:11434`) une génération seulement si :
- exactement un tour admis par le hook T2a est en cours ;
- son détenteur est vivant et tient `state/worker.lock` (lu dans `/proc/locks`) ;
- **la connexion appartient au propriétaire du tour** (CA-573-04) : le processus qui a demandé l'admission (Gateway ou CLI `--local`), vivant et non remplacé (même date de démarrage), détient la socket qui appelle la porte, d'après `/proc/net/tcp*` et `/proc/<pid>/fd` ;
- le modèle demandé est celui du tour ;
- **aucune génération précédente n'est active ou incertaine** (CA-573-05) : chaque génération relayée a son propre registre `inflight-*.json` (type `upstream`), retiré seulement à la fin complète du flux amont, ou après l'arrêt attesté d'Ollama si le client part avant la fin, y compris avant les en-têtes. Ce registre bloque aussi le worker, la maintenance et le profil jeux, comme un tour T2a.

**Atomicité et récupération (CA-573-07/08).** Le registre `upstream` est publié sous un bail noyau (`flock`) **avant** une seconde vérification complète de la décision ; rien n'est envoyé à Ollama sans elle. Tout preneur de `worker.lock` lit les registres après son `flock` : soit il voit le registre et refuse, soit il tient le verrou et la seconde vérification refuse. La porte garde le bail tant qu'elle peut envoyer ou attendre la requête (`active`, `draining`) ; la récupération T2a refuse un registre sous bail, quel que soit `/api/ps`, et le garde jusqu'au retrait.

**Même tour, aucun reste (CA-573-09/10).** Le tour est épinglé à l'acceptation de la connexion ; les deux vérifications exigent ce tour précis. Toute exception avant le relais retire le registre et rend le bail. Résidu : la porte ne peut pas reconnaître une connexion que le Gateway ouvrirait pour un tour terminé **après** l'admission du suivant ; OpenClaw n'envoie aucun identifiant de tour à Ollama.

**Routage exclusif (CA-573-06).** Une configuration qui contourne la porte est refusée à trois moments : avant le démarrage du Gateway (`ExecStartPre`), après son démarrage (garde `ExecStartPost`) et à chaque tour (helper d'admission, qui relit la configuration en vigueur, donc après un `config.patch`). Sont refusés : un autre fournisseur, une `baseUrl` autre que la porte, une adresse `:11434` où que ce soit, une API divergente, un modèle d'agent hors `ollama/`, un catalogue fusionné, un plugin hors du périmètre géré.

| Élément | Valeur |
| --- | --- |
| Code | `src/clawfedora/inference_gate.py` (bibliothèque standard Python, aucune dépendance) |
| Unité | `~/.config/systemd/user/clawfedora-inference-gate.service`, écrite par `11_daily_profile.sh configure-gateway`. `PartOf=openclaw-gateway.service` ; le Gateway a `Requires=` et `After=` sur elle |
| Versions | Aucune version tierce ; suit le dépôt |
| État et sauvegarde | Aucun état propre. Elle lit `state/admission/inflight-*.json` et `state/worker.lock`, déjà couverts par les sauvegardes du runtime. Rien à sauvegarder en plus |
| Journal | Une ligne JSON par décision dans le journal de l'unité (`journalctl --user -u clawfedora-inference-gate`) : route, décision, motif. Jamais de prompt |
| Panne | Porte arrêtée : aucune inférence par le Gateway (échec fermé, message « Ollama isn't responding »). Les chemins directs du worker vers Ollama (vision locale, cycle de vie des modèles) ne passent pas par elle et restent sous `worker.lock` |
| Reprise | `systemctl --user restart clawfedora-inference-gate openclaw-gateway`. Une fin de tour incertaine (registre laissé, détenteur disparu) est refusée par la porte comme par T2a : reprise par la procédure T2a (`native_admission`). Une génération interrompue dont l'arrêt n'a pas pu être attesté (Ollama garde le modèle chargé au-delà de 90 s) laisse un registre `upstream` à l'état `uncertain` : même procédure, qui exige qu'Ollama n'ait plus de modèle chargé. Au démarrage, la porte solde les registres `upstream` d'une instance précédente disparue, par attestation seulement |
| Effet de bord | Pour arrêter une génération interrompue, la porte demande à Ollama de décharger le modèle (`keep_alive: 0`). Le tour suivant recharge le modèle : latence supplémentaire, à mesurer sur le poste |
| Maintenance | Les tests `tests/test_inference_gate.py` et le contrôle candidat (`check_native_surfaces.py`) couvrent chaque route et chaque cas de refus. À rejouer à chaque changement de version d'OpenClaw, car le fournisseur et ses routes peuvent changer |

## D-G05-T2B-02 — Aucun appel automatique au catalogue de modèles (en vigueur, PR #573)

`models.catalogRefresh.enabled: false` : réglage amont documenté. Sans lui, le Gateway interroge `catalog.openclaw.ai` au démarrage puis toutes les six heures (mesuré). Les modèles locaux sont déclarés dans la configuration : rien n'est perdu.

## D-G05-T2B-03 — Garde de démarrage local (en vigueur, PR #573)

`clawfedora.gateway_guard` ne fait plus aucun appel RPC ni réseau. Il vérifie localement :
- avant le démarrage (`ExecStartPre --before-start`), le routage exclusif par la porte (CA-573-06) ;
- après le démarrage (`ExecStartPost`), la configuration du toolkit, le même routage et l'attestation d'enregistrement du hook, écrite par le processus du Gateway (`state/toolkit/hook-<pid>.json`).

Le périmètre de plugins géré comprend `skill-workshop`, plugin fourni avec le candidat, activé par défaut, qui ne déclare qu'un outil et aucun fournisseur : le Gateway l'ajoute lui-même à `plugins.allow` au démarrage (mesuré sur 2026.12.7). Son mode autonome amont (apprentissage de compétences en arrière-plan) n'est ni modifié ni évalué par ce lot. **Remplacé le 26 décembre 2026 :** le module est coupé et sorti du périmètre (voir la fin du registre).

C'est une défense complémentaire : la porte d'inférence est le contrôle.

## D-G05-T3-01 — Une conversation native, un projet (en vigueur, PR #580)

Une personne rattache une conversation à un projet avec `/projet <id>`. Le modèle ne choisit jamais le projet. Le rattachement dure autant que la conversation, y compris après `/new` ; une copie n'accepte que le projet exact de sa source exacte. Un premier rattachement exige une conversation dont l'historique OpenClaw est démontré vierge (CA-580). Hors d'un tour du worker, un rôle ne lit que ses propres documents et le projet rattaché. [Rapport](validation/G05_T3_PROJECTS_READ.md).

| Élément | Valeur |
| --- | --- |
| Code | `src/clawfedora/session_projects.py`, toolkit ≥ 0.7.0 ; aucune dépendance ni service |
| État et sauvegarde | `state/session-projects/<empreinte>.json` (0600), un fichier par conversation. Perdu : la conversation ne lit plus rien et n'accepte plus aucun projet ; en ouvrir une nouvelle |
| Reprise | Fichier altéré : lecture refusée. Rouvrir une conversation et rattacher |
| Maintenance | Rejouer `check_native_projects.py` à chaque version d'OpenClaw : la conservation de l'identifiant et de l'historique par `/new`, la marque de copie (`forkSource`) et la forme des événements de session sont des faits amont. Un changement de forme produit un refus, pas une ouverture |

## D-G05-T3-02 — Pièces jointes natives : fermées temporairement (décidée par Mathias, 24 décembre 2026)

`gateway.uploads.enabled: false` est maintenu en T3. Ce n'est pas définitif : fichiers, documents, captures et images joints depuis la Control UI sont une capacité importante de la cible. Leur intégration sécurisée est le lot **T5b** de l'[ADR](ARCHITECTURE_TRANSITION_OPENCLAW.md), exigé avant T6. Aucune réouverture brute sans qualification. Suite : D-G05-T5B-01.

## D-G05-T3-03 — Compaction native : refus conservé (décidée par Mathias, 24 décembre 2026)

`/compact` reste refusé par la porte T2b. Sa qualification est le lot **T5c** de l'ADR, exigé avant T6 : les conversations longues et la reprise de projets sont des usages essentiels. Suite : D-G05-T5C-01.

## D-G05-T4A-01 — La mission se conduit par commandes humaines (en vigueur, PR #581)

Créer, approuver, lancer, arrêter, reprendre et livrer sont des commandes tapées par une personne, jamais des outils d'un modèle. Une approbation est un code à usage unique lié au projet exact (identifiant et date de création), à son état et au contenu, montré en entier avant le code. Un traitement long est un processus détaché, un seul à la fois, jamais relancé tout seul. [Rapport](validation/G05_T4A_MISSIONS.md).

| Élément | Valeur |
| --- | --- |
| Code | `src/clawfedora/native_missions.py`, toolkit 0.8.0 ; aucune dépendance ni service |
| État et sauvegarde | `state/native-missions/<projet>.json` (0600) : dernier traitement. Sauvegardé avec `state`. Perdu : `/projet` n'affiche plus ce dernier traitement, le projet est intact. Les codes en attente ne sont jamais sauvegardés |
| Reprise | Traitement interrompu : retaper la commande affichée. Fin incertaine d'un tour : récupération T2a |
| Maintenance | Rejouer `check_native_missions.py` à chaque version d'OpenClaw |

## D-G05-T4B-01 — L'historique de l'Atelier est archivé, jamais importé (en vigueur, PR #582)

Les discussions de l'Atelier deviennent une archive en lecture seule, copie exacte et page lisible. Elles n'entrent pas dans les conversations OpenClaw : leur projet n'y est connu que par son nom. Rien n'est supprimé ; le retrait de l'Atelier (T6) exige `READY`. [Rapport](validation/G05_T4B_DIALOGUES.md).

| Élément | Valeur |
| --- | --- |
| Code | `src/clawfedora/atelier_history.py` ; aucune dépendance ni service |
| État et sauvegarde | `state/atelier-archive` (0700, fichiers 0400), sauvegardé avec `state`. Verrou `state/atelier-history.lock`, sans contenu |
| Reprise | Relancer l'export. Archive altérée : refusée et nommée, l'original reste la référence |
| Maintenance | Rejouer `check_native_dialogues.py` à chaque version d'OpenClaw : la fin d'un message (`stopReason`), les liens laissés dans `state/openclaw` et le comportement de la TUI sont des faits amont |

## D-G05-T5A-01 — Aucune reprise automatique de l'accès GitHub par le Gateway (appliquée, lot T5a, fusionné avec la PR #583)

`gateway.github` désigne `127.0.0.1`. Sans cela, OpenClaw prend la connexion personnelle de `gh`, cherche et clone sur GitHub. Risque résiduel ouvert (R07) : la connexion volontaire « Connect My GitHub » est refusée à `quotidien` depuis R18, mais ni fermée ni qualifiée pour `admin` ; la fermeture intégrale n'est pas démontrée. Les documents, propositions et fichiers se gèrent par des commandes locales tapées par une personne. [Rapport](validation/G05_T5A_INTEGRATIONS.md).

| Élément | Valeur |
| --- | --- |
| Code | `openclaw_config.py`, `src/clawfedora/native_integrations.py`, toolkit 0.10.0 ; aucune dépendance ni service |
| État et sauvegarde | `state/chat-files` (0700) : copies vérifiées, sauvegardées avec `state`. Propositions : dans le projet |
| Reprise | Copie perdue : retaper `/fichiers <n>` |
| Retour arrière | Retirer `gateway.github` rouvre la recherche, les clones et la connexion `gh` : à ne faire que sur décision |
| Maintenance | Rejouer `check_native_integrations.py` à chaque version d'OpenClaw : le sens de `gateway.github` et la forme des résultats d'outil sont des faits amont |

## D-G05-T5B-01 — Pièces jointes natives, filtrées par le toolkit (en vigueur, PR #584)

`gateway.uploads.enabled` passe à `true`. La fusion de la PR par Mathias a valu décision de réouverture. OpenClaw ne contrôle rien : le toolkit transmet les images aux seuls modèles qui les lisent, remet les fichiers de `/joindre` au projet rattaché et refuse le reste sans le lire. [Rapport](validation/G05_T5B_PIECES_JOINTES.md).

| Élément | Valeur |
| --- | --- |
| Code | `src/clawfedora/native_attachments.py`, toolkit 0.11.0, `openclaw_config.py` ; aucune dépendance ni service |
| État et sauvegarde | Fichiers reçus : dans le projet. Copie d'OpenClaw : `state/openclaw/media/inbound`, jamais supprimée automatiquement |
| Reprise | `/joindre` refusé : rien n'a changé, joindre de nouveau |
| Retour arrière | `uploads.enabled: false` ferme tout ; les fichiers déjà reçus restent dans leur projet |
| Maintenance | Rejouer `check_native_attachments.py` à chaque version d'OpenClaw : l'ordre des hooks, la forme de l'annonce des fichiers et le conflit d'historique sont des faits amont |

## D-G05-T5C-01 — Compaction native admise comme une réponse (en vigueur, PR #585)

OpenClaw garde son résumeur. Hors d'une réponse, le toolkit demande une admission bornée : même verrou, mêmes contrôles, aucun outil. La fusion de la PR par Mathias vaut décision d'activation et met fin à D-G05-T3-03. Écarté : un résumeur propre au projet (`registerCompactionProvider`), qui ne connaît pas la conversation et perd le contrôle de qualité d'OpenClaw. [Rapport](validation/G05_T5C_COMPACTION.md).

| Élément | Valeur |
| --- | --- |
| Code | `native_admission.py`, `inference_gate.py`, toolkit 0.12.0 ; aucune dépendance ni service |
| État et sauvegarde | Résumé et messages d'origine : dans la conversation OpenClaw, sauvegardée avec `state` |
| Reprise | Compaction échouée : rien n'a changé, recommencer `/compact` |
| Retour arrière | Retirer les deux hooks : `/compact` est de nouveau refusé, historique intact |
| Maintenance | Rejouer `check_native_compaction.py` à chaque version d'OpenClaw : l'annonce des compactions et leur silence en cas d'échec sont des faits amont |

## D-G05-T5D-01 — Jetons GitHub et Notion lus par un processus détaché (en vigueur, PR #586)

Décision de Mathias du 26 décembre 2026 : le jeton est lu par un programme séparé, au moment d'une opération approuvée. Le Gateway et les modèles ne le reçoivent pas. Le traitement détaché de T4a sert de programme séparé : aucun nouveau service. Étendu aux lectures, qui exigent aussi un jeton : appliqué ainsi dans le lot T5d, fusionné. Écarté : le jeton dans l'environnement du Gateway, ou des écritures hors conversation seulement. [Rapport](validation/G05_T5D_GITHUB_NOTION.md).

| Élément | Valeur |
| --- | --- |
| Code | `native_remote.py`, `remote_tokens.py`, `27_remote_tokens.sh`, toolkit 0.13.0 ; aucune dépendance ni service |
| État et sauvegarde | Jetons : `state/remote-tokens`, jamais sauvegardés. Comparaisons Notion : `state/native-remote`. Reçus : dans le projet |
| Reprise | Aucune relance. Contrôler GitHub ou Notion, puis préparer une nouvelle opération |
| Retour arrière | `27_remote_tokens.sh remove NOM` ferme l'opération ; révoquer aussi le jeton chez GitHub ou Notion |
| Maintenance | Rejouer `check_native_remote.py` à chaque version d'OpenClaw : une compétence amont du même nom prendrait la commande |

## D-G05-T6A-01 — Relais local de la Control UI (en vigueur, PR #587)

Décisions de Mathias du 26 décembre 2026 : le relais d'abord, dans sa propre PR, désactivé par défaut ; composant : Caddy, du dépôt Fedora. Les mots de passe sont vérifiés par Caddy, seul dans un réseau privé. Écarté : un module Python maison à maintenir, ou `allowLoopback`. [Rapport](validation/G05_T6A_RELAIS.md).

| Élément | Valeur |
| --- | --- |
| Code | `relay.py`, `config/relay/`, `28_relay.sh`, `lib/relay.sh` |
| Dépendance | Paquet Fedora `caddy`, installé à l'activation seulement, mis à jour par Fedora, non épinglé |
| Écarts avec la liste de T2b | Le Gateway reste en boucle locale : une règle propre au lien privé remplace `bind: custom` et la modification de firewalld. Une adresse par identité, et non un port |
| État et sauvegarde | Empreintes des mots de passe : `/etc/clawfedora-relay`, jamais sauvegardées. Mot de passe local du Gateway : configuration OpenClaw, comme le jeton avant lui |
| Reprise | `28_relay.sh disable --apply` peut être relancé après un échec |
| Retour arrière | La même commande : nouveau jeton, services, règle et étiquettes retirés ; données et paquet Caddy conservés |
| Maintenance | Rejouer `check_native_relay.py` à chaque version d'OpenClaw : deux comportements amont sont contournés par des étapes explicites (rapport §4) |

## D-G05-T6-02 — Fonctions GitHub et Notion hors conversation (décidée le 26 décembre 2026)

Création de dépôt, protections, lots de blocs, texte mis en forme, tableaux et images Notion restent en ligne de commande. Aucun lot supplémentaire.

## D-G05-T6B-01 — OpenClaw seul au quotidien, réversible (en vigueur, PR #588)

Une commande choisit l'interface de tous les jours. L'Atelier reste le défaut ; il est arrêté, jamais supprimé. [Rapport](validation/G05_T6B_BASCULE.md).

| Point | Choix |
| --- | --- |
| Code | `daily_surface.py`, `29_bascule.sh`, `lib/bascule.sh` |
| Préalable | Relais actif (R03) et archive des discussions `READY` (D-G05-T4B-01) |
| Une seule interface | L'Atelier refuse de démarrer, l'API `chatCompletions` reste fermée |
| Retour | `bascule-disable --apply`, sans suppression de données |
| Écarté | Supprimer l'Atelier dans le même lot : plus de retour arrière, et des fonctions sans équivalent (rapport §5) |

## G05 — Choix avant l'installation (acceptés par Mathias le 26 décembre 2026)

Mesures et raisons : [dossier OpenClaw](validation/G05_DOSSIER_OPENCLAW.md).

| Sujet | Décision |
| --- | --- |
| Version d'OpenClaw | **2026.12.21**, demandée par Mathias le 26 décembre 2026 : garder la base et profiter des nouvelles versions. Remplace le choix du matin (2026.12.7). [Rapport](validation/G05_MISE_A_JOUR_2026_12_21.md) |
| Node | Celui de Fedora 45 (24.22.3 mesuré). OpenClaw 2026.12.21 conseille 24.24.0 (correctifs Node du 9 décembre) et l'affiche à chaque commande : faire `sudo dnf upgrade` avant l'installation et prendre la version proposée. Aucun Node hors de Fedora |
| Candidat OpenClaw 2026.12.21 | Approuvé par Mathias le 26 décembre 2026, pour le seul brouillon `untagged-6e555e54750b7cd35ad9`. Un autre verrou redemande une approbation : après la [reconstruction npm](audits/2026-12-29/README.md), Mathias approuve le seul brouillon `untagged-75ba358934d24b1abb6a` en fusionnant sa PR. Depuis la [reconstruction du 31 décembre](audits/2026-12-31/README.md), ce brouillon n'est plus accepté : Mathias approuve le seul brouillon `untagged-ac46f473f6fe4a9e2645` en fusionnant sa PR. Installation sur le poste : `NOT_RUN` |
| Module amont `skill-workshop` | Coupé : `enabled: false` dans la configuration, et refus de démarrer s'il revient |
| Catalogue ClawHub au démarrage | Lecture publique acceptée comme résidu documenté, à revoir à la prochaine mise à jour |

## D-G11 — Gestion des changements (décidée le 27 décembre 2026, non réalisée)

Mathias valide l'orientation de l'[étude G11-0](ARCHITECTURE_G11_GESTION_CHANGEMENTS.md) : un dossier de changement local, une seule commande `/changement`, des lots G11-1 à G11-5, sans agent, modèle, service ni dépendance de plus. Les corrections CA-600-01 à 03 sont validées dans leur principe après contre-audit. Aucun code.

| N° | Décision |
| --- | --- |
| D1 (révisée) | **Finir le logiciel avant de toucher au PC.** Développement, qualification logicielle, audit, répétition générale et gel du candidat d'abord. La réception physique E00 vient en dernier et ne bloque plus aucune fusion. [Ordre complet](PROGRAMME_CLAWFEDORA_EXCELLENCE.md#ordre-de-finalisation-décision-d1) |
| D2 | **Draw.io** pour les schémas d'architecture personnalisés, **SVG** pour la publication, PNG si le support l'exige. Un Mermaid existant est signalé, ni supprimé ni réécrit ; il reste permis là où il est déjà utile. Les agents n'en produisent pas : leur consigne ne change pas |
| D3 | **Carte d'OpsDesk en local** dans ClawFedora, dans les sauvegardes. Rien d'automatique dans son dépôt. Export volontaire possible |
| D4 | **Approbation groupée**, dans la seconde PR de G11-4 : aperçu complet, choix des opérations, ensemble exact, fraîcheur contrôlée, suivi par destination. Jamais une autorisation pour la suite |

**Ancienne D1, remplacée le même jour.** « Réception E00 d'abord, sur le candidat issu de la PR 599. Aucun code G11 fusionné avant E00. » Fusionnée avec la PR 600, elle n'est plus en vigueur. Motif de Mathias : le PC n'a pas encore Fedora, et le développement ne doit pas l'attendre. Conséquence : le candidat à recevoir ne sera plus celui de la PR 599, mais le candidat gelé à la fin des travaux.

**Plafond de lecture, option A (27 décembre 2026).** Pour juger un cas annoté, le plafond ne descend jamais sous le nombre de ses conséquences implicites lisibles. La règle ne sert qu'à la mesure : en usage réel, une limite range les résultats et n'en cache aucun. [Détail](validation/G11_1B_RESULTATS.md#critère-6--option-a).

Deux règles s'y ajoutent : une décision documentaire tombe quand sa source change, et l'analyse locale part seule après une livraison validée. Aucune ne permet de publier.

## D-NPM-1 — `minimatch` d'OpenClaw (décidée le 30 décembre 2026)

**Option A validée par Mathias** : garder l'OpenClaw officiel 2026.12.21 avec son `minimatch` 10.2.6, malgré deux avis modérés (GHSA-g3hv-75wg-m249 et GHSA-c859-jr93-m5j4). Imposer la version 11 casse sa lecture des fichiers systemd par motif.

- La décision vaut pour ces deux avis, dans la configuration actuelle de ClawFedora. Un nouvel avis demande une nouvelle décision.
- Elle est à revoir si la mémoire d'OpenClaw ou le transfert de fichiers sont activés, ou si OpenClaw change de version.
- Elle ne vaut pas approbation de l'archive : fusion, qualification et installation restent trois décisions à part.

[Exposition mesurée et options](audits/2026-12-29/README.md#exposition-mesurée--ca-612-01).

## D-NPM-2 — copies de `ws` embarquées dans OpenClaw (décidée le 31 décembre 2026)

**Maintien provisoire accepté par Mathias** : `playwright-core` 1.66.0 et `chrome-devtools-mcp` 1.12.0 contiennent chacun une copie de `ws` sans les correctifs de quatre avis élevés. Les corriger demanderait de modifier OpenClaw. L'outil `browser` reste refusé aux sept rôles.

L'accord ne couvre que ces deux composants, à ces versions. Il est à revoir avant l'installation physique et à tout changement d'OpenClaw, de ces composants ou des permissions. [Détail, preuves et limites](audits/2026-12-31/README.md#risque-accepté--deux-copies-de-ws-embarquées-dans-openclaw).

## À décider

| Sujet | Constat | Options |
| --- | --- | --- |
| Retrait définitif de l'Atelier | Préparé et réversible (T6b). Reste seul à offrir : profil d'accompagnement, reprise d'une revue d'image, page des mesures, éditions riches de Notion | GO de Mathias après usage réel ; pour chaque fonction, la remplacer ou l'abandonner |
| `check_native_*.py` en CI | Exige un changement de workflow | Décision de Mathias |
| D09 (G04-8) | Inchangé | Décision de Mathias |

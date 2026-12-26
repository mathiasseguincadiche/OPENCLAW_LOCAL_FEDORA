# G05-T2b — Neutralisations, inférence fermée par défaut et identités quotidienne et administrateur

Ce lot est la seconde PR de T2 ([ADR §8](../ARCHITECTURE_TRANSITION_OPENCLAW.md)). Après la contre-expertise de la PR #573, il couvre :
- les **neutralisations** du §5.1 (§2) ;
- **CA-573-01** : une **porte d'inférence fermée par défaut** entre le Gateway et Ollama, de sorte qu'aucune génération n'a lieu sans un tour admis par T2a, quel que soit l'état du toolkit (§3) ;
- **CA-573-02** : un **garde de démarrage local**, sans RPC ni réseau, et un démarrage hors ligne sans appel au catalogue de modèles (§4) ;
- **CA-573-03** : l'**option C** décidée par Mathias pour R03, étudiée puis prototypée sur le candidat (§5) ;
- **CA-573-04/05/06** (second contre-audit) : une porte **liée au propriétaire du tour**, une génération amont **suivie, drainée et attestée** même interrompue avant les en-têtes, et un **routage exclusif** par la porte, vérifié avant le démarrage, après et à chaque tour (§3.6 à §3.9) ;
- **CA-573-07/08** (troisième contre-audit) : une **admission atomique** (registre publié puis décision vérifiée à nouveau avant tout envoi) et une **récupération qui ne prend jamais une requête qu'une porte peut encore envoyer**, grâce à un bail noyau sur le registre ; inférences annexes du même Gateway mesurées (§3.10) ;
- **CA-573-09/10** (quatrième contre-audit) : les deux vérifications portent sur **exactement le même tour**, épinglé à l'acceptation de la connexion, et **aucune exception avant le relais** ne laisse un registre ou un bail (§3.11) ;
- la **matrice des surfaces** lue dans le candidat (§6).

L'admission commune T2a est inchangée. Elle est rejouée intégralement à travers la porte (§3.4).

**Résultat principal.**
- **CA-573-01.** Dans chaque défaillance du toolkit testée (6 variantes), sur 5 surfaces, et porte arrêtée : 0 requête modèle. Le refus est explicite pour l'utilisateur. Le témoin légitime passe.
- **CA-573-02.** Le garde n'émet plus aucune requête réseau. Le Gateway démarre hors ligne sans interroger le catalogue de modèles.
- **Résidu amont documenté.** Avec la Control UI active, le Gateway lit une fois le flux public de plugins `clawhub.ai`, et aucun réglage ne le coupe (§4.3).
- **CA-573-03.** L'option C est **conforme sur le candidat** avec un proxy isolé dans son propre espace de noms réseau (13 verdicts, Chromium réel). Son **intégration de production n'est pas réalisée** : elle demande quatre décisions d'infrastructure (§5.4). R03 n'est **pas résolu en production**.
- **CA-573-04.** Pendant un tour admis, une requête d'un autre processus pour le même modèle est refusée et n'atteint pas Ollama ; après un plantage puis un redémarrage du Gateway, le registre laissé n'admet rien, même falsifié de trois façons (mesuré).
- **CA-573-05.** Un arrêt avant les premiers octets d'Ollama ferme la requête amont, puis la porte attend l'arrêt attesté du modèle. Pendant ce drainage, aucun tour, aucune maintenance, aucun mode jeux. Sur tout le contrôle : une seule génération à la fois (mesuré).
- **CA-573-07.** Une fin de tour suivie d'une prise de `worker.lock` par la maintenance pendant la transition ne laisse passer aucune génération (essais déterministes en CI). **CA-573-08.** La récupération est refusée tant que la porte tient le bail de sa requête (active, en drainage), même avec `/api/ps` vide (CI et candidat).
- **CA-573-09.** Une requête reçue pendant le tour A, ou avant tout tour, est refusée si le tour B est admis entre-temps, même Gateway et même modèle (essais déterministes en CI). **CA-573-10.** Toute erreur entre la publication du registre et le relais retire le registre et rend le bail ; rien n'est envoyé (CI).
- **CA-573-06.** Deux configurations qui contournent la porte sont refusées avant le démarrage, après et à chaque tour ; un `config.patch` administrateur qui envoie le fournisseur directement à Ollama est refusé au tour suivant ; dans le périmètre géré, Ollama ne reçoit de génération que de la porte (mesuré).

## 1. Niveau de preuve

| Élément | Valeur |
| --- | --- |
| Implémenté | `src/clawfedora/inference_gate.py` (porte liée au propriétaire, registre `upstream`, drainage attesté, réconciliation au démarrage), unité `clawfedora-inference-gate` et dépendance `Requires=`/`After=` du Gateway, `ExecStartPre --before-start` (`scripts/linux/11_daily_profile.sh`), fournisseur du Gateway vers la porte et `models.catalogRefresh.enabled: false` (`src/clawfedora/openclaw_config.py`), garde local et routage exclusif `src/clawfedora/gateway_guard.py`, contrôle du routage à chaque tour et récupération des registres `upstream` (`src/clawfedora/native_admission.py`), attestation du hook dans `plugins/clawfedora-toolkit/index.mjs`, neutralisations du §2 |
| Testé automatiquement (CI) | `tests/test_inference_gate.py`, `tests/test_gateway_guard.py`, `tests/test_native_admission.py`, `tests/test_openclaw_config.py`, `tests/test_native_surfaces_check.py`, `tests/test_native_identity_check.py`, `tests/test_linux_scripts.py` ; `check_prompt_size.py` (job candidat de la CI) passe désormais par la vraie porte |
| Démontré sur le candidat, données synthétiques | Candidat npm/tar8 versionné (verrou `81342255…`, reconstruit le 22 décembre 2026 : G-SEC-1 et G-SEC-2 ; `deployment_approved: false`, la vérification ne dépend pas de ce champ), OpenClaw 2026.12.7, Gateways jetables, utilisateur non root, faux Ollama épinglé derrière la vraie porte, Chromium par Playwright. Surfaces : 32 verdicts sur 32. Identités : 13 sur 13. Admission T2a rejouée à travers la porte : 19 sur 19. Les trois preuves ont été rejouées le 23 décembre 2026 sur ce candidat avec la porte corrigée (CA-573-09/10) : verdicts identiques ; seuls changent les identifiants aléatoires, les numéros de processus, les durées et les empreintes du candidat |
| Preuves brutes | [surfaces-report.json](evidence-g05-t2b/surfaces-report.json) (SHA-256 `76de28dacd2eb6a78688e8a5535649d7c791c51cefe2d92532c1426a63b85988`) ; [identity-report.json](evidence-g05-t2b/identity-report.json) (SHA-256 `94d73796aa540b8abcb1639e10a59b22de20a06799e7bd5a41723db330e91570`) ; [admission-gated-report.json](evidence-g05-t2b/admission-gated-report.json) (SHA-256 `b919f6eda7c8e0ce5c37cbcf12e580d12a2215fff32a38cb1233dc16634cc064`) |
| Inférence | **Simulée**. Aucun modèle, aucun GPU |
| À qualifier sur le poste physique | Porte et garde sous systemd, ordre de démarrage, SELinux, intégration de l'option C, déchargement réel par Ollama après une interruption et son délai, latence de rechargement du modèle. Le verdict du poste reste `NOT_END_TO_END_QUALIFIED` |

Les mesures ont été prises dans le conteneur cloud de développement. Les contrôles `check_native_*.py` ne sont pas ajoutés à la CI, car cela modifierait un workflow (décision requise). Ils se rejouent avec les commandes du §8.

## 2. Neutralisations du §5.1

Toutes les valeurs sont **explicites** : le patch de configuration est une fusion, et omettre une clé laisserait la valeur précédente. `openclaw config validate` du candidat les accepte sans avertissement (`config_neutralisations_valid`).

| Clé | Défaut amont | Valeur | Preuve de l'effet |
| --- | --- | --- | --- |
| `gateway.terminal.enabled` | `true` : PTY de l'hôte, réservé à l'admin, qui **hérite de l'environnement du Gateway** | `false` | **Mesuré.** `terminal.open` refusé (« terminal is disabled ») ; aux défauts amont, le même appel ouvre un terminal (témoin) |
| `gateway.controlUi.experimental.templates` | `true` : ClawHub, création d'agents hors roster | `false` | **Mesuré.** `templates.add.plan` refusé (« Templates is disabled ») ; aux défauts amont, la même requête atteint la validation du projet (témoin) |
| `gateway.controlUi.automaticallyFetchFavicons` | `true` : favicons et aperçus de liens (réseau sortant, R05) | `false` | **Code livré inspecté, non mesuré.** Le garde `automaticallyFetchFavicons===false` est présent dans la route `link-favicon` et dans la RPC `controlUi.linkPreview` du candidat |
| `gateway.controlUi.experimental.customPlugins` | `true` : UI native de plugins, sans sandbox (R06) | `false` | Configuration seulement. Aucun plugin du profil n'a d'UI native |
| `gateway.cliAgents.enabled` | `true` | `false` | Configuration seulement |
| `gateway.controlUi.communityInvite` | `true` : carte avec liens externes | `false` | Configuration seulement (affichage) |
| `gateway.nodes.pairing.autoApproveLocal` | `true` : appairage local et élargissements de scopes silencieux | `false` | **Mesuré.** Un nouveau navigateur local qui saisit le secret reste **en attente d'approbation**. Aux défauts amont, il est appairé en silence avec les scopes d'administration (témoin) |
| `gateway.nodes.pairing.sshVerify` | `true` | `false` | Configuration seulement (aucun nœud) |
| `models.catalogRefresh.enabled` (CA-573-02) | `true` : `catalog.openclaw.ai` au démarrage puis toutes les 6 h | `false` | **Mesuré** (§4.2) |

## 3. CA-573-01 — Admission fermée par défaut

### 3.1 Constat

Sans le hook, le Gateway démarre quand même, et un tour atteint le modèle **sans aucune admission**. C'est le cas pour un toolkit désactivé, absent, en erreur au chargement ou privé de sa permission. Aucune option du candidat ne rend un plugin obligatoire. Le garde `ExecStartPost` de la première version de la PR laissait le Gateway joignable avant sa vérification, et n'observait pas un hook réellement fonctionnel.

Le contrôle témoin sans porte reproduit ce constat (`ungated_control_fails_open_upstream`) :

| Profil sans porte | Requêtes modèle | Admissions |
| --- | --- | --- |
| Toolkit désactivé | 6, sur les 5 surfaces | 0 |
| Toolkit en erreur au chargement | 6, sur les 5 surfaces | 0 |

### 3.2 Mécanisme

L'unique fournisseur du Gateway pointe sur la **porte d'inférence** (`127.0.0.1:11435`), un service utilisateur qui relaie vers Ollama (`127.0.0.1:11434`). Une requête de génération (`/api/chat`, `/api/generate`, `/api/embed`, `/api/embeddings`, `/v1/chat/completions`, `/v1/completions`, `/v1/embeddings`) est relayée seulement si les conditions suivantes sont réunies :
1. exactement un registre de tour `state/admission/inflight-*.json` existe et il est lisible. Le helper d'admission T2a l'écrit avant de répondre au hook et le retire à la fin attestée du tour ;
2. son détenteur est vivant ;
3. ce détenteur tient `state/worker.lock`, d'après `/proc/locks` ;
4. son propriétaire (le processus qui a lancé le helper : Gateway ou CLI `--local`) est vivant, avec la même date de démarrage, et **détient la socket qui appelle la porte** (CA-573-04, §3.6) ;
5. son modèle est celui de la requête, avec le fournisseur `ollama` ;
6. aucune génération précédente n'est active ou incertaine (CA-573-05, §3.7).

Les lectures de métadonnées (`/api/version`, `/api/tags`, `/api/ps`, `/api/show`) passent. Toute autre route est refusée (`/api/pull`, `/api/delete`, `/api/create`…). Le flux est relayé tel quel : la porte ne journalise jamais de prompt ou de réponse. Une déconnexion du client, à tout moment, ferme la connexion vers Ollama ; la porte attend ensuite l'arrêt attesté (§3.7).

Sans toolkit, avec un toolkit désactivé, en erreur, sans hook ou sans permission, aucun registre n'est jamais écrit : **toute génération est refusée**, quoi que fasse le Gateway. C'est aussi le cas :
- pendant un démarrage ou un redémarrage ;
- pour une fin de tour incertaine (registre laissé, détenteur disparu ou verrou relâché) ;
- si la porte elle-même est arrêtée, car le Gateway ne joint alors plus aucun modèle.

L'unité `clawfedora-inference-gate` est `PartOf=` du Gateway, et le Gateway la `Requires=` et la démarre avant lui (`After=`).

**Refus explicite.** La porte répond `400` avec le motif. Mesuré sur le candidat : OpenClaw affiche ce motif tel quel, « LLM request rejected: ClawFedora : génération refusée par la porte d'inférence : aucun tour admis en cours (hook d'admission absent ou inactif) ». Un `403` s'affichait comme un problème de connexion (« Couldn't sign in to the AI service »), un `409` déclenchait un repli et un `5xx` un message générique.

### 3.3 Mesures (contrôle des surfaces)

Chaque variante démarre un Gateway jetable avec la configuration de production, derrière la vraie porte. Le contrôle tente une inférence sur chacune des 5 surfaces : `openclaw agent` (CLI via Gateway), `POST /v1/chat/completions`, `chat.send`, `sessions.create` avec message, `sessions.send`.

| Variante | Requêtes modèle | Refus de la porte | Message CLI | Garde |
| --- | --- | --- | --- | --- |
| Toolkit désactivé | 0 | oui | Motif de la porte | Refus : désactivé |
| Toolkit absent (ni entrée, ni chemin) | 0 | oui | Motif de la porte | Refus : absent |
| Toolkit en erreur au chargement | 0 | oui | Motif de la porte | Refus : hook non attesté |
| Hook non enregistré (module modifié) | 0 | oui | Motif de la porte | Refus : module sans le hook |
| Permission `allowConversationAccess` retirée | 0 | oui | Motif de la porte | Refus : permission absente |
| Helper d'admission absent | 0 | oui | Refus du hook T2a (« contrôle d'admission indisponible ») | `admission_hook_active` (non détectable localement) |
| Porte arrêtée | 0 | — | « Ollama isn't responding » | `admission_hook_active` |
| Témoin : toolkit hors `plugins.allow` (chargé par chemin explicite) | 5, toutes admises et relayées | — | Réponse | `admission_hook_active` |

Autres mesures :
- **Appelants locaux.** Un processus local quelconque, outil d'agent compris, qui appelle directement la porte hors tour admis reçoit `400` avec le motif sur `/api/chat`, `/api/generate` et `/v1/chat/completions`, et `403` sur `/api/pull`. `/api/tags` reste ouvert, et Ollama ne reçoit rien (`gate_refuses_unadmitted_local_callers`).
- **Témoin légitime du profil de production.** `chat.send` est admis par le hook (`native`) et relayé par la porte (`daily_chat_witness_admitted`, `gate_admits_hooked_turns_witness`).

### 3.4 Protections de la PR #572 intactes

Le contrôle T2a complet (`check_native_admission.py`) est rejoué avec le fournisseur du Gateway derrière la porte. Ses 17 verdicts passent. Deux verdicts s'y ajoutent :
- chaque requête modèle est relayée par la porte pendant qu'un tour admis tient le verrou (`inference_gate_forwards_only_admitted_turns`, 15 requêtes sur 15) ;
- une seule génération à la fois, et Ollama ne reçoit de génération que de la porte (`inference_gate_one_generation_at_a_time_through_the_gate`).

Le worker déterministe, les tickets, la corrélation de fin de tour et la reprise attestée sont inchangés. Trois mesures distinguent désormais le registre du tour et celui de la génération amont, qui coexistent pendant la génération. Les verdicts gardent leurs exigences sur le registre du tour, et en ajoutent une sur le registre amont :
- helper tué : un registre de tour et le registre amont de la génération en cours ;
- client SSE coupé : le registre amont est soldé par attestation, et les points d'entrée refusent tant qu'il draine ;
- Gateway planté : Ollama garde le modèle chargé (pire cas) ; le registre amont reste incertain et la récupération T2a, refusée tant que le modèle est chargé, solde ensuite le tour et la génération.

### 3.5 Limites

- Les registres d'admission sont écrits par le compte Unix de l'utilisateur. Un processus de ce compte peut en forger un. Le modèle de menace de T2a l'admet déjà : CA-572 demande de ne pas l'étendre au compte Unix lui-même.
- Pendant un tour admis, le **propriétaire du tour** (le Gateway) peut faire relayer une inférence annexe du même modèle (résumé ; le titre est refusé depuis le [26 décembre](G05_MISE_A_JOUR_2026_12_21.md)) : elle est sérialisée derrière la génération en cours (une à la fois) et reste dans le tour admis. Un autre processus est refusé (§3.6).
- Les chemins directs du worker vers Ollama (vision locale, cycle de vie, maintenance) ne passent pas par la porte. Ils restent sous `worker.lock`, comme avant.

### 3.6 CA-573-04 — Chaque requête appartient à son admission

**Constat du contre-audit.** La porte de la version précédente relayait toute requête du bon modèle pendant un tour admis, quel que soit l'appelant : deux requêtes simultanées atteignaient le moteur.

**Mécanisme.** Le helper d'admission enregistre le propriétaire du tour (`owner_pid`, `owner_start`) : le processus qui l'a lancé, le Gateway ou la CLI `--local`. À chaque requête, la porte :
1. retrouve l'inode de la socket du client dans `/proc/net/tcp` et `/proc/net/tcp6` (adresses des deux extrémités) ;
2. exige que le propriétaire détienne `socket:[inode]` dans `/proc/<pid>/fd` ;
3. exige que le propriétaire soit vivant avec la même date de démarrage (`/proc/<pid>/stat`), sinon le registre est **orphelin**.

Un registre ancien laissé par un Gateway planté nomme un propriétaire mort ou remplacé : il n'admet rien, même si le PID est réutilisé. La décision et la création du registre amont se font sous un même verrou : deux requêtes ne peuvent pas passer ensemble.

**Mesures (profil `gate-adversarial`).**

| Essai | Résultat |
| --- | --- |
| Pendant un `chat.send` admis qui diffuse, un autre processus envoie le même modèle à la porte | `400` « connexion étrangère au tour admis », rien vers Ollama ; tour légitime diffusé ; au plus 1 génération active |
| Même envoi après la fin du tour | `400` « aucun tour admis » |
| Gateway tué (`SIGKILL`) en cours de tour, puis nouveau Gateway : un processus envoie le modèle | `400` « fin de tour incertaine : détenteur du tour disparu » |
| Registre falsifié : détenteur vivant qui tient le verrou, propriétaire mort | `400` « registre orphelin » |
| Registre falsifié : PID du nouveau Gateway, autre date de démarrage | `400` « registre orphelin » |
| Registre falsifié : propriétaire exact (nouveau Gateway), requête d'un autre processus | `400` « connexion étrangère au tour admis » |
| Tour sur le nouveau Gateway avant récupération | Refusé par T2a (fin de tour incertaine), aucune inférence |
| Registre d'origine rétabli, récupération T2a, puis témoin | Récupération : 1 tour archivé ; témoin admis et relayé |

### 3.7 CA-573-05 — Requête amont suivie jusqu'à son arrêt attesté

**Constat du contre-audit.** Une déconnexion avant les premiers octets ou les en-têtes d'Ollama n'était pas détectée, et une génération pouvait rester active en amont pendant qu'un nouveau tour, la maintenance ou le mode jeux étaient autorisés.

**Mécanisme.**
- Chaque génération relayée crée son propre registre `inflight-*.json` de type `upstream` (propriétaire : la porte ; état `active`, `draining` ou `uncertain`). Tant qu'il existe, la porte refuse toute autre génération (« requête amont précédente encore active ou incertaine »), et les verrous T2a (`assert_settled`, `claw_lock_worker`) refusent le worker, la maintenance et le profil jeux, sans changement de leur code.
- Un fil surveille la socket du client dès l'envoi de la requête, avant les en-têtes compris. À la déconnexion, il ferme la connexion amont.
- Le registre est retiré à la fin **complète** du flux amont. Sinon, la porte demande à Ollama de décharger le modèle (`keep_alive: 0`, sans prompt), puis lit `/api/ps` jusqu'à son absence (« model_unloaded ») ou jusqu'au refus de connexion d'Ollama (« ollama_stopped »), dans un délai de 90 s. Ollama ne décharge un modèle qu'une fois aucune requête en cours dessus : son absence prouve l'arrêt.
- Sans attestation dans le délai, le registre reste `uncertain`. La sortie est la récupération T2a : elle exige que la porte ait rendu le bail du registre (CA-573-08, §3.10) et qu'Ollama n'ait plus de modèle chargé.
- Au démarrage, la porte solde par attestation seulement les registres `upstream` dont aucun processus ne tient le bail (instance précédente disparue).

**Mesures.**

| Essai | Résultat |
| --- | --- |
| `chat.send`, Ollama retient ses en-têtes ; `chat.abort` | Connexion amont fermée avant tout octet (0 fragment) ; registre `draining` ; déchargement demandé et attesté (« model_unloaded ») |
| Tour envoyé pendant le drainage (Ollama tarde 15 s à décharger) | Refusé par l'admission T2a (« fin de tour OpenClaw incertaine… », message générique), aucune inférence ; `worker.lock` non libre ; drainage encore en cours après l'essai, soldé à 8,2 s de la mesure |
| Après le drainage | Aucun registre ; témoin admis et relayé |
| Gateway tué en cours de diffusion | Requête amont fermée, arrêt attesté ; le registre du tour reste (fin incertaine T2a) |
| Tout le contrôle des surfaces | Une seule génération à la fois à la porte et chez Ollama ; aucun chevauchement de fenêtres amont |

### 3.8 CA-573-06 — Routage exclusif par la porte

**Mécanisme.** `gateway_guard.routing_problems` refuse :
- un `models.mode` autre que `replace` ;
- tout fournisseur actif autre que `ollama` ;
- une `baseUrl` autre que la porte (`http://127.0.0.1:11435`), ou une API autre que `ollama` ;
- toute adresse `:11434` dans la configuration, quelle que soit sa forme (nom, IPv4, IPv6) ;
- un modèle d'agent hors `ollama/` : principal, replis, image, PDF et `modelPolicy.allow` ;
- un plugin hors du périmètre géré : `parallel`, `clawfedora-toolkit`, `memory-core`, et `skill-workshop`.

`skill-workshop` est fourni avec le candidat, activé par défaut, et ne déclare qu'un outil, aucun fournisseur. Le Gateway l'ajoute lui-même à `plugins.allow` au démarrage (mesuré). Son mode autonome n'est pas évalué ici (registre, « À décider »). **Depuis le 26 décembre 2026**, il est coupé et refusé par la garde ([dossier OpenClaw](G05_DOSSIER_OPENCLAW.md)).

Le refus intervient à trois moments :
- **avant le démarrage**, `ExecStartPre … gateway_guard --before-start` : le Gateway ne démarre pas ;
- **après le démarrage**, le garde `ExecStartPost` ;
- **à chaque tour**, le helper d'admission relit la configuration en vigueur, donc après un `config.patch` à chaud.

**Mesures.**

| Essai | Résultat |
| --- | --- |
| `bypass-direct` : fournisseur `ollama` vers `:11434` | Refusée avant et après le démarrage ; chaque tour refusé par l'admission (« routage des générations hors de la porte d'inférence ») ; rien relayé par la porte |
| `bypass-extra-provider` : second fournisseur vers `:11434` | Idem ; aucune requête modèle |
| `config.patch` administrateur à chaud vers `:11434` (avec `baseHash`) | Patch accepté par le Gateway, configuration directe ; tour suivant refusé par l'admission ; 0 génération directe vers Ollama |
| Profils gérés (tous sauf les témoins sans porte et les contournements) | Ollama ne reçoit de génération que du processus de la porte |

**Mesure qui justifie le refus avant le démarrage.** Démarré quand même avec `bypass-direct`, ce qui n'est possible que dans le banc d'essai, le Gateway envoie **une** génération annexe directement à Ollama lors d'un `sessions.create` avec message. C'est une inférence hors tour, que le hook `before_agent_run` ne voit pas. Avec la porte, cette même inférence est refusée. Le refus par l'admission seule ne suffit donc pas : il faut aussi que le Gateway ne démarre pas avec une telle configuration.

### 3.9 Limites de CA-573-04/05/06

- **Modifications à chaud par l'administrateur.** Après un `config.patch` qui contourne la porte, les tours sont refusés. En revanche, une inférence annexe hors tour pourrait atteindre Ollama directement jusqu'au redémarrage suivant du Gateway, qui serait alors refusé. Aucune n'a été observée dans l'essai (0). Cette action exige `operator.admin`. L'option C la retire de l'identité quotidienne, mais elle n'est pas intégrée en production (R03 ouvert).
- **Même compte Unix.** Un processus du compte peut écrire un registre falsifié (modèle de menace T2a, CA-572). Pour être relayé, il lui faudrait aussi détenir la socket du propriétaire vivant.
- **Effet de bord.** Après une interruption, le modèle est déchargé : le tour suivant le recharge. Latence à mesurer sur le poste.
- **Attestation simulée.** Le déchargement est celui du faux Ollama du banc d'essai. Le comportement réel d'Ollama (déchargement après annulation, délai, `/api/ps`) reste à qualifier sur le poste.
- **Bail en mémoire du service.** Le bail CA-573-08 vit avec le processus de la porte. Arrêter la porte (ou la tuer) le rend : la récupération exige alors encore `/api/ps` vide, comme avant. Comportement sous systemd à qualifier sur le poste.
- **Chemins directs du worker.** Vision locale, cycle de vie et maintenance ne passent pas par la porte. Ils restent sous `worker.lock`, que le registre amont bloque.

### 3.10 CA-573-07/08 — Admission atomique et récupération sûre (troisième contre-audit)

**CA-573-07 — constat.** La porte vérifiait le tour, puis seulement après créait son registre `upstream`. Entre les deux, un tour pouvait finir, et une maintenance (ou un worker) prendre `worker.lock`. Elle ne voyait alors aucun registre, et la porte relayait ensuite une génération tardive.

**CA-573-07 — mécanisme.**
1. Sous le verrou de décision de la porte, celle-ci vérifie une première fois.
2. Elle **publie son registre `upstream`** (sous bail, voir ci-dessous).
3. Elle **vérifie une seconde fois**, son propre registre exclu : tour unique, détenteur vivant qui tient `worker.lock` (lu dans `/proc/locks`), propriétaire, socket, modèle.
4. Seulement alors, elle ouvre la connexion vers Ollama. Si la seconde vérification échoue, le registre est retiré et la requête refusée : rien n'est envoyé.

Pourquoi c'est sans fenêtre : tout preneur de `worker.lock` (Python `worker_lock` et `maintenance_lock`, shell `claw_lock_worker`) lit les registres **après** son `flock`, sans changement de leur code.
- S'il prend le verrou avant la publication du registre, il le tient pendant la seconde vérification. Le détenteur n'est alors plus celui du tour : refus.
- S'il le prend après, il voit le registre et refuse.

Une fois la seconde vérification réussie, le registre existe jusqu'à l'arrêt attesté de la requête. Toute maintenance ultérieure refuse.

**CA-573-08 — constat.** La récupération T2a retirait un registre `upstream` dès que `/api/ps` était vide, même si la porte pouvait encore envoyer sa requête ou l'attendre (requête en file chez Ollama, modèle non encore chargé).

**CA-573-08 — mécanisme : bail noyau sur le registre.**
- La porte écrit son registre dans un fichier temporaire, y prend un `flock` exclusif, puis le renomme. Le registre n'est donc jamais visible sans bail.
- Elle garde ce descripteur tant qu'elle peut agir sur la requête :
  - `active` : envoi et réception ;
  - `draining` : écrit comme un nouveau fichier sous bail, l'ancien bail n'est rendu qu'ensuite.
- Elle ne le rend qu'une fois la connexion amont fermée et :
  - soit le registre retiré : fin complète ou arrêt attesté ;
  - soit le registre marqué `uncertain` : la porte n'y touchera plus.
- La récupération (`native_admission.recover`), pour un registre `upstream`, prend ce bail sans attendre (`LOCK_NB`). Elle refuse s'il est tenu : « la porte d'inférence tient encore une requête amont », quoi que dise `/api/ps`. Elle vérifie que le fichier verrouillé est bien celui du chemin (même inœud), puis garde le bail jusqu'au retrait. La porte ne peut donc pas agir pendant la récupération.
- Le noyau rend le bail à la mort de la porte, jamais avant : pas de PID ni d'horloge à croire, pas de réutilisation de PID possible.
- La réconciliation au démarrage de la porte prend le même bail.
- La récupération vérifie d'abord les propriétaires des tours, ce qui garde le message clair « Gateway toujours actif », puis les baux.

**Inférences annexes du même Gateway (exigence complémentaire).**
- Mesuré pendant un tour admis qui diffuse : `sessions.create` avec message, depuis le même processus Gateway. Sa génération annexe est **refusée** par la porte (« requête amont précédente encore active ») et n'atteint pas Ollama.
- Le travail de l'autre session n'atteint Ollama qu'**après** la fin du tour, sous son propre tour admis. Son inférence hors tour est refusée (« aucun tour admis »). Ollama ne voit jamais deux générations à la fois.
- **Mesure complémentaire : rattachement par contenu impossible.** La porte compare l'empreinte des messages utilisateur relayés à celle du message admis (`bound`, mesuré, non bloquant). Résultat : `False` pour 100 % des générations relayées, 13 dans le contrôle des surfaces et 15 dans T2a. OpenClaw n'envoie pas le message brut au modèle : il l'enveloppe. Un rattachement par contenu n'est donc pas réalisable sans le message en clair, que le hook ne transmet jamais (R04).
- **Résidu.** Entre deux générations d'un même tour admis (boucle d'outils), une inférence annexe du même Gateway qui arriverait exactement dans cet intervalle serait relayée comme faisant partie du tour : même processus, même modèle, une seule à la fois, sous `worker.lock`. Elle n'a pas été observée. Ses effets restent bornés par le tour admis : pas de maintenance, de worker ni de mode jeux, et une seule génération chez Ollama.

**Mesures.**

| Essai | Niveau | Résultat |
| --- | --- | --- |
| Fin de tour puis maintenance qui prend `worker.lock` **avant** la publication du registre (injection déterministe dans la transition) | CI (`test_inference_gate.py`) | Maintenance ou worker : verrou obtenu ; génération refusée (« aucun tour admis ») ; 0 génération chez l'amont ; registre retiré |
| Même transition, verrou rendu par le détenteur alors que son registre reste | CI | Refus « verrou worker non tenu par le tour admis » ; 0 génération |
| Même transition, registre déjà publié | CI | Maintenance refusée (fin incertaine) ; génération refusée ; maintenance possible ensuite |
| Requête `active` en attente chez l'amont, tour fini, `/api/ps` vide | CI | Récupération refusée ; registre intact |
| Requête `draining`, `/api/ps` vide | CI | Récupération refusée ; puis `uncertain` (bail rendu) ; récupération acceptée |
| Bail d'un autre processus | CI | Refus tant qu'il vit ; récupération dès sa mort |
| Registre remplacé (bail sur l'ancien inœud) | CI | Considéré comme tenu |
| Mutation : seconde vérification retirée | CI | Les 4 essais CA-573-07 échouent |
| Mutation : bail ignoré par la récupération | CI | 3 des 4 essais CA-573-08 échouent ; le 4ᵉ ne teste que `try_lease` |
| Plantage du Gateway pendant un tour (T2a, porte vivante qui draine) | Candidat | Récupération refusée pendant le drainage (« tient encore une requête amont ») ; puis porte en `uncertain` ; récupération refusée tant que le modèle est chargé (contrat T2a intact) ; après redémarrage d'Ollama : 1 tour et 1 requête amont archivés, rien rejoué |
| Inférences annexes du même Gateway pendant un tour | Candidat | Voir ci-dessus ; verdict `side_inferences_of_the_gateway_serialized_during_a_turn` |

### 3.11 CA-573-09/10 — Même tour aux deux vérifications, rien d'abandonné avant le relais (quatrième contre-audit)

**CA-573-09 — constat (reproduit).** Chaque vérification cherchait « un tour admis valide », sans comparer lequel. Si A finissait et que B était admis entre les deux, avec le même Gateway et le même modèle, les deux passaient : la requête de A était relayée sous l'admission de B. Il en allait de même d'une requête de A acceptée avant B, mais dont le corps arrivait après.

**CA-573-09 — mécanisme.**
- La porte épingle le tour en cours **à l'acceptation de la connexion**, dans la boucle d'acceptation, avant de lire la requête. L'identité est le nom aléatoire du registre et l'empreinte de tout son contenu (`runId`, session, message, détenteur, propriétaire, date de début).
- Les deux vérifications exigent ce tour précis. Sinon : « requête d'un autre tour que le tour admis en cours », rien n'est envoyé, B n'est pas touché.
- Sans tour unique et lisible à l'acceptation, la requête ne correspond à aucun tour, même admis ensuite.
- Une connexion ne sert qu'une requête : l'épingle est bien celle de la requête.
- Une fois la seconde vérification réussie, le registre `upstream` interdit toute autre admission jusqu'à la fin attestée.

**CA-573-10 — constat (reproduit).** `prompt_bound()`, une simple mesure, encodait le texte en UTF-8 strict. Un substitut Unicode isolé (`\ud800`) levait `UnicodeEncodeError` après la publication du registre et avant le relais : registre `active` et bail restaient jusqu'à l'arrêt de la porte.

**CA-573-10 — mécanisme.**
- `prompt_bound()` traite un substitut isolé comme le hook (Node l'écrit `U+FFFD`) et tolère un champ `messages` malformé ou un JSON trop imbriqué.
- De la publication du registre à la prise en charge par le relais, **toute** exception retire le registre et rend le bail. Le relais garde ensuite sa propre clôture (`settle_upstream`).
- L'appelant reçoit un refus `400` explicite. Le journal ne contient que le type de l'erreur, jamais son message, qui peut citer le texte.
- Une cible HTTP non ASCII, impossible à relayer, est refusée avant tout registre.

**Résidu (CA-573-09).** L'épingle couvre tout ce qui se passe à partir de l'acceptation. La porte ne peut pas reconnaître une connexion que le Gateway ouvrirait pour A **après** l'admission de B, ni une connexion encore en file du noyau à cet instant. OpenClaw 2026.12.7 n'envoie aucun identifiant de tour à Ollama : `traceparent` n'est émis qu'avec un exporteur OpenTelemetry (documentation amont), et le rattachement par contenu échoue (§3.10). B n'est toutefois admis qu'après la fin attestée de A (`agent_end`) et sans génération de A en cours. Ce cas n'a pas été observé ; il n'est pas prouvé impossible.

| Essai | Niveau | Résultat |
| --- | --- | --- |
| A remplacé par B entre les deux vérifications (injection déterministe) | CI | Refus ; 0 génération ; registre de B intact ; la requête de B est ensuite servie |
| Connexion acceptée pendant A, ou avant tout tour ; corps reçu après l'admission de B | CI | Refus ; 0 génération |
| Même nom de registre, autre `runId` | CI | Autre tour |
| Substitut isolé dans le message | CI | Requête servie ; ni registre ni bail restant ; le tour continue |
| Échec injecté (`UnicodeEncodeError`, `RuntimeError`, `OSError`) à 4 étapes : seconde vérification, `prompt_bound`, journal, préparation de la connexion | CI | 12 cas : refus ; 0 envoi ; ni registre ni bail ; requête suivante servie ; texte de l'erreur absent de la réponse et du journal |
| 7 mutations : épingle retirée, posée trop tard, limitée à la première vérification ou au nom ; retrait du registre supprimé aux deux endroits ; UTF-8 strict | Local | Chacune fait échouer au moins un essai |

## 4. CA-573-02 — Aucune connexion externe automatique

### 4.1 Garde de démarrage local

Mesuré sur le candidat :
- `plugins.list` et `plugins.inspect` font chacun lire au Gateway le flux du catalogue ClawHub (`clawhub.ai`) quand son cache est froid ;
- `hooks.status` ne voit pas les hooks typés des plugins.

Le garde n'appelle donc plus aucune RPC. `python -m clawfedora.gateway_guard RUNTIME $MAINPID` vérifie deux choses localement :
- la configuration lue par le Gateway : entrée du toolkit activée, présente sur un chemin de chargement dont le module enregistre `before_agent_run`, avec `hooks.allowConversationAccess: true` ;
- l'**attestation** `state/toolkit/hook-<pid>.json` (mode 0600). Le toolkit l'écrit juste après avoir enregistré le hook. Elle doit venir d'un processus vivant du service démarré : `$MAINPID` ou un de ses descendants. Une attestation d'un ancien Gateway est supprimée ; une attestation d'une CLI qui a chargé le plugin ailleurs ne compte pas.

C'est une **défense complémentaire**. Le contrôle est la porte. Le garde ne voit ni un helper absent, ni un module qui attesterait sans hook fonctionnel.

### 4.2 Preuve réseau

Le profil `network` démarre le Gateway de production dans un espace de noms sans autre interface que `lo`. Un préchargement Node réservé à la validation (`scripts/validation/native_probe/net_witness.cjs`) y enregistre chaque résolution de nom et chaque connexion non locales. Ce préchargement n'est jamais chargé en production.

| Fenêtre | Hôtes |
| --- | --- |
| Démarrage, puis 75 s d'inactivité | `clawhub.ai` (une fois, préchauffage amont, §4.3) |
| Pendant le garde | aucun |

Le Gateway démarre et répond hors ligne (`started_offline`). `catalog.openclaw.ai` n'apparaît plus (`startup_offline_without_model_catalog`).

Une exploration complémentaire a remplacé les serveurs DNS de l'espace de noms par un résolveur témoin. Elle a enregistré `clawhub.ai` et `catalog.openclaw.ai` avant la désactivation du catalogue de modèles. Elle a aussi montré qu'un Gateway sans Control UI ne résout aucun nom en 60 s d'inactivité.

La recherche web volontaire et les intégrations autorisées (GitHub, Notion) ne sont pas touchées : aucun blocage réseau n'est ajouté.

### 4.3 Résidu amont : flux de plugins ClawHub

Avec la Control UI active, le préchauffage du Gateway après démarrage liste les plugins gérés. Cette liste lit le flux public `https://clawhub.ai/v1/feeds/plugins` (`loadHostedOfficialExternalPluginCatalogEntries`). L'option `offline` de cette fonction n'est exposée qu'en CLI, et aucun réglage du Gateway ne la transmet (code livré inspecté, puis mesuré).

C'est une lecture publique, sans identifiant ni donnée de l'utilisateur. Le démarrage ne dépend pas de sa réussite. La décision est demandée au [registre](../REGISTRE_DECISIONS_ARCHITECTURE.md) : accepter ce résidu documenté, ou le bloquer au niveau réseau, ce qui demande un composant supplémentaire.

## 5. CA-573-03 — Option C : identités quotidienne et administrateur

> « Option C validée par Mathias : utilisation quotidienne de la Control UI native OpenClaw, avec authentification exclusivement locale et séparation effective des privilèges entre identité quotidienne et identité administrateur. »

### 5.1 Mécanismes natifs examinés

| Mécanisme du candidat | Résultat mesuré | Conclusion |
| --- | --- | --- |
| Mode jeton, appareil appairé par `openclaw dashboard`, puis jeton réduit par `devices rotate` | Le jeton réduit n'est pas remis au navigateur (`withheld-cross-device`) ; la saisie du secret partagé réémet l'admin (`r03_browser_narrowing_not_durable_observed`) | Pas d'appareil limité durable |
| Mode jeton, code d'appairage limité (`openclaw qr --limited`) | Le premier accès reçoit les scopes réduits. La reconnexion échoue (`AUTH_DEVICE_TOKEN_MISMATCH`) : `verifyPairedDeviceToken` refuse un jeton de navigateur qui n'a pas été émis sous authentification par secret partagé | Pas d'appareil limité durable |
| `trusted-proxy`, proxy sur le même hôte (boucle locale) | Sans `allowLoopback` : refus. Avec : **n'importe quel processus local** qui envoie `x-clawfedora-user: admin` obtient `operator.admin`, **sans secret**, et `config.patch` réussit (`loopback_proxy_forgeable_observed`) | **Bloquant** : falsifiable par un outil d'agent |
| `trusted-proxy`, proxy isolé dans son propre espace de noms réseau | Conforme (§5.2) | Retenu |
| Délégation OpenClaw Enterprise (`oce:v1:`) | Protocole d'entreprise réservé | Écarté |

### 5.2 Prototype retenu et frontières de confiance

```text
Navigateur quotidien ──Basic quotidien──▶ proxy (espace « px », 10.77.0.2:18790) ─┐
Navigateur admin ─────Basic admin───────▶ proxy (espace « px », 10.77.0.2:18791) ─┤ veth privé
                                                                                  ▼
                       Gateway (trusted-proxy, trustedProxies = [10.77.0.2], écoute 10.77.0.1 et 127.0.0.1)
Worker, CLI, TUI ──mot de passe local──▶ 127.0.0.1
Agents et outils ──▶ (aucun chemin vers « px » ; en-têtes d'identité ignorés hors du proxy)
```

Configuration du Gateway pendant l'essai :
- `auth.mode: trusted-proxy` avec un `password` pour les appelants locaux ;
- `identityScopes` : `quotidien` → `operator.read`, `operator.write`, `operator.approvals`, `operator.questions` ; `admin` → `operator.admin` ;
- `trustedProxy` : `userHeader: x-clawfedora-user`, `requiredHeaders: [x-forwarded-proto]`, `allowLoopback: false`, `deviceAutoApprove` limité aux scopes quotidiens.

Le proxy est un **substitut de test** (`scripts/validation/native_probe/identity_proxy.py`). Il fait trois choses :
- il authentifie en Basic, par port d'identité, avec une comparaison à temps constant ;
- il retire tout en-tête d'identité, de transfert et d'autorisation du client ;
- il pose les siens.

`scripts/validation/run_identity_netns.sh` crée les espaces de noms privés, génère des mots de passe aléatoires (fichier 0600) et lance le proxy et le contrôle sous un compte non root. Rien n'est modifié hors des espaces privés.

### 5.3 Mesures (`check_native_identity.py`, 13 verdicts)

| Cas | Résultat |
| --- | --- |
| En-têtes d'identité forgés envoyés directement au Gateway (veth, forme backend et forme Control UI ; boucle locale) | Refusés à la connexion, aucune inférence |
| Proxy sans identifiants ; port quotidien avec le mot de passe administrateur | `401`, rien ne passe |
| Identité quotidienne (client backend) | Scopes quotidiens exacts. `config.patch`, `update.run`, `device.pair.list` refusés (`missing scope`). `sessions.list` accepté. `chat.send` admis par T2a et relayé par la porte |
| Identité quotidienne + en-tête forgé `x-clawfedora-user: admin` | Reste quotidienne |
| Identité administrateur (autre port, autres identifiants) | `operator.admin` ; `config.patch` réussit |
| Worker et CLI (mot de passe local, boucle locale) | Administrateur ; tour admis |
| Identité quotidienne après redémarrage du Gateway | Reste quotidienne |
| **Chromium, Control UI réelle, identité quotidienne** | `hello` quotidien avant et après rechargement. `config.patch` refusé deux fois. Message envoyé par le compositeur, inférence admise. Aucun secret (mot de passe du Gateway, mot de passe administrateur) dans le stockage du navigateur. Aucun appareil appairé avec `operator.admin`. Aucun hôte externe |
| **Chromium, identité administrateur** | `hello` avec `operator.admin` ; `config.patch` réussit |
| Loopback, `allowLoopback: false` / `true` | Refus / falsification sans secret (constat amont) |

Exigences de CA-573-03 couvertes par ces mesures :
- pas d'usurpation par requête directe ;
- pas de contournement par le Gateway ;
- résistance aux en-têtes forgés ;
- secrets séparés : le navigateur quotidien ne détient que ses propres identifiants Basic ;
- privilèges corrects après reconnexion et redémarrage ;
- compatibilité avec les tickets T2a et le worker ;
- CLI et TUI conservées, en administrateur local.

Les approbations humaines sont conservées : `operator.approvals` est attribué à l'identité quotidienne, et aucune méthode d'approbation n'est retirée.

### 5.4 Intégration de production : non réalisée, décisions demandées

L'intégration ne peut pas se faire sans choix que le mandat réserve à Mathias. Le détail est au [registre des décisions](../REGISTRE_DECISIONS_ARCHITECTURE.md) :

1. **Proxy réel** : nouvelle dépendance, par exemple le paquet Fedora `caddy` avec ses mots de passe hachés, ou un module local à maintenir.
2. **Espace de noms réseau et veth au démarrage** : unité système root.
3. **Pare-feu** : l'adresse veth de l'hôte ne doit pas être joignable depuis le réseau local, à cause du modèle d'hôte faible de Linux.
4. **Bascule du Gateway en `trusted-proxy` avec mot de passe** : le flux SSE de l'Atelier exige aujourd'hui le mode jeton (`native_stream.py`), et le worker et la CLI passent au mot de passe.

Ni A ni B n'ont été choisies. La production reste en mode jeton, avec la porte, les neutralisations et l'appairage local désactivé.

Résidus de l'option C, même intégrée :
- la TUI et la CLI restent administrateur, sur la boucle locale ;
- le mot de passe local est lisible par le compte Unix, comme le jeton aujourd'hui ;
- `operator.write` reste large (§6, R18).

## 6. Matrice des surfaces et `operator.write` (R18)

> Depuis, l'identité quotidienne n'a plus `operator.read` ni `operator.write`, et chaque méthode a été appelée : voir [R18](G05_R18_DROITS_QUOTIDIENS.md). Ce qui suit est l'état mesuré en T2b.

La table méthode → scope est **lue dans le candidat** (`core-method-policy`, 554 méthodes) :

| Scope | Méthodes |
| --- | --- |
| `operator.admin` | 177 |
| `operator.read` | 196 |
| `operator.write` | 116 |
| `operator.talk` | 18 |
| `operator.pairing` | 14 |
| dynamique (selon les paramètres) | 14 |
| `node` | 11 |
| `operator.sessions.read` / `.write` / `operator.approvals` | 7 / 1 / 2 |

Familles atteignables par l'identité quotidienne (`operator.write`), classées par nom et documentation. Elles ne sont pas mesurées une à une :

| Famille | Exemples | Protection actuelle | État |
| --- | --- | --- | --- |
| Tours d'agent | `chat.send`, `sessions.send`, `sessions.create`, `agent`, `sessions.steer*` | Admission T2a + porte | Mesuré |
| Inférence hors tour | `chat.predict`, `transcripts.summarize`, `sessions.title.prepare` | Porte : aucun tour admis, donc refus ; pendant un tour, réservée au propriétaire et sérialisée | Une génération annexe de `sessions.create`, invisible au hook, est mesurée : directe sans porte (§3.8), refusée avec elle. Les autres méthodes : par construction, non mesurées |
| Outils et intégrations | `tools.invoke`, `mcp.app.*`, `computer.invoke`, `node.invoke` | Listes d'outils par rôle du toolkit ; nœuds non configurés | **À mesurer** (R18) |
| Capacités des agents | `skills.library.import/upload/mutate/activate` | Aucune spécifique | Écriture de texte puis attachement : mesurés en [T5b](G05_T5B_PIECES_JOINTES.md), la compétence n'atteint aucun rôle. `import` et `mutate` : **à mesurer** |
| Comptes de modèles | `users.authConnect.*`, `users.selectModelAccount`, `users.unlinkAuthProfile` | `models.mode: replace`, fournisseur Ollama seul | **À mesurer** |
| Partage et diffusion | `session.publicShare.set`, `push.web.*`, `send`, `message.action` | Gateway en boucle locale ; aucun canal | **À mesurer** |
| Projets et dépôts | `projects.add`, `projects.searchRemote`, `worktrees.create`, `sessions.github.*` | `gateway.github` (R20) | Fermé en [T5a](G05_T5A_INTEGRATIONS.md) |
| Présentation | `themes.*`, `tts.*`, `board.*`, `progressCard.*` | — | Sans effet de sécurité identifié |

| Surface (§5.1) | État après T2b |
| --- | --- |
| Tours d'agent (CLI, HTTP, `chat.send`, `sessions.*`, worker, Atelier) | Admission T2a + porte fermée par défaut (mesuré) |
| Terminal, Templates, appairage local silencieux | Désactivés, mesurés |
| Favicons et aperçus | Désactivés (code inspecté) |
| Catalogue de modèles hébergé | Désactivé, mesuré |
| Administration (`config.*`, `update.run`, `projects.register`, appareils) | Refusée à l'identité quotidienne, mesurée en mode jeton et derrière le proxy isolé ; en production, la Control UI reste administrateur jusqu'à l'intégration de l'option C |
| Flux de plugins ClawHub | Lu une fois au démarrage par le préchauffage amont (§4.3) |
| `POST /tools/invoke` (jeton partagé) | Inchangé : jeton hors de portée des outils (R18) |
| Téléversements, Control UI en production | T3 (T-13) et T6 |

## 7. Tests

- `tests/test_inference_gate.py` : le fournisseur du Gateway pointe sur la porte et jamais sur `:11434`.
  - Appartenance (CA-573-04) : connexion étrangère refusée ; registres orphelins (propriétaire mort, PID réutilisé, date absente) refusés ; propriété réelle d'une socket noyau par un processus enfant.
  - Requête amont (CA-573-05) : requête concurrente d'un autre processus refusée (une seule active chez l'amont) ; concurrence du propriétaire refusée tant qu'une génération est active ; registre amont qui bloque `worker_lock` et la maintenance ; déconnexion avant les en-têtes et en cours de flux, arrêt attesté ; arrêt non attesté qui reste incertain, récupération refusée tant que le modèle est chargé puis acceptée ; réconciliation au démarrage.
  - Sans registre, aucune génération, sur chaque route.
  - Métadonnées admises, autres routes refusées.
  - Tour admis qui tient un vrai verrou noyau : relayé. Modèle différent, modèle absent, corps illisible : refusés.
  - Registre dont le détenteur a perdu le verrou ou est mort, deux registres, registre non privé, fournisseur étranger : refusés.
  - Écoute en boucle locale seulement.
  - Refus JSON explicite en `400` et rien vers l'amont ; corps fragmenté ou trop gros refusés.
  - Flux relayé ; déconnexion du client propagée à l'amont ; Ollama injoignable donne `502`.
  - Unités systemd et ordre de démarrage.
  - Admission atomique (CA-573-07) : fin de tour puis maintenance ou worker qui prend `worker.lock` pendant la transition, avant puis après la publication du registre, et verrou rendu sous un registre resté : aucune génération chez l'amont.
  - Récupération (CA-573-08) : refusée pour une requête active ou en drainage, même `/api/ps` vide ; acceptée une fois `uncertain` ou la porte disparue ; registre remplacé considéré comme tenu ; réconciliation qui ignore un registre sous bail.
  - Même tour (CA-573-09) et échecs avant le relais (CA-573-10) : essais du §3.11.
- `tests/test_gateway_guard.py` : configuration de production avec attestation vivante acceptée.
  - Routage (CA-573-06) : 15 configurations de contournement refusées avant le démarrage, par `--before-start` et après le démarrage ; fournisseur retiré à `null` accepté ; `skill-workshop` accepté, autre plugin refusé ; ligne `ExecStartPre` avant le démarrage.
  - Chaque configuration sans hook refusée : désactivé, permission absente, toolkit absent, hors chemin, plugins désactivés, refusé par `deny`, module sans hook.
  - Configuration illisible refusée ; attente bornée.
  - Attestation d'un autre arbre de processus ignorée ; attestation d'un processus mort supprimée ; attestations malformées ignorées.
  - Aucune importation réseau ni appel `plugins.*`.
  - Ordre attestation/hook dans le toolkit ; ligne `ExecStartPost` avec `$MAINPID`.
- `tests/test_native_admission.py` : configuration de contournement refusée à chaque tour ; registre amont qui bloque un tour.
- `tests/test_native_surfaces_check.py`, `tests/test_native_identity_check.py` : chaque condition manquante fait échouer son verdict, y compris les 8 verdicts CA-573-04/05/06 et celui des inférences annexes, et les preuves committées sont complètes et sans secret. Le substitut de proxy est étiqueté test seulement.

## 8. Reproduction

Mêmes préconditions que T2a (rapport T2a §7). `W=/var/tmp/g05-ca571`.

Surfaces, porte et réseau :

```bash
unshare --net -- bash -c 'ip link set lo up; exec setpriv --reuid g05probe --regid g05probe --clear-groups --no-new-privs env -i HOME="$1/home" LANG=C.UTF-8 PATH="$1/root/staged/node_modules/.bin:$1/node/bin:$1/venv/bin:/usr/bin:/bin" OPENCLAW_SCHEMA_PARALLEL_PATH="$1/root/staged/node_modules/@openclaw/parallel-plugin" PLAYWRIGHT_BROWSERS_PATH=/opt/pw-browsers "$1/venv/bin/python" scripts/validation/check_native_surfaces.py --output "$1/surfaces-report.json" --playwright /opt/node-tools/node_modules/playwright' bash /var/tmp/g05-ca571
```

Admission T2a à travers la porte : même commande avec `scripts/validation/check_native_admission.py --output "$1/admission-report.json"`.

Identités (root pour les espaces de noms ; le contrôle tourne en `g05probe`) :

```bash
HOME=/var/tmp/g05-ca571/home PATH="/var/tmp/g05-ca571/root/staged/node_modules/.bin:/var/tmp/g05-ca571/node/bin:/var/tmp/g05-ca571/venv/bin:/usr/bin:/bin" NODE_PATH=/opt/node-tools/node_modules PLAYWRIGHT_BROWSERS_PATH=/opt/pw-browsers OPENCLAW_SCHEMA_PARALLEL_PATH=/var/tmp/g05-ca571/root/staged/node_modules/@openclaw/parallel-plugin scripts/validation/run_identity_netns.sh g05probe /var/tmp/g05-ca571/venv/bin/python scripts/validation/check_native_identity.py --playwright /opt/node-tools/node_modules/playwright --output /var/tmp/g05-ca571/identity-report.json
```

Sans l'enveloppe, `--loopback-only` ne juge que la partie boucle locale. Sinon, le verdict `isolated_part_run` échoue. Code de sortie 0 si tous les verdicts sont PASS.

## 9. Limites

- Inférence simulée ; aucune mesure sur le poste Fedora. La porte et le garde n'ont pas été exercés sous systemd. Ils sont testés comme modules et mesurés contre un Gateway réel.
- Limites propres à CA-573-04/05/06 : §3.9 ; à CA-573-07/08 et aux inférences annexes : §3.10 ; à CA-573-09 : §3.11.
- Les favicons et aperçus ne sont prouvés désactivés que par inspection du code livré.
- L'option C n'est démontrée qu'avec un proxy de substitution de test. Le proxy réel, l'espace de noms au démarrage, le pare-feu et SELinux restent à intégrer et à qualifier.
- Le flux de plugins ClawHub du préchauffage reste lu au démarrage (§4.3).
- R18 : les familles non inférentielles d'`operator.write` ne sont pas mesurées une à une (§6).
- Les essais navigateur dépendent du libellé et du compositeur de la Control UI 2026.12.7.

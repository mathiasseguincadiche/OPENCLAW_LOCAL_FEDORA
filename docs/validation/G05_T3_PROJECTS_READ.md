# G05-T3 — Projets en lecture et rattachement session ↔ projet

Lot T3 de l'[ADR §8](../ARCHITECTURE_TRANSITION_OPENCLAW.md). Une personne liste ses projets, en rattache un à une conversation native, voit son état et sa reprise. Le rôle de cette conversation lit ce projet, et lui seul. Rien n'est créé, lancé, repris, approuvé ni modifié : cela relève de T4.

## 1. Niveau de preuve

| Niveau | Contenu |
| --- | --- |
| Implémenté | `src/clawfedora/session_projects.py`, commandes, outil et garde de fichiers dans `plugins/clawfedora-toolkit/index.mjs`, `gateway.uploads.enabled: false` |
| Testé automatiquement (CI) | `tests/test_session_projects.py`, `tests/test_tool_roles_parity.py`, `tests/test_native_admission_hook.py`, `tests/test_openclaw_config.py`, `tests/test_linux_scripts.py` |
| Démontré sur le candidat, données synthétiques | OpenClaw 2026.12.7 (verrou `81342255…`, `deployment_approved: false`), Gateway jetable, utilisateur non root, boucle locale seule, faux Ollama : 27 verdicts, [projects-report.json](evidence-g05-t3/projects-report.json) (SHA-256 `ef645420376d55ec23297817ee44cb978ae0d38e5bb5112e452c2edb055fd501`) |
| Inférence | **Simulée.** Aucun modèle, aucun GPU. Rien n'est mesuré sur la qualité avec laquelle un modèle réel choisit l'outil |
| Poste physique | `NOT_RUN`. Verdict du poste inchangé : `NOT_END_TO_END_QUALIFIED` |

## 2. Qui choisit le projet

| Commande | Effet | Scope exigé |
| --- | --- | --- |
| `/projets [mot]` | Liste : identifiant, titre, état, tâches, date de dernière modification déclarée | `operator.read` |
| `/projet <id>` | Rattache la conversation à ce projet | `operator.write` |
| `/projet` | État du projet rattaché | `operator.write` |
| `/reprise` | Reprise : mission, feuille de route, décisions, intégrité des sources, points à confirmer. Ne relance rien | `operator.read` |

`chat.send` exige lui-même `operator.write` : un client en lecture seule ne lance aucune commande (mesuré).

- **Sans modèle.** Le Gateway exécute la commande (`api.registerCommand`, `requireAuth`, `requiredScopes`). Le toolkit revérifie les scopes de l'appelant (ADR §3.3, règle 3). Mesuré : 0 requête modèle. La réponse n'entre pas dans le contexte du modèle au tour suivant ; le texte tapé, lui, y figure (sonde ponctuelle, hors rapport JSON).
- **Hors de portée d'un agent.** Une commande n'est pas un outil : `POST /tools/invoke` répond 404. Écrite dans `/v1/chat/completions`, elle est un simple texte et ne rattache rien (mesuré).
- **Clé fixée par le Gateway.** Le rattachement est lié au rôle, à la clé et à l'identifiant de session reçus du Gateway. Il est privé (`state/session-projects/`, 0700/0600).

## 3. Règles du rattachement

| Situation | Comportement | Pourquoi |
| --- | --- | --- |
| Conversation libre | Aucun outil de projet offert | R08 |
| `/projet B` dans une conversation rattachée à A | Refusé | L'historique peut contenir A |
| `/new`, `/reset` | Le projet reste A | **Mesuré : ils vident l'historique mais gardent la clé et l'identifiant de session.** Mon hypothèse de départ (« session libérée ») était fausse. Ils exigent `operator.admin` : l'identité quotidienne est refusée |
| Copie d'une conversation (« Fork ») | N'accepte que le projet **exact** de sa source **exacte** | **Mesuré : la copie emporte les données de A et naît libre.** Source inconnue, recréée, sans rattachement ou dont le projet a été remplacé : refus |
| Copies successives | Chaque maillon doit être rattaché avant le suivant | Une copie de copie libre ne prouve rien |
| Conversation qui contient déjà un échange, jamais rattachée | Refusé | Rien ne prouve ce qu'elle contient |
| Rattachement perdu ou état restauré incomplet | Refusé pour tout projet, y compris le même ; plus aucune lecture | L'historique, lui, existe toujours |
| Session interne du worker | Refusé | Elle porte la tâche d'un projet quelconque |
| Deux `/projet` simultanés | Un seul projet est retenu | Verrou sur le contrôle et l'écriture |
| Session supprimée puis recréée sous la même clé | Libre, et seulement A peut être rattaché | Prudence |
| Projet remplacé sous le même nom | Refusé, dans l'original comme dans les copies | L'identité est le couple `project_id` + `created_at` ; date absente : refus |

Conséquence d'usage : un projet par conversation, **à rattacher avant d'écrire**. La Control UI s'ouvre sur « Main session » ; la rattacher la consacre à ce projet. La réponse de `/projet` le dit.

### 3.1 Comment l'origine est prouvée (CA-580-02)

Le fichier de rattachement ne peut pas attester sa propre disparition. La preuve est donc lue dans la session d'OpenClaw elle-même, au moment de `/projet <id>` :

- **Conversation vierge.** Mesuré : OpenClaw garde tous les événements de la session, y compris ceux d'avant `/new`. Le toolkit n'accepte que les commandes `/projets`, `/projet` et `/reprise` auxquelles le Gateway a répondu, sans rattachement réussi. Tout autre événement (tour de modèle, message sans réponse, résultat d'outil, compaction, remise à zéro, texte injecté, historique importé) vaut refus, comme un historique illisible, trop long (200 événements, 1 Mo) ou absent alors que la session porte la marque d'un tour.
- **Copie.** `forkSource` donne la clé **et** l'identifiant de la source ; les deux doivent correspondre à un rattachement dont le projet est le même, date de création comprise.

Coût assumé : une conversation commencée avant le rattachement ne peut plus recevoir de projet, même si elle ne contenait rien de sensible. Il faut en ouvrir une autre.

### 3.2 Recherche (CA-580-03)

`/projets <mot>` filtre d'abord, limite ensuite : 50 projets affichés, 1 000 fiches lues au plus. La liste dit « tronquée : 50 projets affichés sur N ». Si des fiches n'ont pas été lues, elle dit combien et ne répond jamais « Aucun projet ne correspond ». Les identifiants correspondants sont lus en premier.

## 4. Ce que lit le modèle

`clawfedora_project`, offert aux sept rôles dans une session rattachée : `state`, `resume`, `files` (noms, tailles, empreintes) et `search` (passages cités). **L'outil n'a aucun paramètre de projet** : un identifiant falsifié est refusé par le schéma, puis par Python. Il n'accepte aucune approbation ; un test parcourt les paramètres de tous les outils du toolkit (ADR §3.3, règle 1).

Audit de permission : c'est le 21<sup>e</sup> outil du toolkit et le seul droit ajouté. Il est en lecture seule, sans réseau, sans écriture, borné à 24 000 octets, et n'existe pas hors rattachement humain. Aucun autre droit de rôle n'est élargi ; le §5 en retire.

## 5. Copies de travail du worker : fuite trouvée et fermée

Le worker laisse les copies de chaque tâche dans `workspaces/<rôle>/projects/<id>/…`. **Mesuré avant correction** : dans une conversation rattachée à A, `read` lisait la copie de B, y compris écrite `@projects/…`, `file://…` ou `skills/../projects/…`. Le rattachement seul n'isolait donc rien.

Un hook `before_tool_call` ferme ce chemin par **liste d'autorisation**. Hors d'un tour ouvert par un ticket du runner ClawFedora, `read`, `pdf` et `view_image` se limitent aux documents du rôle et à `skills/` (chemin réel résolu) ; les URL suivent la politique Web existante. Les outils `clawfedora_*` y refusent tout `scope` de tâche. État d'admission illisible ou erreur : refus. Le worker lit toujours sa copie (mesuré par le vrai runner).

## 6. Fichiers (T-13)

- **Téléversements désactivés** (`gateway.uploads.enabled: false`). Un fichier entre dans un projet par la réception contrôlée (taille, type, empreinte), pas par une conversation. Refus du Gateway mesuré pour un fichier et pour une image (`UPLOADS_DISABLED`). L'Atelier n'emploie pas cette voie. **Décision de Mathias (24 décembre 2026) : maintien temporaire, pas définitif.** Les pièces jointes de la Control UI sont une capacité importante de la cible ; leur intégration sécurisée est le lot T5b de l'ADR, avant T6. Pas de réouverture brute sans qualification. Suite : [rapport T5b](G05_T5B_PIECES_JOINTES.md).
- Lien ou fichier spécial dans le projet : lecture refusée. Source modifiée après réception : passages retenus et `UNVERIFIED_CHANGED` affiché.
- Projets inchangés, empreintes et modes comparés avant et après tout le contrôle (mesuré).

## 7. Parcours et cas

| Cas | État |
| --- | --- |
| T-12 | Couvert : deux projets, deux rôles, session libre, identifiant falsifié (CI et candidat) |
| T-13 | Couvert en lecture. Écriture et artefacts : T4 |
| T-22 | **Partiel.** Les trois commandes exécutées dans la vraie Control UI (Chromium, sombre 1280 px et clair 420 px) : réponses lisibles, pas de débordement. Sonde ponctuelle, hors rapport JSON. Lecteur d'écran, TUI, contenu long : non exécutés |
| T-26 | Niveaux de preuve séparés (§1) |
| U02 | Rôles et sessions distincts : mesuré |
| U03, U04, U07 (consultation) | Liste, filtre, état, dernière modification, tâches, décisions, fichiers. Aperçu et téléchargement natifs de documents : non livrés |
| U12 | État du projet seulement. Diagnostic du Gateway et du GPU : non livré ici |

## 8. Constats et limites

1. **Compaction refusée (constat hors lot).** `/compact` et `sessions.compact` échouent : leur résumé est une génération hors tour admis, que la porte T2b refuse. L'échec est sûr et l'historique intact, mais une longue conversation native ne peut pas être compactée à la main. La compaction automatique pendant un tour n'a pas été mesurée. **Décision de Mathias (24 décembre 2026) : le refus est conservé** ; la qualification de la compaction est le lot T5c de l'ADR, avant la bascule T6. Suite : [rapport T5c](G05_T5C_COMPACTION.md).
2. Les groupes de sessions natifs (option B du §3.1 de l'ADR) ne sont pas automatisés. Ils sont un classement visuel, pas une frontière.
3. Les Projets natifs et Worktrees restent réservés aux dépôts Git (R13). Un projet métier n'y est pas enregistré.
4. Dans une copie, OpenClaw réaffiche l'outil de la source mais refuse son appel ; aucune donnée ne sort (mesuré).
5. Un processus du même compte Unix peut lire ou écrire ces fichiers : hors du modèle de menace, comme en T2.
6. **L'Atelier garde la limite de 50 projets** dans `!projets` et `!projet <nom>` (`chat_projects.list_projects`) : même défaut que CA-580-03, dans une interface hors du périmètre de T3. Non corrigé ici.
7. L'Atelier garde ses propres règles : la garde du §5 ne change pas ses tours, ouverts par ticket.

## 9. Non-régression

Preuves T2 rejouées sur le code corrigé : surfaces 32/32, admission 19/19, identités 13/13 (au premier passage, machine libre). `check_openclaw_schema`, `check_agent_toolkit`, `check_prompt_size` et `check_termination_contract` passent aussi.

Lors de la première livraison (`ecc9173c`), un passage des identités avait donné 12/13 (`daily_chat_admitted_through_gate`), pendant que cinq autres contrôles tournaient sur la même machine, puis 13/13 sans changement de code. Ce contrôle attend quatre secondes fixes ; la surcharge est l'explication probable, non démontrée.

### Contre-audit CA-580

| Constat | Rouge sur `ecc9173c` | Vert après correction |
| --- | --- | --- |
| CA-580-01, projet remplacé | Original refusé, copie **acceptée** (candidat et Python) | Les deux refusés |
| CA-580-02, rattachement perdu | Conversation contenant beta **rattachée à alpha**, ainsi que sa copie (candidat) | Refusé pour tout projet |
| CA-580-02, conversation déjà utilisée | **Acceptée** (candidat) | Refusée |
| CA-580-02, session du worker | **Acceptée** (candidat) | Refusée |
| CA-580-02, copies successives, concurrence | Déjà correct pour le nom du projet ; un seul projet retenu | Inchangé, désormais testé avec l'identité complète |
| CA-580-03, 51<sup>e</sup> projet | « Aucun projet ne correspond » (Python) | Trouvé |

Le premier verdict de concurrence exigeait aussi un message de refus et échouait sur `ecc9173c`. Il était trop strict : le Gateway ne traite pas la seconde commande simultanée. Il vérifie maintenant la propriété utile, un seul projet rattaché.

Mutations : 14 sur 14 détectées à la première livraison ; 19 sur 20 pour CA-580. La vingtième est équivalente : la conversation reste refusée par une autre condition.

## 10. Rejouer

```bash
python scripts/validation/check_native_projects.py --output projects-report.json
```

Mêmes prérequis que les contrôles T2b : candidat dans le `PATH`, utilisateur non root, espace de noms réseau limité à la boucle locale. Ce contrôle n'est pas en CI (changement de workflow, décision requise).

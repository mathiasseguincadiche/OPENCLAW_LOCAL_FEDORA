# G05-T3 — Projets en lecture et rattachement session ↔ projet

Lot T3 de l'[ADR §8](../ARCHITECTURE_TRANSITION_OPENCLAW.md). Une personne liste ses projets, en rattache un à une conversation native, voit son état et sa reprise. Le rôle de cette conversation lit ce projet, et lui seul. Rien n'est créé, lancé, repris, approuvé ni modifié : cela relève de T4.

## 1. Niveau de preuve

| Niveau | Contenu |
| --- | --- |
| Implémenté | `src/clawfedora/session_projects.py`, commandes, outil et garde de fichiers dans `plugins/clawfedora-toolkit/index.mjs`, `gateway.uploads.enabled: false` |
| Testé automatiquement (CI) | `tests/test_session_projects.py`, `tests/test_tool_roles_parity.py`, `tests/test_native_admission_hook.py`, `tests/test_openclaw_config.py`, `tests/test_linux_scripts.py` |
| Démontré sur le candidat, données synthétiques | OpenClaw 2026.12.7 (verrou `81342255…`, `deployment_approved: false`), Gateway jetable, utilisateur non root, boucle locale seule, faux Ollama : 21 verdicts, [projects-report.json](evidence-g05-t3/projects-report.json) (SHA-256 `0d82f76164182e055072e0b5bf78d8deb80190ae1c7de6d43bc3d94d689e85ea`) |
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
| Copie d'une conversation (« Fork ») | N'accepte que le projet de sa source | **Mesuré : la copie emporte les données de A et naît libre.** Source inconnue ou sans rattachement : refus |
| Session supprimée puis recréée sous la même clé | Libre, et seulement A peut être rattaché | Prudence |
| Projet remplacé sous le même nom | Refusé | `created_at` divergent |

Conséquence d'usage : un projet par conversation. La Control UI s'ouvre sur « Main session » ; la rattacher la consacre à ce projet. La réponse de `/projet` le dit.

## 4. Ce que lit le modèle

`clawfedora_project`, offert aux sept rôles dans une session rattachée : `state`, `resume`, `files` (noms, tailles, empreintes) et `search` (passages cités). **L'outil n'a aucun paramètre de projet** : un identifiant falsifié est refusé par le schéma, puis par Python. Il n'accepte aucune approbation ; un test parcourt les paramètres de tous les outils du toolkit (ADR §3.3, règle 1).

Audit de permission : c'est le 21<sup>e</sup> outil du toolkit et le seul droit ajouté. Il est en lecture seule, sans réseau, sans écriture, borné à 24 000 octets, et n'existe pas hors rattachement humain. Aucun autre droit de rôle n'est élargi ; le §5 en retire.

## 5. Copies de travail du worker : fuite trouvée et fermée

Le worker laisse les copies de chaque tâche dans `workspaces/<rôle>/projects/<id>/…`. **Mesuré avant correction** : dans une conversation rattachée à A, `read` lisait la copie de B, y compris écrite `@projects/…`, `file://…` ou `skills/../projects/…`. Le rattachement seul n'isolait donc rien.

Un hook `before_tool_call` ferme ce chemin par **liste d'autorisation**. Hors d'un tour ouvert par un ticket du runner ClawFedora, `read`, `pdf` et `view_image` se limitent aux documents du rôle et à `skills/` (chemin réel résolu) ; les URL suivent la politique Web existante. Les outils `clawfedora_*` y refusent tout `scope` de tâche. État d'admission illisible ou erreur : refus. Le worker lit toujours sa copie (mesuré par le vrai runner).

## 6. Fichiers (T-13)

- **Téléversements désactivés** (`gateway.uploads.enabled: false`). Un fichier entre dans un projet par la réception contrôlée (taille, type, empreinte), pas par une conversation. Refus du Gateway mesuré (`UPLOADS_DISABLED`). L'Atelier n'emploie pas cette voie. **Décision proposée à Mathias**, réversible par une ligne ; elle prive aussi la Control UI des images jointes.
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

1. **Compaction refusée (constat hors lot).** `/compact` et `sessions.compact` échouent : leur résumé est une génération hors tour admis, que la porte T2b refuse. L'échec est sûr et l'historique intact, mais une longue conversation native ne peut pas être compactée à la main. La compaction automatique pendant un tour n'a pas été mesurée. **À décider** : traiter ce cas dans un lot dédié ; la porte n'est pas modifiée ici.
2. Les groupes de sessions natifs (option B du §3.1 de l'ADR) ne sont pas automatisés. Ils sont un classement visuel, pas une frontière.
3. Les Projets natifs et Worktrees restent réservés aux dépôts Git (R13). Un projet métier n'y est pas enregistré.
4. Dans une copie, OpenClaw réaffiche l'outil de la source mais refuse son appel ; aucune donnée ne sort (mesuré).
5. Un processus du même compte Unix peut lire ou écrire ces fichiers : hors du modèle de menace, comme en T2.
6. L'Atelier garde ses propres règles : la garde du §5 ne change pas ses tours, ouverts par ticket.

## 9. Non-régression

Preuves T2 rejouées avec ce toolkit et cette configuration : surfaces 32/32, admission 19/19, identités 13/13. Un premier passage des identités avait donné 12/13 (`daily_chat_admitted_through_gate`), pendant que cinq autres contrôles tournaient sur la même machine. Rejoué sans changement de code : 13/13. Ce contrôle attend quatre secondes fixes ; la surcharge est l'explication probable, non démontrée.

Mutations : 14 sur 14 détectées, dont une par blocage du test (retrait du refus des fichiers spéciaux).

## 10. Rejouer

```bash
python scripts/validation/check_native_projects.py --output projects-report.json
```

Mêmes prérequis que les contrôles T2b : candidat dans le `PATH`, utilisateur non root, espace de noms réseau limité à la boucle locale. Ce contrôle n'est pas en CI (changement de workflow, décision requise).

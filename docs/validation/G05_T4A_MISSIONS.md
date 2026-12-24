# G05-T4a — Créer un projet et conduire sa mission depuis une conversation native

Première partie du lot T4 de l'[ADR §8](../ARCHITECTURE_TRANSITION_OPENCLAW.md). Une personne crée un projet, le cadre, approuve son plan, le lance, l'arrête, le reprend et le livre depuis une conversation OpenClaw. Chaque étape est une commande qu'elle tape. Aucun modèle ne crée, n'approuve ni ne lance quoi que ce soit.

Le lot T4 est livré en deux PR, comme T2. **T4b** couvre les dialogues (U01, T-07), le terminal (U11), l'historique de l'Atelier (R09, T-14) et le reste de T-23.

## 1. Niveau de preuve

| Niveau | Contenu |
| --- | --- |
| Implémenté | `src/clawfedora/native_missions.py`, commandes du toolkit 0.8.0 (`plugins/clawfedora-toolkit/index.mjs`) |
| Testé automatiquement (CI) | `tests/test_native_missions.py`, `tests/test_session_projects.py` |
| Démontré sur le candidat, données synthétiques | OpenClaw 2026.12.7 (verrou `81342255…`, `deployment_approved: false`), Gateway jetable, utilisateur non root, boucle locale seule, faux Ollama : 22 verdicts, [missions-report.json](evidence-g05-t4a/missions-report.json) (SHA-256 `bb18de2f36c70bed3450d6f9bdf98558fb8bcd538aacd2822571de32a1fd9965`) |
| Inférence | **Simulée.** Les réponses des rôles sont scriptées. Rien n'est mesuré sur la qualité d'une analyse, d'un plan ou d'un audit réels |
| Poste physique | `NOT_RUN`. Verdict du poste inchangé : `NOT_END_TO_END_QUALIFIED` |

## 2. Commandes

| Commande | Effet | Approbation |
| --- | --- | --- |
| `/creer <titre>`, puis la demande sur les lignes suivantes | Montre la demande et un code | `/approuver creation <CODE>` crée le projet et lui rattache la conversation |
| `/importer` | Copie dans le projet les fichiers déposés dans son dossier d'import (chemin affiché) | — |
| `/analyser`, `/planifier` | Brouillon rédigé par le chef d'opérations | `/valider` le montre, `/approuver analyse` ou `plan <CODE>` l'approuve |
| `/questions`, `/repondre <n°> <réponse>` | Précisions attendues | La réponse est celle de la personne |
| `/lancer` | Démarre ou continue le plan approuvé | Plan déjà approuvé |
| `/pause` | Arrête à la fin de la tâche en cours | — |
| `/pratique` | Affiche l'étape guidée en attente | — |
| `/auditer`, `/relire` | Audit puis relecture par l'auditeur | — |
| `/modifier <tâche> <raison>` | Propose une révision et ses effets | `/approuver revision <CODE>` |
| `/livrer` | Prépare la livraison finale | `/approuver livraison <CODE>` |

`/projet` (T3) affiche en plus le traitement en cours, terminé, en échec ou interrompu. Les textes du moteur commun nomment ici les commandes natives, jamais celles de l'Atelier.

Les transitions d'état, le worker, les audits et l'empaquetage sont ceux du moteur existant, inchangés. Ce lot n'ajoute que l'accès.

## 3. Qui décide (T-16, ADR §3.3)

- Une commande exige le scope `operator.write` de la personne, vérifié par le Gateway puis par le toolkit. Un client en lecture seule est refusé.
- Le projet est celui de la conversation. Aucune commande n'accepte un identifiant de projet.
- Un code est à usage unique, valable 15 minutes, lié à l'action et à l'empreinte exacte de ce qui a été montré. Brouillon ou livrable modifié entre-temps : refus, état conservé (mesuré).
- Un code de création n'est connu que de la conversation qui l'a demandé. Tapé ailleurs, Atelier compris, il est inconnu et n'est pas dépensé.
- La phrase d'approbation écrite par un modèle reste du texte (mesuré). `POST /tools/invoke` ne connaît aucune de ces commandes (404, mesuré). Par l'API HTTP de discussion, la phrase n'est qu'un message transmis au modèle : rien n'est créé (mesuré). `test_no_model_tool_accepts_an_approval` reste en vigueur.
- Le worker occupé ne dépense pas le code : il peut être retapé.

## 4. Pas de mélange entre projets (T-12)

- La création exige une conversation neuve, prouvée par l'historique OpenClaw comme en T3. Seules des commandes de cadrage y sont admises.
- Les demandes tapées restent dans la conversation. Elle ne prépare donc qu'un seul projet, sous un seul titre. Un second titre est refusé, et bloque aussi l'approbation du premier : ouvrir une nouvelle conversation.
- Une conversation qui a préparé un projet ne peut pas être rattachée à un autre.

## 5. Traitements longs (T-15, T-23)

Une commande répond vite ; un traitement dure des minutes. Le toolkit lance donc un processus détaché, sans nouveau service.

- **Un seul à la fois**, tous projets confondus : verrou noyau hérité par le processus, puis `worker.lock` comme tout travail. Pendant ce temps, un tour natif est refusé (mesuré).
- **Fin toujours visible.** Le verrou tombe avec le processus, même tué. Un état « en cours » sans verrou est donc un traitement interrompu : `/projet` le dit.
- **Aucune reprise automatique** (mesuré après un `SIGKILL` : rien n'est relancé). La personne retape `/lancer`, et les tâches déjà réussies ne sont pas refaites.
- Le projet est revérifié (identifiant et date de création) au début du traitement.
- Le processus reçoit l'environnement réduit du toolkit, sans jeton du Gateway.
- Une fin incertaine garde le refus de T2a jusqu'à la récupération attestée.

L'arrêt du service Gateway arrête aussi ses traitements : l'unité amont déclare `KillMode=control-group` (lu dans le code, **non mesuré** sous systemd). Le résultat attendu est « interrompu ».

## 6. Parcours et cas

| Cas | État |
| --- | --- |
| U03 | Création, objectif, demande et précisions : couverts. Dépôt de fichiers par le dossier d'import ; pièces jointes de la conversation : T5b. Aperçu des pièces d'origine : non livré |
| U04 | Projet retrouvé depuis une nouvelle conversation, sans reprise automatique |
| U05 | De la demande à la livraison, avec pause et panne : mesuré sur trois tâches synthétiques |
| T-12, T-15, T-16 | Couverts (CI et candidat) |
| T-13 | Écriture par le moteur existant ; import testé en CI |
| T-23 | Panne du traitement mesurée. Redémarrage du Gateway sous systemd, sauvegarde et restauration : non rejoués ici |
| U01, U02 (dialogue), U11, U12, T-07, T-14 | **T4b** |

Sonde ponctuelle dans la vraie Control UI (Chromium, sombre 1280 px et clair 420 px, hors rapport JSON) : `/creer` sur plusieurs lignes avec Maj+Entrée, puis approbation. Projet créé, réponses lisibles, pas de débordement.

## 7. Limites

1. Le code d'approbation protège contre une erreur ou un modèle, pas contre un programme qui possède déjà l'identité de la personne. Un processus du même compte Unix reste hors du modèle de menace, comme en T2.
2. Le texte tapé par la personne entre dans le contexte du rôle : sa demande, et la phrase d'approbation avec son code. Ce code est alors déjà dépensé. Les réponses des commandes n'y entrent pas (mesuré en T3).
3. `/pause` n'interrompt pas la génération en cours : elle finit proprement.
4. Un projet créé dont le rattachement échoue existe quand même ; la réponse indique comment l'ouvrir.
5. Les approbations GitHub et Notion restent dans l'Atelier (T5).

## 8. Mutations et non-régression

Vingt protections retirées une à une : 17 détectées du premier coup. Deux manquaient en CI (conversation déjà rattachée ; relevé des titres par le plugin) ; les tests sont ajoutés et ces mutations détectées. La dernière est équivalente : un autre motif refuse déjà le même cas.

Contrôles précédents rejoués sur le candidat avec le code final : projets T3 27/27, surfaces 32/32, admission 19/19, identités 13/13. `check_openclaw_schema`, `check_agent_toolkit`, `check_prompt_size` et `check_termination_contract` passent aussi.

## 9. Rejouer

```bash
python scripts/validation/check_native_missions.py --output missions-report.json
```

Mêmes prérequis que les contrôles T2b et T3. Durée : environ six minutes. Ce contrôle n'est pas en CI (changement de workflow, décision requise).

# G05-T4a — Créer un projet et conduire sa mission depuis une conversation native

Première partie du lot T4 de l'[ADR §8](../ARCHITECTURE_TRANSITION_OPENCLAW.md). Une personne crée un projet, le cadre, approuve son plan, le lance, l'arrête, le reprend et le livre depuis une conversation OpenClaw. Chaque étape est une commande qu'elle tape. Aucun modèle ne crée, n'approuve ni ne lance quoi que ce soit.

Le lot T4 est livré en deux PR, comme T2. **T4b** couvre les dialogues (U01, T-07), le terminal (U11), l'historique de l'Atelier (R09, T-14) et le reste de T-23.

## 1. Niveau de preuve

| Niveau | Contenu |
| --- | --- |
| Implémenté | `src/clawfedora/native_missions.py`, `src/clawfedora/approval_view.py`, commandes du toolkit 0.8.0 (`plugins/clawfedora-toolkit/index.mjs`) |
| Testé automatiquement (CI) | `tests/test_native_missions.py`, `tests/test_native_mission_integrity.py`, `tests/test_approval_view.py`, `tests/test_session_projects.py` |
| Démontré sur le candidat, données synthétiques | OpenClaw 2026.12.7 (verrou `81342255…`, `deployment_approved: false`), Gateway jetable, utilisateur non root, boucle locale seule, faux Ollama : 27 verdicts, [missions-report.json](evidence-g05-t4a/missions-report.json) (SHA-256 `b9833d82231d29dafc6c98a6f80ab80b8b9ae4e54bc074cb56c4d8b6ffe3e11d`) |
| Inférence | **Simulée.** Les réponses des rôles sont scriptées. Rien n'est mesuré sur la qualité d'une analyse, d'un plan ou d'un audit réels |
| Poste physique | `NOT_RUN`. Verdict du poste inchangé : `NOT_END_TO_END_QUALIFIED` |

## 2. Commandes

| Commande | Effet | Approbation |
| --- | --- | --- |
| `/creer <titre>`, puis la demande sur les lignes suivantes | Montre la demande et un code | `/approuver creation <CODE>` crée le projet et lui rattache la conversation |
| `/importer` | Copie dans le projet les fichiers déposés dans son dossier d'import (chemin affiché) | — |
| `/analyser`, `/planifier` | Brouillon rédigé par le chef d'opérations | `/valider` le montre en entier (par pages s'il est long), `/approuver analyse` ou `plan <CODE>` l'approuve |
| `/questions`, `/repondre <n°> <réponse>` | Précisions attendues | La réponse est celle de la personne |
| `/lancer` | Démarre ou continue le plan approuvé | Plan déjà approuvé |
| `/pause` | Arrête à la fin de la tâche en cours | — |
| `/pratique` | Affiche l'étape guidée en attente | — |
| `/auditer`, `/relire` | Audit puis relecture par l'auditeur | — |
| `/modifier <tâche> <raison>` | Montre le motif entier et les tâches touchées | `/approuver revision <CODE>` |
| `/livrer` | Montre chaque fichier livré, son empreinte et les constats des audits | `/approuver livraison <CODE>` |

`/projet` (T3) affiche en plus le traitement en cours, terminé, en échec ou interrompu. Les textes du moteur commun nomment ici les commandes natives, jamais celles de l'Atelier.

Les transitions d'état, le worker, les audits et l'empaquetage sont ceux du moteur existant, inchangés. Ce lot n'ajoute que l'accès.

## 3. Qui décide (T-16, ADR §3.3)

- Une commande exige le scope `operator.write` de la personne, vérifié par le Gateway puis par le toolkit. Un client en lecture seule est refusé.
- Le projet est celui de la conversation. Aucune commande n'accepte un identifiant de projet.
- Ce qui est approuvé est montré **en entier** : tous les champs, y compris ceux que le programme ne connaît pas. Un caractère invisible est nommé (`⟨U+200B⟩`), une valeur vide aussi. Deux contenus différents ne donnent donc jamais le même affichage.
- Un contenu de plus de 6 000 caractères est découpé en pages. Chaque page donne la commande de la suivante, et le code n'arrive qu'avec la dernière. Un texte impossible à transmettre en entier ne reçoit aucun code.
- Un code est à usage unique, valable 15 minutes. Il est lié au projet (identifiant **et** date de création), à l'action, à la cible, à l'état du projet, à l'analyse, aux précisions, à l'index des sources et au contenu exact. Le moindre écart : refus, projet inchangé (mesuré).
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
- **Fin toujours visible.** Le verrou tombe avec le processus, même tué. Il porte le numéro du traitement qui l'a pris. Un traitement n'est « en cours » que si le verrou est tenu **et** porte son numéro ; sinon il est interrompu, et `/projet` le dit, même si un autre projet travaille (mesuré).
- **Rien d'un ancien projet.** Chaque registre porte la date de création du projet. Un projet recréé sous le même nom n'affiche aucun traitement de l'ancien (mesuré).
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

Sonde ponctuelle dans la vraie Control UI (Chromium, sombre 1280 px et clair 420 px, hors rapport JSON) : `/creer` sur plusieurs lignes avec Maj+Entrée, puis approbation. Projet créé, réponses lisibles, pas de débordement. Rejouée après CA-581 avec `/valider` : plan de deux tâches affiché en entier, code en dernier, balises et liens déguisés neutralisés. Une adresse web écrite en clair reste cliquable et visible en entier.

## 7. Limites

1. Le code d'approbation protège contre une erreur ou un modèle, pas contre un programme qui possède déjà l'identité de la personne. Un processus du même compte Unix reste hors du modèle de menace, comme en T2.
2. Le texte tapé par la personne entre dans le contexte du rôle : sa demande, et la phrase d'approbation avec son code. Ce code est alors déjà dépensé. Les réponses des commandes n'y entrent pas (mesuré en T3).
3. `/pause` n'interrompt pas la génération en cours : elle finit proprement.
4. Un projet créé dont le rattachement échoue existe quand même ; la réponse indique comment l'ouvrir.
5. Les approbations GitHub et Notion restent dans l'Atelier (T5).

## 8. Mutations et non-régression

Vingt protections retirées une à une : 17 détectées du premier coup. Deux manquaient en CI (conversation déjà rattachée ; relevé des titres par le plugin) ; les tests sont ajoutés et ces mutations détectées. La dernière est équivalente : un autre motif refuse déjà le même cas.

Contrôles précédents rejoués sur le candidat avec le code corrigé après CA-581 : projets T3 27/27, surfaces 32/32, admission 19/19, identités 13/13. `check_openclaw_schema`, `check_agent_toolkit`, `check_prompt_size` et `check_termination_contract` passent aussi.

## 9. Contre-audit CA-581

Vingt-deux reproducteurs, tous rouges sur `8ae8b7e5`, tous verts après correction (`tests/test_native_mission_integrity.py`).

| Constat | Correction |
| --- | --- |
| 01 — contenu partiellement invisible | Affichage intégral et fidèle (`approval_view.py`), pages, code à la fin |
| 02 — code hérité d'un projet remplacé | Empreinte unique `chat_approvals.scoped_digest`. Le brouillon est lu une seule fois : ce qui est vérifié est ce qui est approuvé |
| 03 — registres mélangés | Date de création dans chaque registre ; registre divergent ignoré |
| 04 — activité déduite du verrou global | Numéro de traitement dans le verrou et dans le registre |

Le même défaut existait à côté, dans le moteur que ces commandes partagent avec l'Atelier. Il est corrigé au même endroit : aperçus de création, de révision, de livraison et de proposition ; code de proposition ; registres `state/chat-jobs`, que `/projet` affiche aussi ; marqueur de pause ; phase du worker laissée par un traitement arrêté.

Les registres écrits avant cette correction ne portent pas de date de création : ils ne sont plus affichés. Les codes déjà émis sont refusés ; il suffit de refaire la commande.

Vingt-huit protections retirées une à une : 27 détectées. La dernière est équivalente : l'action et la cible sont déjà comparées avant l'empreinte.

**CA-581-05 — découpage bloqué.** Sur une longue suite de caractères échappés, le découpage en pages reculait jusqu'à ne plus avancer. Il recule maintenant de moins d'un échappement, depuis au moins une demi-page : chaque tour avance et le nombre de morceaux est borné. Un caractère échappé ou nommé n'est jamais coupé en deux, et rien n'est perdu. 21 tests (`tests/test_approval_view.py`), dont 10 rouges sur `37a50936` ; six mutations du découpage, toutes détectées. Sur le candidat, l'analyse paginée contient 3 999 barres obliques inverses et arrive à son code. Seule la sonde T4a a été rejouée pour ce point : le reste du code n'a pas changé.

**Limite.** Deux lettres d'alphabets différents peuvent se ressembler à l'écran. L'affichage nomme l'invisible, pas le ressemblant.

## 10. Rejouer

```bash
python scripts/validation/check_native_missions.py --output missions-report.json
```

Mêmes prérequis que les contrôles T2b et T3. Durée : environ six minutes et demie. Ce contrôle n'est pas en CI (changement de workflow, décision requise).

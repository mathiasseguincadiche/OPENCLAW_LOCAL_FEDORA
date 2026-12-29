[← Matrice G11](G11_MATRICE_QUALIFICATION.md) · [Guide](../G11_CHANGEMENT.md#plusieurs-destinations-avec-un-seul-code) · [Résultats G11-4A](G11_4A_RESULTATS.md) · [Index des validations](README.md)

# G11-4B — Un code pour plusieurs destinations : résultats et limites

- **Date :** 29 décembre 2026
- **Base :** `ed6989c435e06716dbd89979c071a3bf26ed314c` (G11-4A fusionné)
- **Branche :** `claude/g11-4b-approbation-groupee`
- **Contrat :** [architecture G11, §16](../ARCHITECTURE_G11_GESTION_CHANGEMENTS.md), décision D4
- **Environnement :** conteneur Linux, projets inventés, faux GitHub et faux Notion sur la machine locale

**Verdict proposé :** `GO_GROUPED_PUBLICATIONS_WITH_RESERVATIONS`, soumis à la décision de Mathias. ChatGPT n'étant pas disponible, le [contre-audit](#8-contre-audit-du-développeur) a été fait par le développeur, à la demande de Mathias : **il n'est pas indépendant**.

## 1. Ce qui est réel, simulé ou non joué

| Partie | État |
| --- | --- |
| Dossiers, missions, codes, reçus, verrous, comparaison | Code réel, joué par les tests |
| GitHub et Notion | **Simulés** : vraies requêtes HTTP vers un faux service local |
| Réponses des agents | **Simulées** |
| `/depot ensemble` dans OpenClaw 2026.12.21 | `NOT_RUN`, prévu en G11-5A |
| Vrais comptes GitHub et Notion, Fedora, B580 | `NOT_RUN` |

Aucune publication réelle n'a eu lieu dans un projet ou une page de Mathias.

## 2. Règles du contrat

| Règle | Réalisation | Test |
| --- | --- | --- |
| Cinq destinations au plus, un seul dossier, tout montré | Refus au-delà. Même aperçu complet que pour un envoi seul | `test_no_more_than_five…`, `test_one_code_sends…` |
| Le code couvre la liste exacte | Une autre liste donne un autre code et tue l'ancien | `test_another_list_is_another_code…` |
| Aucune suppression, aucun document enrichi à la main | Document ou bloc dont l'origine n'est pas prouvée, ou retouché : laissé à part, avec son propre code | `test_a_personal_document…`, `test_a_block_needs_the_proof…` |
| Dernière vérification avant chaque envoi | Aperçu refait et comparé deux fois : pour l'ensemble, puis juste avant chaque envoi | `test_the_dossier_moves_between_two_sendings` |
| Code à usage unique, 15 minutes | Mécanisme existant, inchangé | `test_an_old_code_is_refused` |
| Un échec n'annule rien et ne relance rien | Un état et un reçu par destination | `test_21…`, `test_the_draft_fails…` |

Aucun droit distant n'est ajouté. Chaque jeton est ouvert seulement pour son propre envoi. Aucun agent ne peut demander ou relayer un code.

## 3. Scénarios officiels

Rejoués pour un ensemble, dans `tests/test_change_publications_together.py`. S : partie logicielle. C : dans OpenClaw réel.

| N° | Ce qui est joué | S | C |
| --- | --- | --- | --- |
| 14 | GitHub et Notion ensemble ; un texte modifié refuse tout | `PASS` | `NOT_RUN` |
| 21 | Notion en échec, puis repris sans toucher la PR | `PASS` | `NOT_RUN` |
| 24 | Aperçu périmé refusé | `PASS` | `NOT_RUN` |
| 47 | Passage Notion privé : tout l'ensemble est refusé | `PASS` | `NOT_RUN` |
| 48 | Réponse GitHub ou Notion perdue : relue, jamais renvoyée | `PASS` | `NOT_RUN` |
| 58 | Nouveau commit pendant l'approbation | `PASS` | `NOT_RUN` |

Ces scénarios restent **`PARTIAL`** au total tant que leur partie C manque.

**Coupures :** trois points propres à l'ensemble : après l'accord, avant le second envoi, pendant le second. Aucun second envoi. Ce qui n'est pas parti devient `OBSOLETE`, ce qui est douteux devient `INCERTAINE`.

## 4. Défauts trouvés pendant le développement

| ID | Priorité | Problème | Correction | Test |
| --- | --- | --- | --- | --- |
| G11-4B-01 | P1, **déjà dans `main`** | Deux aperçus de la même ligne donnaient deux codes. Le premier créait la PR ; le second, refusé, effaçait le suivi de cette PR | Seul le dernier aperçu est valable ; un code refusé ne touche que sa propre préparation | `test_a_second_code_never_erases…` : échoue sur `ed6989c4` |
| G11-4B-02 | P2, nouveau code | Après un échec, le nouvel aperçu reprenait la branche du premier essai | Une branche par essai | `test_a_new_attempt_has_a_new_branch…` |

G11-4B-01 ne pouvait pas créer deux fois la même publication : il faisait perdre le suivi d'une PR ouverte.

## 5. Choix à connaître

- **Document personnel.** Le contrat interdit de remplacer en groupe un document enrichi à la main. ClawFedora ne peut pas toujours savoir qui a écrit un texte. Sans preuve qu'il vient de lui, il le traite comme personnel. **Beaucoup de documents existants auront donc encore leur propre code pour GitHub**, même après une première publication. C'est la lecture stricte ; Mathias peut décider autrement.
- **Bloc Notion.** Même règle : le premier envoi vers un bloc a son propre code. Ensuite, le bloc peut être groupé tant qu'il contient exactement notre dernier texte.
- **Ordre.** Les PR partent d'abord. Notion change donc avant la fusion si les deux sont dans le même code. L'aperçu le dit.

## 6. Limites

- Notion ne permet pas d'écrire « seulement si le texte n'a pas changé ». La limite du scénario 71 reste la même.
- Un ensemble ne couvre pas deux dossiers, ni un retour en arrière.
- Un texte trop long pour être montré en entier est refusé : choisir moins de lignes.

## 7. Contrôles

| Contrôle local | Résultat |
| --- | --- |
| Suite complète, Python 3.13 | 5 619 réussis, 23 ignorés, 0 échec |
| Modules de publication, Python 3.12 | 227 réussis |
| Nouveaux tests de l'ensemble | 39 réussis |
| `ruff`, `mypy`, `make validate` | `PASS` |
| Mesures G11-1B | Identiques : précision 0,8088, rappel 0,7319, rappel implicite 0,6636 |
| OpenClaw 2026.12.21 réel, commandes existantes | `failures`, `sources`, `notion`, outils, schéma : `PASS` |
| OpenClaw réel, étape `draft` | **1 échec, puis 3 réussites** |

**L'échec de `draft`.** Le fichier qui note les connexions du Gateway n'existait pas à la fin de l'essai. Deux autres contrôles lourds tournaient en même temps. Rejouée seule sur le même code, l'étape réussit trois fois sur trois. La charge de la machine est la cause probable, elle n'est pas prouvée. Le contrôle n'a pas été modifié.

La taille des consignes des agents n'a pas changé : aucun agent ni outil n'est modifié. Les contrôles GitHub sont dans la PR.

Ces contrôles portent sur la première version, `79480b15`. Ceux de la version corrigée sont dans la section suivante.

## 8. Contre-audit du développeur

Le 29 décembre 2026, sur `79480b15`. L'auteur du code relit son propre code : il peut manquer les mêmes erreurs deux fois. Un contre-audit indépendant reste utile.

| ID | Priorité | Défaut confirmé | Correction | Test |
| --- | --- | --- | --- | --- |
| CA-609-01 | P1 | Un bloc Notion jamais envoyé d'ici pouvait être remplacé en groupe, sans preuve qu'il n'était pas écrit à la main. Contraire au contrat, et plus souple que la règle GitHub | Seul un bloc identique à notre dernier envoi peut être groupé | `test_a_block_needs_the_proof…` |
| CA-609-02 | P1, **déjà dans `main`** pour un envoi seul | Texte Notion préparé pour une version, puis nouveau commit et nouvelle proposition : l'ancien texte était encore offert, sans avertissement | Le texte est lié aux sources de la ligne ; il est à refaire si elles changent | `test_a_text_prepared_for_the_old_sources…` |
| CA-609-03 | P2 | Une ligne redevenue à examiner était annoncée prête, puis faisait échouer tout l'ensemble | Elle reste à part, avec la raison | `test_a_line_under_examination…` |

**Soupçons écartés, avec un essai :**

- fusionner une première PR ne périme pas la seconde du même ensemble ;
- consulter le dossier pendant les envois ne touche pas l'envoi suivant ;
- un texte Notion préparé avant la fusion de la PR reste valable après elle ;
- un aperçu Notion illisible bloque l'envoi au lieu de l'autoriser.

**Contrôles de la version corrigée :** suite complète 5 624 réussis, 23 ignorés, 0 échec ; Python 3.12, 232 réussis ; `ruff`, `mypy` et `make validate` réussis ; OpenClaw 2026.12.21 réel, les quatre étapes des commandes distantes, outils, schéma et consignes : `PASS`. Les trois tests de correction échouent sur `79480b15`. Les mesures G11-1B n'ont pas été rejouées : le moteur de repérage n'est pas touché.

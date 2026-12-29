[← Matrice G11](G11_MATRICE_QUALIFICATION.md) · [Guide](../G11_CHANGEMENT.md#publier-et-vérifier) · [Résultats G11-3](G11_3_RESULTATS.md) · [Index des validations](README.md)

# G11-4A — Publications suivies une par une : résultats et limites

- **Date :** 28 décembre 2026
- **Base :** `8b9697270a9c000ef8bb930fb9b7850c80da3d07` (G11-3 fusionné ; contrôles GitHub de `main` : 17 réussis, 1 ignoré, 0 échec)
- **Branche :** `claude/g11-4a-publications-destinations`
- **Environnement :** conteneur Linux, projets inventés, faux GitHub et faux Notion sur la machine locale

**Verdict proposé :** `GO_INDIVIDUAL_PUBLICATIONS_WITH_RESERVATIONS`, soumis au contre-audit de ChatGPT et à la décision de Mathias. Cet audit est celui du développeur : il n'est pas indépendant.

## 1. Ce qui est réel, simulé ou non joué

| Partie | État |
| --- | --- |
| Dossiers, missions, codes, reçus, verrous, connecteurs, comparaison | Code réel, joué par les tests |
| GitHub et Notion | **Simulés** : vraies requêtes HTTP vers un faux service local |
| Réponses des agents | **Simulées** |
| Commandes dans OpenClaw 2026.12.21 | Réelles pour lire, actualiser, comparer, écrire, relire et consulter. **Pas jouées** pour une publication rattachée à un dossier |
| Vrais comptes GitHub et Notion, Fedora, B580 | `NOT_RUN` |

Aucune publication réelle n'a eu lieu dans un projet ou une page de Mathias.

## 2. Réalisation

- `change_publications.py` : états, transitions, relecture, reprise, affichage. Pas de base, de service ni d'agent en plus.
- Les destinations sont dans le dossier JSON existant. Les anciennes lignes restent lisibles et ne sont jamais déclarées prouvées.
- L'envoi reste celui de G05 : un code à usage unique, 15 minutes, une tentative. Le code couvre maintenant la ligne, son contexte et les fichiers écartés.
- Une erreur dit si elle est **certaine** (rien n'a changé) ou non. Le doute l'emporte.
- `/depot actualiser` réutilise `github_refresh` : même filtre, même registre, même analyse.
- La relecture GitHub compare le contenu de `main` au contenu approuvé. Un numéro de PR ou un nom de branche ne suffit pas.

**Choix à connaître.** Une PR n'est « publiée » que si GitHub confirme sa fusion **et** si le contenu relu est identique. Une PR ouverte reste `TENTEE` avec un reçu `DONE` : elle est créée, pas publiée. Et une ligne ne devient `VERIFIE` qu'après l'actualisation de la copie locale, pour que la décision porte sur la bonne version.

## 3. Scénarios officiels

**Quatorze identifiants** : 14, 15, 16, 17, 18, 21, 24, 25, 38, 44, 47, 48, 58 et 71, les mêmes que dans la [matrice](G11_MATRICE_QUALIFICATION.md). Tests dans `tests/test_change_publications.py` et `tests/test_publication_counter_audit.py`. S : partie logicielle. C : dans OpenClaw réel. P : sur le PC.

| N° | Preuve | S | C ou P |
| --- | --- | --- | --- |
| 14 | `test_14_github_and_notion_changed_together…` | `PASS` | C `NOT_RUN` |
| 15 | `test_the_previous_text_stays_out…`, `test_private_words_refuse_the_draft_before_any_code` | `PASS` | — |
| 16 | `test_g_offline_nothing_becomes_conform…` : Notion en panne | `PASS` | — |
| 17 | Même test : GitHub en panne | `PASS` | — |
| 18 | Même test : consulter ne fait aucune requête | `PASS` | P `NOT_RUN` |
| 21 | `test_f_only_the_failed_destination…` | `PASS` | C `NOT_RUN` |
| 24 | `test_a_code_dies_when_its_context_moves`, `test_i_a_file_added_after_the_preview…` | `PASS` | C : contenu modifié, `PASS` ; dossier, `NOT_RUN` |
| 25 | `test_a_github_goes_from_a_change…`, `test_a_refresh_alone…` | `PASS` | C `NOT_RUN` |
| 38 | `test_38_weeks_later…` | `PASS` | — |
| 44 | `test_c_a_new_commit_refuses_the_old_preview_and_keeps_other_decisions` | `PASS` | — |
| 47 | `test_every_way_to_a_draft_has_the_same_gate`, `test_an_agreement_covers_nothing_else` : passage privé refusé | `PASS` | C `NOT_RUN` |
| 48 | `test_e_a_lost_answer…`, `test_e_a_lost_notion_answer…` | `PASS` | C `NOT_RUN` |
| 58 | `test_c_a_refresh_during_the_approval…` | `PASS` | C `NOT_RUN` |
| 71 | `test_d_notion_changed_before…`, `test_d_notion_changed_after…` | `PASS` | C `NOT_RUN` |

Un scénario « S puis C » dont la partie C manque reste **`PARTIAL`** au total : 14, 21, 24, 25, 47, 48, 58 et 71. Le **18**, « S puis P », est aussi `PARTIAL`. Les parties C sont pour G11-5A, les parties P pour le PC.

Les scénarios **38 et 44**, partiels depuis G11-2, sont complets pour ce que la matrice demande. Le **37** reste `PARTIAL`.

**Répartition :** G11-4B reprend l'approbation groupée et rejoue 14, 21, 24, 47, 48 et 58 pour un ensemble de destinations.

## 4. Parcours complets

| Parcours | Résultat |
| --- | --- |
| A. GitHub normal, jusqu'à la ligne vérifiée | `PASS` |
| B. Notion normal, une seule écriture | `PASS` |
| C. Nouveau commit pendant la préparation ou l'approbation | `PASS` |
| D. Notion modifié avant, pendant et après l'envoi | `PASS`, limite du scénario 71 |
| E. Réponse perdue, aucun second envoi | `PASS` |
| F. GitHub réussi, Notion en échec | `PASS` |
| G. Hors ligne puis reprise | `PASS` |
| H. Document personnel : original gardé | `PASS` |
| I. Livrables mélangés, aucun fichier oublié | `PASS` |
| J. Deux projets isolés | `PASS` |
| K. Sauvegarde ancienne restaurée | `PASS` |
| L. Source jointe modifiée après l'aperçu | `PASS` |

**Interruptions :** neuf points de coupure, plus une coupure pendant la relecture. Aucun second envoi dans les dix cas.

## 5. Défauts trouvés pendant le développement

| ID | Priorité | Problème | Correction | Test |
| --- | --- | --- | --- | --- |
| G11-4A-01 | P1 | Depuis une mission, le projet de référence était cherché au mauvais endroit | Bon dossier racine | Tous les parcours GitHub |
| G11-4A-02 | P1 | Le script `github_pr` envoyait un dossier de mission sans contrôle | Refus ; usages ordinaires inchangés | `test_the_command_line_is_not_a_way_around…` |
| G11-4A-03 | P1 | Une page Notion suivie pouvait être modifiée sans passer par sa ligne | Refus, avec la bonne commande | `test_a_followed_block_is_not_changed…` |
| G11-4A-04 | P2 | Dépôt disparu avec une PR ouverte : aucune sortie possible | Refus écrit accepté si la relecture est impossible | `test_a_vanished_repository…` |
| G11-4A-05 | P2 | Un abandon ne disait pas ce qui restait ouvert à distance | Liste affichée et gardée | `test_giving_up_a_dossier…` |
| G11-4A-06 | P2 | « Garder » ou « reporter » était refusé sur une ligne `PROPOSE` | La ligne repasse d'abord à examiner | `test_keeping_a_difference…` |
| G11-4A-07 | P1 | Un texte Notion approuvé pour l'ancienne version redevenait vérifié après une relecture, alors que la source avait changé | L'approbation est liée aux sources et aux règles ; relu trop vieux, il reste `OBSOLETE` | `test_a_notion_text_approved_for_the_old_version…`, `test_a_rule_that_moves_during…` |
| G11-4A-08 | P2 | Publier le document sur GitHub rendait périmée la page Notion de la même ligne | La valeur écrite dans le document ne fait plus partie des sources | `test_publishing_the_file_does_not_make_the_page_old` |

G11-4A-08 a été trouvé en corrigeant le contre-audit. G11-4A-07 a été trouvé en relisant le code, après une première suite complète réussie.

## 6. Contre-audit de ChatGPT sur `931651d4`

Les trois constats sont confirmés dans le code et corrigés. Tests : `tests/test_publication_counter_audit.py`. Sur l'ancien code, 25 des 31 premiers cas échouent ; les 6 autres vérifient ce qui devait rester vrai, ou le nouveau module seul.

| ID | Défaut confirmé | Correction |
| --- | --- | --- |
| CA-606-01 | Un passage Notion privé donnait un avertissement, sans arrêter l'envoi. Seules les lignes identiques d'au moins 30 caractères étaient vues, dans une seule des commandes | Refus avant tout code, pour toutes les voies d'envoi (`/depot livrables`, `/depot travail`, `!github`, tableau de bord, script), titre et description compris. Sont privés : textes suivis, texte en attente, pages importées, y compris ceux du projet de référence. Casse, accents, ponctuation, retours à la ligne et balises ne trompent plus la comparaison. Textes illisibles : refus |
| CA-606-01, sortie | — | Accord écrit séparé, lié aux passages, aux octets, au dépôt et au commit ; puis aperçu et code. Le refus et les reçus ne citent jamais le texte |
| CA-606-02 | Un contenu identique sur `main` suffisait pour déclarer la PR fusionnée, même ouverte ou fermée | La fusion est lue sur GitHub : bonne PR, bon dépôt, bonne branche, vers `main`. Date et commit de fusion sont gardés comme preuve, revérifiée à chaque lecture du dossier. PR non relue : rien n'est déclaré publié |
| CA-606-03 | Une publication GitHub restait `VERIFIEE` après un changement de ses sources, et une PR fusionnée ensuite le devenait | Même règle que Notion : `OBSOLETE`, sauf jugement écrit après une nouvelle relecture. PR ouverte signalée. Une décision sur une ligne ne couvre plus les autres fichiers de cette ligne |

**Défaut de la correction, trouvé par CodeQL (P2).** Un fichier fabriqué pouvait bloquer la comparaison des textes privés pendant plusieurs minutes. Corrigé et testé. Quatre alertes de chemins sont aussi traitées : le dossier est maintenant choisi parmi ceux du disque, jamais construit depuis la demande.

**Trois attentes de tests G11-4A ont changé.** L'avertissement privé est devenu un refus. Une publication dont la source n'est plus lue devient `OBSOLETE`, sa fusion restant un fait. Une PR rouverte sur GitHub repasse de `ECHEC` à `TENTEE` ; en échange, un envoi exige maintenant un accord en cours.

Le prompt détaillé de ce contre-audit n'a pas été reçu : la correction part des trois intitulés transmis par Mathias.

### Second contre-audit, sur `eece441f` : CA-606-04

**Confirmé, P1.** Un fichier joint à une mission avec `avec` n'était plus suivi une fois la ligne `VERIFIE`.

| Élément | Constat |
| --- | --- |
| Preuve initiale | `config/reseau.yaml` joint, texte publié et vérifié, puis ce seul fichier modifié : ligne `VERIFIE`, destination `VERIFIEE`, aucune invalidation, clôture non bloquée |
| Cause | Les empreintes des fichiers joints étaient rangées dans la proposition. Le passage à `VERIFIE` remplaçait la proposition par une décision qui ne les gardait pas |
| Correction | Elles font partie du contexte de la ligne et des sources de chaque publication. Elles suivent aussi le document dans un dossier plus récent |
| Durée du suivi | Tant que le texte écrit avec elles est en place. Un nouveau texte publié les remplace ; `/changement detacher` arrête le suivi, avec une raison. Les fichiers joints ne deviennent donc pas des dépendances permanentes |
| Historique | La preuve de l'ancienne PR est gardée. Le dossier clos n'est pas modifié : un nouveau dossier rappelle la ligne |

**Défaut voisin trouvé en corrigeant (G11-4A-09, P2).** Deux documents d'une même mission, l'un joint à l'autre : publier le premier rendait le second périmé, alors que les deux textes avaient été audités ensemble. Le retour du texte prévu par la même mission ne compte plus comme un changement ; un autre texte compte toujours.

Tests : `tests/test_joined_sources_after_publication.py`, 18 cas. Sur `eece441f`, 17 échouent ; le dernier vérifie qu'un changement indépendant ne rouvre rien.

| Scénario demandé | Test | Résultat |
| --- | --- | --- |
| Parcours principal et A, dossier ouvert | `test_a_the_joined_source…`, `test_a_person_settles_it_once…` | `PASS` |
| B, après clôture | `test_b_after_a_final_closure…`, `test_b_a_line_reopened…` | `PASS` |
| C, GitHub et Notion | `test_c_github_and_notion…` | `PASS` |
| D, E, F : supprimée, déplacée, illisible | `test_d_e_f_a_lost_or_moved_source…` | `PASS` |
| G, changement indépendant | `test_g_an_independent_change…` | `PASS` |
| H, sources différentes par ligne | `test_h_each_line…` | `PASS` |
| I, restauration puis modification | `test_i_a_restored_dossier…` | `PASS` |
| J, même chemin dans deux projets | `test_j_two_projects…` | `PASS` |
| Publication incertaine avant le changement | `test_an_uncertain_publication…` | `PASS` |

**À savoir.** Une source jointe compte pour toutes les lignes de sa mission, comme depuis G11-3. Un fichier déplacé sans modification fait aussi relire la ligne, puis il est suivi à sa nouvelle place.

## 7. Contrôles

| Contrôle | Environnement | Résultat |
| --- | --- | --- |
| Suite complète | Python 3.13 local, code du second contre-audit (CA-606-04) | 5 575 réussis, 23 ignorés, 0 échec |
| Tests ciblés publications, GitHub et Notion | Python 3.12, même code | 188 réussis |
| `make validate`, Ruff, mypy | Local | Réussis, 251 fichiers |
| Lire, actualiser, écrire, relire, PR brouillon, pannes | OpenClaw 2026.12.21 réel, réseau coupé, faux services | `NATIVE_REMOTE=PASS`, quatre étapes, une par une |
| Commandes de consultation, réglages, taille des demandes | OpenClaw 2026.12.21 réel | `NATIVE_DESTINATIONS=PASS`, `NATIVE_SCHEMA=PASS`, `PROMPT_SIZE=PASS` |
| ShellCheck | Version 0.9.0 locale | **Échec local** : remarque SC2317 déjà présente sur `main`, aucun script modifié. Fait foi : le contrôle GitHub |
| Mesure G11-1B | 54 cas figés | 101 sur 138, précision 80,9 %, aucun recul |

**Durée des tests sur GitHub.** Sur une machine lente, la suite Python 3.13 dépasse 12 minutes et GitHub coupait le contrôle avant la fin. `main` en prenait déjà jusqu'à 10. La limite de temps passe à 20 minutes, comme pour le contrôle Fedora 45. Aucun test ni seuil de qualité n'est modifié.

Les contrôles GitHub du commit exact sont ceux affichés par la PR. Un résultat ne passe jamais d'un commit à un autre.

**Non-régression.** Jeu figé `4894801b…` inchangé. Les tests CA-604-01 à 10, CA-605-01 à 06 et G11-3-01 à 05 passent sans modification. Le jeu réservé n'a pas été consulté.

## 8. Limites

- **Notion :** pas d'écriture conditionnelle. Un mot tapé pendant l'envoi peut être perdu, sans détection garantie.
- Un bloc Notion à la fois, en texte simple. Pas de création, de déplacement ni de suppression.
- GitHub : textes seulement, branche `main` seulement. PDF, Word, PowerPoint et images se placent à la main, sans vérification automatique.
- Un dépôt dont GitHub coupe la liste des fichiers ne peut pas être vérifié.
- `/depot verifier` traite une ligne à la fois. `/depot actualiser` les reconnaît toutes.
- **Textes privés :** six mots de suite, ou une ligne courte entière, sont reconnus. Une reformulation, une traduction, un mot isolé ou un texte Notion que ClawFedora n'a jamais lu échappent à ce contrôle. Un dossier copié hors d'un projet n'est pas contrôlé.
- Un dépôt privé suit la même règle qu'un dépôt public : sa visibilité peut changer.
- La comparaison d'un schéma et de son SVG porte sur les valeurs chiffrées, pas sur le dessin.
- Le fichier `VERSION`, sans extension, n'est pas lu par l'import réel : une ligne qui en dépend revient à examiner. Comportement antérieur, non modifié ici.
- Aucune surveillance : un état distant date de la dernière lecture demandée.
- Les messages d'erreur réels de GitHub et de Notion peuvent être plus variés que ceux du faux service. En cas de doute, l'état est `INCERTAINE`.

## 9. Pillow, sujet séparé

L'exception CVE-2026-137940 est traitée dans une PR séparée, sur décision de Mathias du 28 décembre 2026. **Rien n'est changé ici.**

## 10. Suites

| Lot | Obligation |
| --- | --- |
| G11-4B | Approbation groupée, publications coordonnées |
| G11-5A | Parties C des scénarios ci-dessus, dans OpenClaw réel ; scénario 37 ; jeu réservé |
| Après G11-4 | Découper `change_dossier.py`, sans changer son comportement |
| G11-5B | Vrais comptes de test, Fedora, B580 |

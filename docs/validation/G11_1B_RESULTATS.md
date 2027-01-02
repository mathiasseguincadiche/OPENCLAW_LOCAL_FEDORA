# G11-1B — Nouveau moteur de repérage : résultats

[← Jeu de référence G11-1](G11_1_REFERENCE.md) · [Mesure du moteur d'avant](G11_1_RESULTATS.md) · [Matrice G11](G11_MATRICE_QUALIFICATION.md)

**Le moteur retrouve 101 conséquences sur 138 (73,2 %) au lieu de 53.** Quand il demande une lecture, il a raison huit fois sur dix (80,9 %) au lieu de quatre. Il ne saute plus aucun document sans le dire.

**Mais tout le gain de rappel vient des projets inventés.** Sur les 15 changements réels d'OpsDesk, il retrouve 12 conséquences sur 35, **comme avant**, avec 45,2 % de précision. Les projets inventés ont servi à le régler : ils ne prouvent pas qu'il est aussi bon ailleurs.

Mesuré le 27 décembre 2026 dans un conteneur Linux. Rien n'est mesuré sur le PC Fedora. Contrôle fait par Claude sur son propre travail : il n'est pas indépendant. Le contre-audit de ChatGPT reste à faire.

## Ce que fait le moteur

Il compare deux états d'un projet, deux dossiers ou deux commits, et rend une liste de documents à relire. Une ligne par document, avec ses raisons.

| Il cherche | Exemple |
| --- | --- |
| Une ancienne valeur encore écrite | Le port 9443 a changé, un guide le donne encore |
| Une ancienne version, un ancien réseau, une ancienne durée | « trois semaines » alors que la source passe de 21 à 45 jours |
| Une liste ou un compte dépassé | « trois conteneurs » après l'ajout d'un quatrième |
| Un fichier, un dossier ou un titre disparu mais encore cité | Lien cassé |
| Une règle écrite par toi | « Si `supervision/` change, relire l'exploitation » |
| Un schéma et son export | `.drawio` modifié, `.svg` inchangé |
| Des fichiers souvent modifiés ensemble | Au moins trois fois, dans l'historique local |

Il lit le Markdown, les textes simples, Mermaid, et le texte **visible** des SVG et Draw.io. Il ne modifie rien, n'appelle ni modèle ni réseau, et ne garde rien.

### Entrées

| Entrée | Obligatoire | Sans elle |
| --- | --- | --- |
| Le projet, dossier ou clone Git | Oui | — |
| L'état précédent | Non | Mode « noms seuls », annoncé : anciennes valeurs, déplacements et suppressions restent inconnus |
| Les fichiers modifiés, 25 au plus | Non si l'état précédent est fourni | Le moteur les trouve, 500 au plus |
| Le contrat `.github/clawfedora-doc-contract.json` | Non | « Contrat absent » |
| L'historique Git local | Non | « Historique absent » ou « partiel » |

### Résultat

| Catégorie | Quand | Certitude |
| --- | --- | --- |
| `CONTRADICTION` | Version d'une règle qui diffère, lien ou ancre cassé, chemin supprimé encore cité | Démontrée, avec la ligne |
| `DECLARED` | Une règle du projet le demande | Choix de Mathias |
| `OBSERVED` | Le document cite un fichier modifié | Citation certaine, conséquence non |
| `COMPUTED` | Une ancienne valeur est encore écrite, ou un autre calcul | Indice |
| `NOT_CHECKED` | Lien impossible à vérifier dans une copie incomplète | Aucune |
| `SUGGESTED` | **Jamais produite ici** : elle est réservée à un agent | — |

> **Depuis le 2 janvier 2027 :** un chemin supprimé, seulement cité sans lien, est « à relire maintenant » et n'est plus dit démontré ([détail](G11_6_RESULTATS.md#29-après-la-fusion--troisième-jeu-réservé-et-contradictions-sans-preuve)). Le tableau ci-dessus décrit le moteur de G11-1B.

Une ancienne valeur encore écrite reste un **indice**. Le même nombre peut parler d'autre chose.

**Deux listes, rien de caché.** `NOW` : à relire maintenant. `LATER` : indices plus faibles. Une contradiction, une règle ou un indice fort va toujours dans `NOW`. Les indices moyens complètent jusqu'à la taille habituelle du projet ; le reste va dans `LATER`, avec sa raison.

Chaque document a un état : lu, lu en partie, sans texte visible, illisible, format non lu, trop gros, limite globale, absent de la copie. Journaux de versions, archives et preuves datées sont lus, mais jamais proposés ; ils sont listés à part.

Les anciens champs (`direct_references`, `potential_review`, `documents_scanned`, `assessment`) restent présents. `schema` passe à 2.

## Utiliser

Deux commits d'un clone, en phrases simples :

```bash
.venv/bin/python -m clawfedora.document_impact --path CLONE --base SHA_AVANT --target SHA_APRES --text
```

Deux dossiers :

```bash
.venv/bin/python -m clawfedora.document_impact --path APRES --before AVANT --text
```

Dans OpenClaw, `clawfedora_impact` accepte maintenant `base_scope`, la copie précédente. Les anciens appels marchent toujours. La réponse est raccourcie à 24 000 octets, et chaque coupe est comptée dans `totals`.

[Écrire une règle de relecture](../GITHUB_DOCUMENTARY_COHERENCE.md#règle-de-relecture).

## Ce qui a été mesuré

| Élément | Valeur |
| --- | --- |
| Commit du moteur | `8b9ed29bb542f2b42706f9e44fe83344b28ad88e` |
| `document_impact.py` | `93680ca08a9f8946e6af767f714eb45ff02633791162923a1ebd0e5876e6b1a8` |
| `document_signals.py` | `95b9a4b0d7d22b8c8390d7438d1c3a9807e2cb73f636dadf1f80763017e7acf2` |
| `document_states.py` | `bc2239c01306adad0e5f2ade6c876750fab067fab47cfe57a0aa81ce87a7703b` |
| `github_document_coherence.py` | `17a94253339882c3f91ead097a9ff9809768046e7860c182ea902f24b7d329f0` |
| Jeu réconcilié, inchangé | `4894801b3ac0e8dd844d5071bda94c4bd948190b7b9715984ac1d3c6b2e7aa52` |
| Détail complet | [`campagne-g11-1b.json`](../../tests/fixtures/g11-1/campagne-g11-1b.json) |
| Avant | [`campagne-initiale.json`](../../tests/fixtures/g11-1/campagne-initiale.json), non modifiée |

Trois campagnes donnent exactement le même résultat, durées mises à part. L'ancien moteur, rejoué depuis `24541658`, redonne aussi à l'identique la mesure publiée en G11-1A.

Le moteur reçoit ce qu'un vrai projet fournit : l'état précédent, les règles, le passé, les trous de la copie. **Il ne reçoit aucune réponse.** Un test vérifie qu'il ne contient ni nom de cas, ni nom de projet mesuré.

## Avant et après

**« Proposé » ne compte que la liste `NOW`.** La liste `LATER` contient 28 lignes de plus sur les 54 cas : 2 conséquences obligatoires, 2 lectures possibles et 24 inutiles. Les 2 obligatoires comptent comme oubliées.

### Tous les cas (54)

| Indicateur | Avant | Après | Écart | Verdict |
| --- | --- | --- | --- | --- |
| Rappel global | 53 / 138 (38,4 %) | 101 / 138 (73,2 %) | +34,8 points | Mieux |
| Contradictions déterministes | 7 / 10 (70,0 %) | 10 / 10 (100,0 %) | +30,0 points | **Tenu** (toutes) |
| Relations déclarées | 11 / 18 (61,1 %) | 18 / 18 (100,0 %) | +38,9 points | **Tenu** (toutes) |
| Conséquences implicites | 35 / 110 (31,8 %) | 73 / 110 (66,4 %) | +34,5 points | ≥ 50 % atteint |
| Oubliées | 85 | 37 | -48 | Mieux |
| Précision | 61 / 152 (40,1 %) | 110 / 136 (80,9 %) | +40,8 points | ≥ 50 % atteint |
| Suggestions inutiles | 91 | 26 | -65 | Mieux |
| Documents lus | 1160 | 1930 | +770 | Mieux |
| Non lus, nommés avec une raison | 363 | 147 | -216 | — |
| Ignorés sans le dire | 554 | 0 | -554 | **Tenu** (0) |
| Non analysables, selon le jeu | 67 | 67 | +0 | — |
| Lecture demandée, moyenne | 2,5 | 2,0 | -0,5 | **Tenu** (10 au plus) |
| Lecture demandée, maximum | 6 | 10 | +4 | Dans son plafond |
| Plafonds dépassés | 11 | 0 | -11 | **Tenu** |
| Durée de tous les cas | 0,34 s | 2,42 s | × 7 | Plus lent |
| Cas sans conséquence, laissés sans bruit | 3 / 14 | 13 / 14 | +10 | Mieux |

### Sans OPS-008 (53)

| Indicateur | Avant | Après | Écart | Verdict |
| --- | --- | --- | --- | --- |
| Rappel global | 53 / 116 (45,7 %) | 101 / 116 (87,1 %) | +41,4 points | Mieux |
| Contradictions déterministes | 7 / 10 (70,0 %) | 10 / 10 (100,0 %) | +30,0 points | **Tenu** (toutes) |
| Relations déclarées | 11 / 18 (61,1 %) | 18 / 18 (100,0 %) | +38,9 points | **Tenu** (toutes) |
| Conséquences implicites | 35 / 88 (39,8 %) | 73 / 88 (83,0 %) | +43,2 points | ≥ 50 % atteint |
| Oubliées | 63 | 15 | -48 | Mieux |
| Précision | 61 / 152 (40,1 %) | 110 / 136 (80,9 %) | +40,8 points | ≥ 50 % atteint |
| Suggestions inutiles | 91 | 26 | -65 | Mieux |
| Documents lus | 1106 | 1839 | +733 | Mieux |
| Non lus, nommés avec une raison | 363 | 141 | -222 | — |
| Ignorés sans le dire | 511 | 0 | -511 | **Tenu** (0) |
| Non analysables, selon le jeu | 65 | 65 | +0 | — |
| Lecture demandée, moyenne | 2,5 | 2,0 | -0,5 | **Tenu** (10 au plus) |
| Lecture demandée, maximum | 6 | 10 | +4 | Dans son plafond |
| Plafonds dépassés | 11 | 0 | -11 | **Tenu** |
| Durée de tous les cas | 0,31 s | 2,30 s | × 7 | Plus lent |
| Cas sans conséquence, laissés sans bruit | 3 / 14 | 13 / 14 | +10 | Mieux |

### Projets inventés (39)

| Indicateur | Avant | Après | Écart | Verdict |
| --- | --- | --- | --- | --- |
| Rappel global | 41 / 103 (39,8 %) | 89 / 103 (86,4 %) | +46,6 points | Mieux |
| Contradictions déterministes | 7 / 10 (70,0 %) | 10 / 10 (100,0 %) | +30,0 points | **Tenu** (toutes) |
| Relations déclarées | 11 / 18 (61,1 %) | 18 / 18 (100,0 %) | +38,9 points | **Tenu** (toutes) |
| Conséquences implicites | 23 / 75 (30,7 %) | 61 / 75 (81,3 %) | +50,7 points | ≥ 50 % atteint |
| Oubliées | 62 | 14 | -48 | Mieux |
| Précision | 47 / 120 (39,2 %) | 96 / 105 (91,4 %) | +52,3 points | ≥ 50 % atteint |
| Suggestions inutiles | 73 | 9 | -64 | Mieux |
| Documents lus | 508 | 938 | +430 | Mieux |
| Non lus, nommés avec une raison | 363 | 56 | -307 | — |
| Ignorés sans le dire | 123 | 0 | -123 | **Tenu** (0) |
| Non analysables, selon le jeu | 33 | 33 | +0 | — |
| Lecture demandée, moyenne | 2,6 | 2,0 | -0,6 | **Tenu** (10 au plus) |
| Lecture demandée, maximum | 6 | 8 | +2 | Dans son plafond |
| Plafonds dépassés | 11 | 0 | -11 | **Tenu** |
| Durée de tous les cas | 0,10 s | 0,82 s | × 8 | Plus lent |
| Cas sans conséquence, laissés sans bruit | 2 / 9 | 9 / 9 | +7 | Mieux |

### OpsDesk (15)

| Indicateur | Avant | Après | Écart | Verdict |
| --- | --- | --- | --- | --- |
| Rappel global | 12 / 35 (34,3 %) | 12 / 35 (34,3 %) | +0,0 points | Égal |
| Conséquences implicites | 12 / 35 (34,3 %) | 12 / 35 (34,3 %) | +0,0 points | **< 50 %, non atteint** ; égal |
| Oubliées | 23 | 23 | +0 | Égal |
| Précision | 14 / 32 (43,8 %) | 14 / 31 (45,2 %) | +1,4 points | **< 50 %, non atteint** |
| Suggestions inutiles | 18 | 17 | -1 | Mieux |
| Documents lus | 652 | 992 | +340 | Mieux |
| Non lus, nommés avec une raison | 0 | 91 | +91 | — |
| Ignorés sans le dire | 431 | 0 | -431 | **Tenu** (0) |
| Non analysables, selon le jeu | 34 | 34 | +0 | — |
| Lecture demandée, moyenne | 2,1 | 2,1 | -0,1 | **Tenu** (10 au plus) |
| Lecture demandée, maximum | 5 | 10 | +5 | Dans son plafond |
| Plafonds dépassés | 0 | 0 | +0 | **Tenu** |
| Durée de tous les cas | 0,23 s | 1,60 s | × 7 | Plus lent |
| Cas sans conséquence, laissés sans bruit | 1 / 5 | 4 / 5 | +3 | Mieux |

### OpsDesk sans OPS-008 (14)

| Indicateur | Avant | Après | Écart | Verdict |
| --- | --- | --- | --- | --- |
| Rappel global | 12 / 13 (92,3 %) | 12 / 13 (92,3 %) | +0,0 points | Égal |
| Conséquences implicites | 12 / 13 (92,3 %) | 12 / 13 (92,3 %) | +0,0 points | ≥ 50 % atteint ; égal |
| Oubliées | 1 | 1 | +0 | Égal |
| Précision | 14 / 32 (43,8 %) | 14 / 31 (45,2 %) | +1,4 points | **< 50 %, non atteint** |
| Suggestions inutiles | 18 | 17 | -1 | Mieux |
| Documents lus | 598 | 901 | +303 | Mieux |
| Non lus, nommés avec une raison | 0 | 85 | +85 | — |
| Ignorés sans le dire | 388 | 0 | -388 | **Tenu** (0) |
| Non analysables, selon le jeu | 32 | 32 | +0 | — |
| Lecture demandée, moyenne | 2,3 | 2,2 | -0,1 | **Tenu** (10 au plus) |
| Lecture demandée, maximum | 5 | 10 | +5 | Dans son plafond |
| Plafonds dépassés | 0 | 0 | +0 | **Tenu** |
| Durée de tous les cas | 0,21 s | 1,49 s | × 7 | Plus lent |
| Cas sans conséquence, laissés sans bruit | 1 / 5 | 4 / 5 | +3 | Mieux |

## Critères

| N° | Critère bloquant | Résultat | Verdict |
| --- | --- | --- | --- |
| 1 | Déclarées et déterministes lisibles : toutes | 28 sur 28 | Tenu |
| 2 | Aucun document ignoré sans le dire | 0, contre 554 | Tenu |
| 3 | Rien d'utile perdu | Aucune conséquence obligatoire perdue. Une lecture facultative est passée dans `LATER` : `docs/architecture.md` de SYN-001 | Tenu, avec cette réserve |
| 4 | Aucune contradiction affirmée à tort | 10 affirmées, 10 justes | Tenu |
| 5 | Rappel implicite en progrès | 35 → 73 sur 110. **OpsDesk : 12 → 12** | Tenu au total seulement |
| 6 | Plafonds de lecture, option A | 0 dépassement ; moyenne 2,0 | Tenu |
| 7 | Déplacements et renommages reconnus | SYN-010, 016 et 029, certitude indiquée | Tenu |
| 8 | Limites de lecture dites | Une raison pour chaque document non lu | Tenu |

| Objectif non bloquant | Résultat | Verdict |
| --- | --- | --- |
| Rappel implicite ≥ 50 % | 66,4 % au total ; 34,3 % sur OpsDesk | Atteint au total, **non atteint sur OpsDesk** |
| Précision ≥ 50 % | 80,9 % au total ; 45,2 % sur OpsDesk | Atteint au total, **non atteint sur OpsDesk** |

### Critère 6 : option A

Mathias a validé l'option A avant le code. Plafond d'un cas = le plus grand du plafond ordinaire et du nombre de conséquences implicites lisibles. Cela change cinq cas : SYN-003 (4 → 6), SYN-004 (4 → 7), SYN-005 (4 → 6), SYN-013 (4 → 8) et OPS-008 (14 → 22).

Cette règle utilise les réponses. Elle existe donc **seulement dans l'outil de mesure**. En usage réel, le moteur ne connaît que le plafond ordinaire, et s'en sert pour ranger les deux listes, jamais pour cacher une ligne.

Le tableau garde les 11 dépassements publiés en G11-1A avec l'ancienne règle. Avec l'option A, l'ancien moteur en aurait 7.

## Le même essai sur l'historique

Second contrôle, avec des commits **jamais utilisés comme cas** pour la plupart. Question posée : le moteur désigne-t-il les documents que l'auteur a vraiment changés dans le même commit ? Le moteur voit la partie technique du commit et les documents d'avant.

| Dépôt, commits mesurés | Moteur | Retrouvés | Justes | Documents par commit |
| --- | --- | --- | --- | --- |
| OpsDesk, 30 | Avant | 49 / 163 (30 %) | 49 / 136 (36 %) | 4,5 |
| | Après, `NOW` | 55 / 163 (34 %) | 55 / 134 (41 %) | 4,5 |
| | Après, les deux listes | 62 / 163 (38 %) | 62 / 168 (37 %) | 5,6 |
| ClawFedora, 49 | Avant | 37 / 190 (19 %) | 37 / 136 (27 %) | 2,8 |
| | Après, `NOW` | 45 / 190 (24 %) | 45 / 152 (30 %) | 3,1 |
| | Après, les deux listes | 86 / 190 (45 %) | 86 / 380 (23 %) | 7,8 |

**Le progrès est réel mais petit.** Cet essai est sévère : un auteur change aussi des pages sans rapport, et oublie des pages fausses. Il a servi à retirer du bruit, donc il n'est pas neutre non plus. Un commit sur deux (OpsDesk) et un sur neuf (ClawFedora) ont été pris, dans l'ordre. Le script d'essai n'est pas dans le dépôt : ces nombres sont indicatifs et ne servent à aucun critère.

## Régressions et défauts restants

- **OpsDesk n'avance pas.** Le seul oubli hors OPS-008 est `docs/contrat-applicatif.md` dans OPS-014 : un essai de l'interface est ajouté à la CI, et la page dit encore qu'il n'existe aucun test de l'interface.
- **OPS-008 reste entier** : 22 oublis. Il faut comprendre qu'un nouveau contrôle interdit certains fichiers. Aucune règle spéciale n'a été écrite pour lui.
- **12 suggestions inutiles nouvelles**, contre 77 retirées. Dix sont dans deux cas OpsDesk. OPS-001 : une valeur d'exemple retirée d'un programme, toujours citée comme preuve ailleurs. OPS-006 : une grosse modification de la CI, où quatre pages citent un nom retiré du seul script de contrôle.
- **Plus lent** : environ sept fois. Médiane 11 ms par projet inventé, 97 ms pour OpsDesk, 0,4 s pour le cas le plus long.
- **Synonymes et phrases sans valeur** échappent toujours : SYN-004, SYN-036, et `docs/reprise.md` de SYN-032.
- **Deux schémas de SYN-003** sont dans la seconde liste : après un ajout, un schéma est incomplet, pas faux.
- **Neuf oublis restent inévitables** : huit fichiers Word et un document absent.
- Un secret écrit sous un nom ordinaire, sans `password`, `token` ou mot voisin, et de moins de 24 caractères, pourrait apparaître comme « ancienne valeur » dans le rapport. Le rapport reste local.

## Taille

| Documents | Durée | Mémoire du processus |
| --- | --- | --- |
| 350 | 0,3 s | 41 Mio |
| 362 | 0,3 s | 42 Mio |
| 2 000 | 1,5 s | 103 Mio |
| 5 000 | 3,5 s | 210 Mio |

Projets inventés, deux copies, dans le conteneur : à refaire sur le PC. Au-delà de 5 000 documents ou de 24 Mo de texte, les suivants sont nommés « limite globale ». Au-delà de 20 000 fichiers, refus clair.

ClawFedora lui-même : 358 documents lus, 1 format non lu, 302 fichiers modifiés entre deux commits éloignés, 11 s.

**L'import GitHub garde sa propre limite** de 240 fichiers texte. Elle n'est pas changée ici : c'est G11-3. L'import nomme désormais les fichiers laissés de côté, sauf ceux au nom confidentiel, seulement comptés.

## Choix

| Choix | Raison |
| --- | --- |
| Deux modules de plus : `document_states.py` (dossiers, commits, déplacements) et `document_signals.py` (lecture des textes) | L'étude n'en prévoyait aucun. Un seul fichier aurait dépassé 1 700 lignes |
| Aucune dépendance, base ou service de plus | Tout se recalcule à chaque fois |
| Un mot présent dans trop de pages devient un indice faible | Il ne désigne plus rien |
| Une valeur retirée ici mais encore employée dans un autre fichier technique devient un indice faible | Elle n'est pas vraiment retirée |
| Liens et contrat existants réutilisés | Une seule façon de juger une version ou un lien |
| Aucune règle ajoutée au contrat de ce dépôt | C'est une décision de Mathias |

## Scénarios de la matrice

Partie logicielle du **repérage** seulement, sur données inventées. Le dossier, la clôture et le PC restent `NOT_RUN`. Les tests sont dans `tests/test_document_impact.py`, sauf mention.

| N° | Contrôlé par | Verdict |
| --- | --- | --- |
| 1 | `test_version_declaree_qui_diverge`, `test_version_majeure_et_reseau_retires` | `PASS` |
| 2 | `test_ajout_d_un_membre_designe_les_listes_et_les_comptes` | `PASS` |
| 3 | SYN-008, dans `test_g11_mesure.py` | `PASS` |
| 4 | `test_deplacement_certain` | `PASS` |
| 5 | `test_dossier_deplace_et_page_deplacee` ; dix fichiers dans la mesure de taille | `PASS` ; un déplacement par ligne, sans regroupement |
| 6 | `test_titre_supprime_et_lien_casse_par_la_page` | `PASS` |
| 7 | `test_commande_retiree_d_une_procedure` | `PASS` |
| 8 | `test_regle_de_relecture` | `PASS` |
| 10 | `test_texte_des_schemas` | `PASS` |
| 26 | `test_un_document_plusieurs_motifs_une_seule_ligne` ; un seul niveau de suite | `PASS` |
| 27 | `test_historique_absent_ne_bloque_rien` | `PASS` |
| 28 | Copie ancienne : `test_mode_noms_seuls_est_annonce` | Repérage `PASS` ; dossier `NOT_RUN`, G11-2 |
| 29 | `test_exclusions_de_l_import_github` | `PASS` |
| 30 | `test_tailles`, mesure ci-dessus | `PASS` ; PC `NOT_RUN` |
| 32 | SYN-011, SYN-012 et SYN-039 | `PASS` |
| 33 | `test_changement_sans_effet` | Repérage `PASS` ; clôture automatique `NOT_RUN`, G11-2 |
| 41 | `test_chaque_document_a_un_etat` | `PASS` |
| 42 | `test_ancien_port_encore_ecrit` | `PASS` |
| 43 | `test_historique_absent_ne_bloque_rien` | `PASS` |
| 72 | Cette page | Critères bloquants tenus, avec réserves |

## Jeu réservé

ChatGPT a écrit douze scénarios, gardés hors du dépôt. Claude n'a reçu que leur empreinte :

`75ca836dd4fa292d51b512d8dc4df5e29c2746f256ca16a44c049a4dc922461f`

Il n'a ni vu, ni demandé, ni deviné leur contenu. Ils serviront une fois, en G11-5A. **C'est le seul contrôle qui dira si ce moteur se généralise.**

## Refaire la mesure

```bash
PYTHONPATH=src .venv/bin/python scripts/validation/g11_mesure.py mesurer --reference tests/fixtures/g11-1/reference.json --controles --opsdesk CLONE > apres.json
```

```bash
PYTHONPATH=src .venv/bin/python scripts/validation/g11_mesure.py comparer-campagnes tests/fixtures/g11-1/campagne-initiale.json apres.json
```

`perdues` doit être vide. `reculees` nomme les lectures facultatives passées dans la seconde liste. Pour l'ancien moteur, faire la même mesure dans une copie au commit `24541658`.

## Détail par cas

« Lecture » ne compte pas les contradictions ni les règles déclarées. Le plafond est celui de l'option A.

| Cas | Retrouvées, avant → après / attendues | Encore oubliées | Inutiles, avant → après | Inutiles nouvelles | Lecture / plafond |
| --- | --- | --- | --- | --- | --- |
| SYN-001 | 1 → 5 / 6 | `docs/livrables/dossier-exploitation.docx` (illisible) | 3 → 0 | — | 4 / 4 |
| SYN-002 | 1 → 2 / 2 | — | 5 → 1 | — | 1 / 4 |
| SYN-003 | 3 → 5 / 8 | `docs/livrables/dossier-exploitation.docx` (illisible), `docs/schemas/architecture.drawio` (seconde liste), `docs/schemas/architecture.svg` (seconde liste) | 3 → 0 | — | 4 / 6 |
| SYN-004 | 3 → 7 / 9 | `docs/depannage.md`, `docs/livrables/dossier-exploitation.docx` (illisible) | 3 → 0 | — | 6 / 7 |
| SYN-005 | 3 → 7 / 8 | `docs/livrables/dossier-exploitation.docx` (illisible) | 3 → 0 | — | 6 / 6 |
| SYN-006 | 1 → 2 / 2 | — | 0 → 0 | — | 2 / 4 |
| SYN-007 | 1 → 2 / 2 | — | 5 → 1 | — | 2 / 4 |
| SYN-008 | 1 → 3 / 3 | — | 5 → 1 | — | 4 / 4 |
| SYN-009 | 1 → 1 / 1 | — | 5 → 1 | — | 1 / 4 |
| SYN-010 | 1 → 1 / 1 | — | 0 → 0 | — | 0 / 4 |
| SYN-011 | 0 → 0 / 0 | — | 0 → 0 | — | 0 / 4 |
| SYN-012 | 0 → 0 / 0 | — | 0 → 0 | — | 0 / 4 |
| SYN-013 | 4 → 9 / 10 | `docs/livrables/dossier-exploitation.docx` (illisible) | 3 → 0 | — | 8 / 8 |
| SYN-014 | 0 → 0 / 0 | — | 1 → 0 | — | 1 / 4 |
| SYN-015 | 1 → 2 / 2 | — | 1 → 0 | — | 0 / 4 |
| SYN-016 | 2 → 2 / 2 | — | 0 → 0 | — | 0 / 4 |
| SYN-017 | 0 → 0 / 0 | — | 2 → 0 | — | 0 / 4 |
| SYN-018 | 1 → 1 / 1 | — | 0 → 0 | — | 2 / 4 |
| SYN-019 | 1 → 4 / 6 | `docs/livrables/dossier-exploitation.docx` (illisible), `docs/restauration.md` (illisible) | 3 → 0 | — | 4 / 4 |
| SYN-020 | 1 → 1 / 1 | — | 0 → 0 | — | 0 / 4 |
| SYN-021 | 0 → 0 / 0 | — | 6 → 0 | — | 0 / 4 |
| SYN-022 | 1 → 3 / 3 | — | 3 → 0 | — | 3 / 5 |
| SYN-023 | 1 → 3 / 3 | — | 4 → 2 | — | 5 / 5 |
| SYN-024 | 0 → 1 / 1 | — | 3 → 0 | — | 1 / 5 |
| SYN-025 | 2 → 2 / 3 | `docs/livrables/presentation-direction.docx` (illisible) | 1 → 0 | — | 2 / 5 |
| SYN-026 | 0 → 0 / 0 | — | 3 → 0 | — | 0 / 5 |
| SYN-027 | 0 → 3 / 3 | — | 0 → 0 | — | 1 / 5 |
| SYN-028 | 1 → 3 / 3 | — | 0 → 0 | — | 1 / 5 |
| SYN-029 | 1 → 1 / 1 | — | 0 → 0 | — | 0 / 5 |
| SYN-030 | 2 → 2 / 2 | — | 0 → 0 | — | 0 / 4 |
| SYN-031 | 0 → 4 / 4 | — | 0 → 0 | — | 2 / 5 |
| SYN-032 | 3 → 4 / 6 | `docs/livrables/presentation-direction.docx` (illisible), `docs/reprise.md` | 2 → 0 | — | 5 / 5 |
| SYN-033 | 1 → 2 / 2 | — | 0 → 0 | — | 2 / aucun |
| SYN-034 | 0 → 0 / 0 | — | 1 → 0 | — | 0 / aucun |
| SYN-035 | 1 → 1 / 1 | — | 3 → 2 | `docs/annexe-commandes.md` | 3 / 4 |
| SYN-036 | 2 → 3 / 4 | `docs/audit-interne.md` | 2 → 0 | — | 3 / 4 |
| SYN-037 | 0 → 0 / 0 | — | 2 → 0 | — | 0 / 4 |
| SYN-038 | 0 → 3 / 3 | — | 0 → 1 | `docs/s07/installation.md` | 4 / 91 |
| SYN-039 | 0 → 0 / 0 | — | 1 → 0 | — | 0 / 4 |
| OPS-001 | 1 → 1 / 1 | — | 1 → 5 | `docs/evaluations.md`, `docs/livraison.md`, `docs/preuves.md`, `docs/versions.md` | 6 / 10 |
| OPS-002 | 1 → 1 / 1 | — | 1 → 1 | — | 2 / 11 |
| OPS-003 | 0 → 0 / 0 | — | 0 → 0 | — | 0 / 14 |
| OPS-004 | 1 → 1 / 1 | — | 1 → 0 | — | 2 / 8 |
| OPS-005 | 1 → 1 / 1 | — | 2 → 2 | — | 3 / 11 |
| OPS-006 | 2 → 2 / 2 | — | 3 → 8 | `docs/adr/ADR-02-ci-ghcr-digests.md`, `docs/architecture.md`, `docs/ci-applicative.md`, `docs/diagrams/architecture-globale.drawio`, `docs/exploitation-day2.md`, `docs/provenance.md` | 10 / 12 |
| OPS-007 | 0 → 0 / 0 | — | 1 → 1 | — | 1 / 14 |
| OPS-008 | 0 → 0 / 22 | 22 documents, tous ceux du cas | 0 → 0 | — | 0 / 22 |
| OPS-009 | 2 → 2 / 2 | — | 1 → 0 | — | 3 / 8 |
| OPS-010 | 0 → 0 / 0 | — | 2 → 0 | — | 0 / 11 |
| OPS-011 | 1 → 1 / 1 | — | 0 → 0 | — | 1 / 12 |
| OPS-012 | 1 → 1 / 1 | — | 0 → 0 | — | 1 / 12 |
| OPS-013 | 0 → 0 / 0 | — | 2 → 0 | — | 0 / 11 |
| OPS-014 | 2 → 2 / 3 | `docs/contrat-applicatif.md` | 1 → 0 | — | 2 / 8 |
| OPS-015 | 0 → 0 / 0 | — | 3 → 0 | — | 0 / 14 |

SYN-019 : `docs/restauration.md` est absent de la copie. Le moteur le nomme comme non lu ; le jeu le compte comme oublié.

# G11-1A — Mesure initiale du moteur actuel

[← Jeu de référence G11-1](G11_1_REFERENCE.md) · [Arbitrage](G11_1_ARBITRAGE.md) · [Matrice G11](G11_MATRICE_QUALIFICATION.md)

**Page historique :** elle décrit l'ancien moteur et n'est plus modifiée, sauf ce renvoi vers les [résultats de G11-1B](G11_1B_RESULTATS.md).

**Le vrai moteur, non modifié, retrouve 53 conséquences sur 138 (38,4 %).** Quand il propose un document, il a raison quatre fois sur dix (40,1 %). C'est le point de départ de G11-1B, pas une réussite.

Mesuré le 27 décembre 2026 dans un conteneur Linux, sur des données inventées et des commits publics d'OpsDesk. Rien n'est mesuré sur le PC Fedora.

## Ce qui a été mesuré

| Élément | Valeur |
| --- | --- |
| Moteur | `clawfedora.document_impact.inspect`, commit `c3fa3a63d1ab38993c6bf7dd84472ae2f6216765` |
| Fichier du moteur, SHA-256 | `ad46acc421891a0a48e7585e20ecb0eb4199c98e9d345dad93ec721471b5143e` |
| Jeu réconcilié, SHA-256 | `4894801b3ac0e8dd844d5071bda94c4bd948190b7b9715984ac1d3c6b2e7aa52` |
| Inventaire, SHA-256 | `3746fe2eb0bc8910e00f7659594b2736587e7a50fdbf429b7ef8a433dc8787cf` |
| Paquet, SHA-256 | `eeed02faff6a4311cd9621129ebaf86a8bbcd642dc1727b09a382e0482d5ab4e` |
| Détail complet | [`campagne-initiale.json`](../../tests/fixtures/g11-1/campagne-initiale.json) |

Trois campagnes ont donné exactement le même résultat, durées mises à part.

## Résultats

| Mesure | Tout | Sans OPS-008 | Inventés | OpsDesk | OpsDesk sans OPS-008 |
| --- | --- | --- | --- | --- | --- |
| Cas | 54 | 53 | 39 | 15 | 14 |
| **Rappel global** | 53 / 138 (**38,4 %**) | 53 / 116 (**45,7 %**) | 41 / 103 (**39,8 %**) | 12 / 35 (**34,3 %**) | 12 / 13 (**92,3 %**) |
| Rappel, contradictions déterministes | 7 / 10 (70,0 %) | 7 / 10 (70,0 %) | 7 / 10 (70,0 %) | 0 / 0 | 0 / 0 |
| Rappel, relations déclarées | 11 / 18 (61,1 %) | 11 / 18 (61,1 %) | 11 / 18 (61,1 %) | 0 / 0 | 0 / 0 |
| Rappel, conséquences implicites | 35 / 110 (31,8 %) | 35 / 88 (39,8 %) | 23 / 75 (30,7 %) | 12 / 35 (34,3 %) | 12 / 13 (92,3 %) |
| Oubliés | 85 | 63 | 62 | 23 | 1 |
| … dont illisibles | 9 | 9 | 9 | 0 | 0 |
| **Précision** | 61 / 152 (**40,1 %**) | 61 / 152 (**40,1 %**) | 47 / 120 (**39,2 %**) | 14 / 32 (**43,8 %**) | 14 / 32 (**43,8 %**) |
| Suggestions inutiles | 91 | 91 | 73 | 18 | 18 |
| Illisibles proposés | 0 | 0 | 0 | 0 | 0 |
| Documents lus / total | 1160 / 2077 | 1106 / 1980 | 508 / 994 | 652 / 1083 | 598 / 986 |
| Non analysables, selon le jeu | 67 | 65 | 33 | 34 | 32 |
| Ignorés sans le dire | 554 | 511 | 123 | 431 | 388 |
| Lecture demandée, moyenne | 2,5 | 2,5 | 2,6 | 2,1 | 2,3 |
| Lecture demandée, maximum | 6 | 6 | 6 | 5 | 5 |
| Plafonds dépassés | 11 | 11 | 11 | 0 | 0 |
| Cas sans conséquence, sans suggestion inutile | 3 / 14 | 3 / 14 | 2 / 9 | 1 / 5 | 1 / 5 |

**Poids d'OPS-008.** Ce cas contient à lui seul 22 conséquences implicites, toutes oubliées. Sans lui, le rappel implicite passe de 31,8 % à 39,8 %, et celui d'OpsDesk de 34,3 % à 92,3 %. Ce dernier nombre ne porte que sur 13 conséquences : il ne prouve pas que le moteur est bon sur les vrais projets.

**Les 7 contradictions déterministes « retrouvées » le sont sans être comprises.** Le moteur propose la page parce qu'elle cite le fichier ou figure dans sa liste fixe. Il ne compare aucune valeur.

**Neuf oublis sont inévitables** sans lire Word ou retrouver un fichier absent. Le meilleur rappel possible avec les formats lisibles est donc de 129 / 138 (93,5 %).

### Performances

Cinq passages par cas, durée médiane de chaque cas :

| | Médiane des cas | Cas le plus lent |
| --- | --- | --- |
| Projets inventés | 2,1 ms | 3,8 ms |
| OpsDesk | 10,3 ms | 15,6 ms |

La plus longue des 270 mesures a pris 22 ms. Le moteur refuse le projet de plus de 350 documents : son temps sur un grand projet n'est donc pas connu. La mémoire relevée dans la campagne est celle de tout le processus de mesure, pas celle du moteur.

## Pourquoi il oublie

| Cause | Oublis |
| --- | --- |
| Document lu, mais lien avec le changement non vu | 58, dont 22 dans OPS-008 |
| Schéma non lu (8 Draw.io, 6 SVG) | 14 |
| Word, ou document absent | 9 |
| Projet refusé, plus de 350 documents | 3 |
| Document trop gros | 1 |
| **Total** | **85** |

## Défauts et priorités pour G11-1B

| Priorité | Défaut constaté | Preuve | À prévoir |
| --- | --- | --- | --- |
| 1 | Il ne lit pas ce qui a changé. Il cherche seulement le **nom** du fichier modifié | 36 oublis de documents pourtant lus, hors OPS-008 ; versions fausses non vues (SYN-001, 002, 019) | Tirer du changement les anciennes valeurs et les noms, puis les chercher |
| 2 | Il ignore les règles déclarées | 7 relations sur 18 oubliées (SYN-015, 027, 028, 031) | Lire les règles et les appliquer à coup sûr |
| 3 | Il saute des documents sans le dire | 554 fois | Nommer chaque document non lu, avec la raison |
| 4 | Il ne lit que le Markdown | 14 oublis de schémas | Lire le texte des schémas |
| 5 | Il refuse au-delà de 350 documents | SYN-038 : 3 oublis | Analyser par parties et dire ce qui manque |
| 6 | Sa liste fixe propose toujours les mêmes pages | `README.md` inutile 24 fois ; bruit dans 11 cas sans conséquence sur 14 | Exiger un indice lié au changement |
| 7 | Il propose les archives et le journal des versions | 22 suggestions inutiles sur 91 | Les écarter en le disant |
| 8 | Il ne compare pas deux états | SYN-021, changement annulé : 6 suggestions inutiles | Partir du vrai écart entre deux versions |

OPS-008 demande de comprendre qu'un nouveau test interdit des fichiers. Ce n'est pas une priorité : écrire une règle pour ce seul cas améliorerait le nombre sans améliorer l'outil.

## Critères pour G11-1B

Les seuils de la [matrice](G11_MATRICE_QUALIFICATION.md#critères-dacceptation) restent inchangés. Situation de départ :

| N° | Critère bloquant | Moteur actuel |
| --- | --- | --- |
| 1 | Déclarées et déterministes lisibles : toutes | **Non** : 18 sur 28 |
| 2 | Aucun document ignoré sans le dire | **Non** : 554 |
| 3 | Rien d'utile perdu | Point de départ : 61 propositions utiles à garder |
| 4 | Aucune contradiction affirmée à tort | Oui, mais il n'en affirme jamais |
| 5 | Rappel implicite en progrès | À dépasser : 35 sur 110 |
| 6 | Plafonds de lecture | **Non** : 11 cas les dépassent ; moyenne tenue |
| 7 | Déplacements et renommages reconnus | **Non** : les documents sont retrouvés par leur texte, sans reconnaître le déplacement |
| 8 | Limites de lecture dites | **Non** |

Objectifs non bloquants, gardés à 50 % : rappel implicite, aujourd'hui 31,8 % ; précision, aujourd'hui 40,1 %. Les résultats de G11-1B seront aussi publiés avec et sans OPS-008.

### Un point à décider avant G11-1B

**Le critère 6 punit un moteur qui aurait tout juste.** Dans cinq cas, les conséquences implicites lisibles sont plus nombreuses que le plafond. Un moteur parfait échouerait donc à un critère bloquant.

| Cas | Conséquences implicites lisibles | Plafond |
| --- | --- | --- |
| SYN-003 | 6 | 4 |
| SYN-004 | 7 | 4 |
| SYN-005 | 6 | 4 |
| SYN-013 | 8 | 4 |
| OPS-008 | 22 | 14 |

| Choix | Conséquence |
| --- | --- |
| **A. Plafond du cas = le plus grand du plafond actuel et du nombre de conséquences implicites lisibles (recommandé)** | Le bruit reste plafonné partout ; seuls ces cinq cas changent. La moyenne de dix documents reste |
| B. Garder la règle telle quelle | Pour réussir, le moteur devrait taire de vraies conséquences dans ces cinq cas |

La matrice permet cette révision une seule fois, avant le code, avec l'accord de Mathias. **Décision de Mathias, avant le code de G11-1B : option A.** Les nombres de cette page restent ceux de l'ancienne règle. [Suite](G11_1B_RESULTATS.md#critère-6--option-a).

## Détail par cas

« Lecture » ne compte pas les contradictions ni les règles déclarées.

### Projets inventés

| Cas | Retrouvés | Oubliés | Utiles | Inutiles | Lecture / plafond | Ignorés sans le dire |
| --- | --- | --- | --- | --- | --- | --- |
| SYN-001 | 1 / 6 | `docs/livrables/dossier-exploitation.docx` (illisible), `docs/reference.md`, `docs/restauration.md`, `docs/schemas/architecture.drawio`, `docs/schemas/architecture.svg` | 3 | 3 | 5 / 4 | 4 |
| SYN-002 | 1 / 2 | `docs/reference.md` | 1 | 5 | 5 / 4 | 4 |
| SYN-003 | 3 / 8 | `docs/exploitation.md`, `docs/livrables/dossier-exploitation.docx` (illisible), `docs/reference.md`, `docs/schemas/architecture.drawio`, `docs/schemas/architecture.svg` | 3 | 3 | 5 / 4 | 4 |
| SYN-004 | 3 / 9 | `docs/depannage.md`, `docs/exploitation.md`, `docs/livrables/dossier-exploitation.docx` (illisible), `docs/reference.md`, `docs/schemas/architecture.drawio`, `docs/schemas/architecture.svg` | 3 | 3 | 5 / 4 | 4 |
| SYN-005 | 3 / 8 | `docs/depannage.md`, `docs/livrables/dossier-exploitation.docx` (illisible), `docs/reseau.md`, `docs/schemas/architecture.drawio`, `docs/schemas/architecture.svg` | 3 | 3 | 5 / 4 | 4 |
| SYN-006 | 1 / 2 | `docs/reference.md` | 1 | 0 | 1 / 4 | 4 |
| SYN-007 | 1 / 2 | `docs/reference.md` | 1 | 5 | 5 / 4 | 4 |
| SYN-008 | 1 / 3 | `docs/depannage.md`, `docs/exploitation.md` | 2 | 5 | 6 / 4 | 4 |
| SYN-009 | 1 / 1 | — | 1 | 5 | 5 / 4 | 4 |
| SYN-010 | 1 / 1 | — | 1 | 0 | 0 / 4 | 4 |
| SYN-011 | 0 / 0 | — | 0 | 0 | 0 / 4 | 4 |
| SYN-012 | 0 / 0 | — | 0 | 0 | 0 / 4 | 4 |
| SYN-013 | 4 / 10 | `docs/depannage.md`, `docs/exploitation.md`, `docs/livrables/dossier-exploitation.docx` (illisible), `docs/reseau.md`, `docs/schemas/architecture.drawio`, `docs/schemas/architecture.svg` | 4 | 3 | 6 / 4 | 4 |
| SYN-014 | 0 / 0 | — | 1 | 1 | 2 / 4 | 4 |
| SYN-015 | 1 / 2 | `docs/restauration.md` | 1 | 1 | 1 / 4 | 4 |
| SYN-016 | 2 / 2 | — | 2 | 0 | 0 / 4 | 4 |
| SYN-017 | 0 / 0 | — | 0 | 2 | 2 / 4 | 4 |
| SYN-018 | 1 / 1 | — | 1 | 0 | 1 / 4 | 2 |
| SYN-019 | 1 / 6 | `docs/livrables/dossier-exploitation.docx` (illisible), `docs/reference.md`, `docs/restauration.md` (illisible), `docs/schemas/architecture.drawio`, `docs/schemas/architecture.svg` | 3 | 3 | 5 / 4 | 5 |
| SYN-020 | 1 / 1 | — | 1 | 0 | 0 / 4 | 4 |
| SYN-021 | 0 / 0 | — | 0 | 6 | 6 / 4 | 4 |
| SYN-022 | 1 / 3 | `docs/inventaire.md`, `docs/reprise.md` | 1 | 3 | 4 / 5 | 3 |
| SYN-023 | 1 / 3 | `docs/inventaire.md`, `docs/runbooks/alerte-reseau.md` | 1 | 4 | 5 / 5 | 3 |
| SYN-024 | 0 / 1 | `docs/configuration.md` | 0 | 3 | 3 / 5 | 3 |
| SYN-025 | 2 / 3 | `docs/livrables/presentation-direction.docx` (illisible) | 2 | 1 | 3 / 5 | 3 |
| SYN-026 | 0 / 0 | — | 0 | 3 | 3 / 5 | 3 |
| SYN-027 | 0 / 3 | `docs/exploitation.md`, `docs/schemas/supervision.drawio`, `docs/supervision.md` | 0 | 0 | 0 / 5 | 3 |
| SYN-028 | 1 / 3 | `docs/architecture.md`, `docs/supervision.md` | 1 | 0 | 1 / 5 | 3 |
| SYN-029 | 1 / 1 | — | 1 | 0 | 0 / 5 | 3 |
| SYN-030 | 2 / 2 | — | 2 | 0 | 0 / 4 | 3 |
| SYN-031 | 0 / 4 | `docs/exploitation.md`, `docs/runbooks/alerte-disque.md`, `docs/schemas/supervision.drawio`, `docs/supervision.md` | 0 | 0 | 0 / 5 | 3 |
| SYN-032 | 3 / 6 | `docs/inventaire.md`, `docs/livrables/presentation-direction.docx` (illisible), `docs/reprise.md` | 3 | 2 | 5 / 5 | 3 |
| SYN-033 | 1 / 2 | `docs/usage.md` | 1 | 0 | 1 / aucun | 0 |
| SYN-034 | 0 / 0 | — | 0 | 1 | 1 / aucun | 0 |
| SYN-035 | 1 / 1 | — | 1 | 3 | 4 / 4 | 1 |
| SYN-036 | 2 / 4 | `docs/annexe-commandes.md`, `docs/audit-interne.md` | 2 | 2 | 4 / 4 | 1 |
| SYN-037 | 0 / 0 | — | 0 | 2 | 2 / 4 | 1 |
| SYN-038 | 0 / 3 | `docs/ports.md`, `docs/s07/depannage.md`, `docs/s07/reglages.md` | 0 | 0 | 0 / 91 | 0 |
| SYN-039 | 0 / 0 | — | 0 | 1 | 1 / 4 | 4 |

### OpsDesk

| Cas | Retrouvés | Oubliés | Utiles | Inutiles | Lecture / plafond | Ignorés sans le dire |
| --- | --- | --- | --- | --- | --- | --- |
| OPS-001 | 1 / 1 | — | 1 | 1 | 2 / 10 | 5 |
| OPS-002 | 1 / 1 | — | 1 | 1 | 2 / 11 | 38 |
| OPS-003 | 0 / 0 | — | 0 | 0 | 0 / 14 | 43 |
| OPS-004 | 1 / 1 | — | 2 | 1 | 3 / 8 | 25 |
| OPS-005 | 1 / 1 | — | 1 | 2 | 3 / 11 | 25 |
| OPS-006 | 2 / 2 | — | 2 | 3 | 5 / 12 | 22 |
| OPS-007 | 0 / 0 | — | 0 | 1 | 1 / 14 | 43 |
| OPS-008 | 0 / 22 | 22 documents, tous ceux du cas | 0 | 0 | 0 / 14 | 43 |
| OPS-009 | 2 / 2 | — | 3 | 1 | 4 / 8 | 25 |
| OPS-010 | 0 / 0 | — | 0 | 2 | 2 / 11 | 21 |
| OPS-011 | 1 / 1 | — | 1 | 0 | 1 / 12 | 26 |
| OPS-012 | 1 / 1 | — | 1 | 0 | 1 / 12 | 26 |
| OPS-013 | 0 / 0 | — | 0 | 2 | 2 / 11 | 21 |
| OPS-014 | 2 / 3 | `docs/contrat-applicatif.md` | 2 | 1 | 3 / 8 | 25 |
| OPS-015 | 0 / 0 | — | 0 | 3 | 3 / 14 | 43 |

SYN-038 : le moteur a refusé l'analyse (« trop de documents : limiter le snapshot »). Tout compte comme oublié.

## Limites

- 54 cas, dont 39 écrits par Claude. OpsDesk est un seul dépôt.
- Le jeu vient de l'accord de deux annotateurs et des décisions de Mathias. Une partie des recommandations vient de Claude, contrôlées par ChatGPT.
- Contradictions déterministes et relations déclarées n'existent que dans les projets inventés.
- Ce jeu est désormais connu : une réussite future devra être confirmée par le jeu réservé de G11-5A.

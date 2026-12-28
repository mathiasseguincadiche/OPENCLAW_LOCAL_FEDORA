[← Matrice G11](G11_MATRICE_QUALIFICATION.md) · [Guide](../G11_CHANGEMENT.md) · [Résultats G11-2](G11_2_RESULTATS.md) · [Index des validations](README.md)

# G11-3 — Missions de mise à jour : résultats et limites

- **Date :** 28 décembre 2026
- **Base :** `2ed2290fd53f2055eeebfc55546b9d2057f9a19b` (G11-2 fusionné, contrôles GitHub de `main` : 17 réussis, 1 ignoré, 0 échec)
- **Branche :** `claude/g11-3-missions-actualisation`
- **Environnement :** conteneur Linux, données inventées, dépôt OpsDesk en lecture seule pour la seule mesure G11-1B

**Les sections 1 à 6 décrivent le commit initial `ea06f528`.** Le contre-audit de ChatGPT y a trouvé des défauts réels : ils sont traités en [section 9](#9-contre-audit-indépendant-de-chatgpt-ca-605).

**Verdict proposé :** `GO_UPDATE_MISSIONS_WITH_RESERVATIONS`, soumis au contre-audit de ChatGPT et à la décision de Mathias. Cet audit est celui du développeur : il n'est pas indépendant.

## 1. Ce qui est réel, simulé ou non joué

| Partie | État |
| --- | --- |
| Dossier, projet, plan, worker, audit, paquet, codes, comparaison | Code réel, joué par les tests |
| Réponses des sept agents, verdicts compris | **Simulées** |
| Téléchargement GitHub | **Simulé**, aucun réseau |
| OpenClaw 2026.12.21 | Registre et commandes réels jusqu'à la création de la mission ; aucune génération |
| Publication distante | Aucune, ni réelle ni simulée |
| Fedora, B580, vrais modèles, lecture à l'œil des documents | `NOT_RUN`, G11-5B |

La qualité des textes écrits par les modèles locaux n'est donc **pas** démontrée.

## 2. Réalisation

- `change_missions.py` crée la mission, contrôle sa référence, range le résultat. Module séparé pour ne pas alourdir `change_dossier.py` (3 324 lignes au départ).
- La mission est un projet ordinaire. Sa demande est scellée dans ses sources ; le dossier garde son empreinte. Le lien est vérifié dans les deux sens.
- Le worker, le plan et la proposition du Mentor passent par les mêmes portes. Le plan doit produire exactement les fichiers demandés.
- Le verdict porte le projet, le dossier, la mission, les lignes, le dépôt et le commit. L'Auditeur ne lit pas le projet de référence : aucune dépendance circulaire.
- Aucun agent, modèle, service, dépendance ou droit distant ajouté. `agentToAgent` reste coupé.

**Choix validé par le contre-audit.** La copie donnée aux agents est une partie déclarée du dépôt, pas le dépôt entier. Le contrat parle d'une « copie du dépôt » ; l'analyse exige une réponse par document lu, impossible pour des centaines de fichiers dans une réponse de 4 096 tokens. Les fichiers non joints sont comptés dans la demande et l'aperçu.

## 3. Scénarios officiels

Tests dans `tests/test_change_missions.py`, sauf mention contraire. S : partie logicielle. P : sur le PC.

| N° | Preuve | S | P |
| --- | --- | --- | --- |
| 9 | `test_9_a_custom_diagram…`, `test_9_a_diagram_made_here…` | `PASS` | `NOT_RUN` |
| 11 | `test_11_a_pdf_is_made_again…` | `PASS` | `NOT_RUN` |
| 12 | `test_12_13_a_retouched_word_file…` | `PASS` | `NOT_RUN` |
| 13 | `test_13_a_presentation…` (retouchée, puis inchangée) | `PASS` | `NOT_RUN` |
| 19 | `test_g_19_an_interruption…` | `PASS` | `NOT_RUN` |
| 23 | `test_23_a_refused_proposal…` | `PASS` | — |
| 37 | `test_37_an_unchanged_source…` : éditions du projet réutilisées, rien de créé au second passage | ~~`PASS`, avec limite~~ → **`PARTIAL`** ([CA-605-04](#scénario-37-ce-qui-est-prouvé)) | — |
| 45 | `test_45_a_document_that_gives_orders…` | `PASS` | `NOT_RUN` : réaction d'un vrai modèle |
| 46 | `test_46_the_copy_is_partial…`, `test_a_repository_over_the_limit…` (`test_source_connectors.py`), `test_f_…` pour la base | `PASS` | — |
| 66 | `test_e_66_a_change_during_the_mission…` | `PASS` | C et durée réelle `NOT_RUN` |

**Limite du 37.** Une mission demandée sur une source qui n'avait pas à changer écrit quand même ses fichiers dans son propre dossier. Ils sont déclarés identiques, et l'édition du projet reste la bonne.

## 4. Parcours complets

| Parcours | Preuve | Résultat |
| --- | --- | --- |
| A. Mise à jour simple | `test_a_simple_update…`, `test_the_whole_route_goes_through_the_native_commands` | `PASS` |
| B. Plusieurs livrables, non choisis identiques | `test_b_…` | `PASS` |
| C. Document personnalisé | `test_c_…` | `PASS` |
| D. Référence dépassée avant le départ | `test_d_…` | `PASS` |
| E. Changement pendant la mission | `test_e_66_…` | `PASS` |
| F. Changement indépendant | `test_f_…` | `PASS` |
| G. Coupure et reprise | `test_g_19_…` | `PASS` |
| H. Audit défavorable, deux essais au plus | `test_h_…` | `PASS` |
| I. Deux projets isolés | `test_i_…` | `PASS` |
| J. Changement structurant clos par un vrai audit lié | `test_j_…` (deux tests) | `PASS` |

Verdict refusé si le dossier, le commit, la demande, l'Auditeur ou un livrable ne correspond plus : `test_a_verdict_serves_only…`, cinq cas.

## 5. Défauts trouvés pendant le développement

| ID | Priorité | Problème | Correction | Test |
| --- | --- | --- | --- | --- |
| G11-3-01 | P1 | Un document joint sous le nom de la demande pouvait bloquer un projet ordinaire | Le nom du projet doit aussi être celui d'une mission | `test_a_joined_document…` |
| G11-3-02 | P2 | Une mission corrigée puis livrée de nouveau déclarait son propre résultat obsolète | Elle remplace sa proposition | `test_a_mission_corrected…` |
| G11-3-03 | P2 | La source JSON d'une présentation allait au DevOps | Confiée au Rédacteur | `test_13_…` |
| G11-3-04 | P2 | Une branche prévue pour des livrables sans emplacement ne pouvait jamais servir | Retirée | Suite complète |
| G11-3-05 | P3 | Un code de mission tapé dans l'Atelier recevait une réponse trompeuse | L'Atelier renvoie vers OpenClaw | `test_a_mission_code_typed_in_the_atelier…` |

## 6. Contrôles

| Contrôle | Environnement | Résultat |
| --- | --- | --- |
| Suite complète | Python 3.13 local, avant l'ajout de ce chiffre | 5 386 réussis, 23 ignorés, 0 échec |
| Tests ciblés G11-3 et import | Python 3.12 et 3.13 | Réussis |
| `make validate`, Ruff, mypy | Local | Réussis, 249 fichiers |
| Commandes OpenClaw | OpenClaw 2026.12.21 réel, Node 24, réseau coupé | `NATIVE_UPDATE_MISSION=PASS`, parcours G11-2 toujours `PASS` |
| Réglages OpenClaw et taille des demandes | OpenClaw 2026.12.21 réel | `NATIVE_SCHEMA=PASS`, `PROMPT_SIZE=PASS` |
| ShellCheck | Version 0.9.0 locale | **Échec local** : remarque SC2317 déjà présente sur `main`, aucun script modifié. Fait foi : le contrôle GitHub de la PR |
| Mesure G11-1B | 54 cas figés, SHA `4894801b…` | 101 sur 138, précision 80,9 %, aucun recul |

Les contrôles GitHub du commit exact sont ceux affichés par la PR. Un résultat ne passe jamais d'un commit à un autre.

**Deux attentes G11-2 ont changé**, car G11-3 fournit ce qu'elles annonçaient comme absent : le message « lot G11-3 » de la clôture structurante, et celui de `PROPOSE → VERIFIE`, qui ne cite plus que G11-4. Les refus testés sont les mêmes.

## 7. Limites

- Un fichier Word, PowerPoint ou PDF du dépôt n'est pas lu : ni nouvelle version, ni liste de changements. Sa ligne reste `NON_VERIFIABLE`. [Tableau complet](../G11_CHANGEMENT.md#fichiers-office-et-pdf--ce-qui-est-possible).
- Un texte de plus de 12 000 octets donne une liste de changements, pas une version complète. Ce seuil est prudent ; il n'est pas mesuré sur la B580.
- Un fichier retouché dont ClawFedora ne connaît pas l'origine est traité comme manuel.
- Les écarts de texte sont montrés pour Word et ODT, pas pour PDF, PowerPoint ou Excel.
- `/depot livrables` ne publie que du texte : une tâche qui produit aussi un PDF ou un fichier Office y est refusée. À traiter en G11-4A.
- La mission de contrôle d'un très grand dossier peut dépasser ce qu'un modèle local lit en une fois.
- Une ligne `PROPOSE` bloque la clôture jusqu'à la preuve de destination (G11-4).
- Une source jointe avec `avec` compte pour toutes les lignes de la mission : un changement peut donc rendre obsolète une ligne qui ne s'en servait pas.
- Avec plusieurs dépôts dans un même projet, ClawFedora ne sait plus à quel dépôt attribuer ses livraisons : elles sont traitées comme personnelles, donc jamais refaites d'office.
- Une paire Draw.io et SVG est préparée dans `diagrams/`, que `/depot livrables` n'envoie pas encore : à traiter en G11-4A.
- Le script `github_pr` lancé à la main dans un terminal envoie le dossier qu'on lui donne, sans connaître le dossier de changement.
- Un import partiel ne voit pas les fichiers hors périmètre : une règle qui les vise n'est pas contrôlée.

## 8. Suites

| Lot | Obligation |
| --- | --- |
| G11-4A | Actualiser un dépôt depuis OpenClaw ; destinations suivies ; dossier mêlant texte et édition ; envoi des schémas |
| G11-4B | Approbation groupée, publications coordonnées, reprise partielle |
| G11-5A | Les 74 scénarios, dont le 37 encore `PARTIAL`, et le jeu réservé, resté fermé |
| G11-5B | Parties P des scénarios 9, 11, 12, 13, 19 et 45, avec les vrais modèles |

## 9. Contre-audit indépendant de ChatGPT (CA-605)

Commit examiné : `ea06f528e40c927ecc4986da2c21eb3c71a81dd1`. Le module séparé et l'import partiel déclaré sont validés. Six points étaient à confirmer. **Chaque reproduction a été jouée sur ce commit avant toute correction.** Tests : `tests/test_change_missions_audit.py`.

| ID | Constat | Avant correction | Cause | Correction | Tests | État |
| --- | --- | --- | --- | --- | --- | --- |
| CA-605-01 | **Confirmé, P1** | Source jointe modifiée, supprimée, déplacée ou indisponible : la proposition restait `PROPOSE`, et l'envoi simulé partait sur le commit B | Le contexte d'une ligne ignorait les fichiers ajoutés avec `avec` | Empreintes gardées avec la proposition, comparées au démarrage, à la collecte et à chaque nouvelle analyse | `test_ca_605_01_…` (15) | Corrigé, avec réserve : compte pour toute la mission |
| CA-605-02 | **Confirmé, P1** | Draw.io inchangé et SVG retouché, manuel ou absent, ou l'inverse : la paire entière était refaite et dite remplaçable | Seul l'élément choisi était contrôlé | Paire refaite seulement si les deux éléments sont produits ici et inchangés. Sinon, une liste qui nomme l'élément en cause | `test_ca_605_02_…` (28) | Corrigé |
| CA-605-03 | **Confirmé, P2** | Un document du dépôt B devenait « produit ici » à cause du dépôt A | Aucun filtre par dépôt | Filtre par dépôt ; la carte de livraison ne prouve plus rien si plusieurs dépôts sont liés | `test_ca_605_03_…` (8) | Corrigé |
| CA-605-04 | **Confirmé en partie, P2** | La seconde demande était déjà refusée sans rien créer. La preuve citée ne le montrait pas | Test d'une double collecte présenté comme une réutilisation | Vraies preuves ajoutées, nouvelle génération annoncée avant accord, scénario 37 requalifié | `test_ca_605_04_…` (5) | `PARTIAL` |
| CA-605-05 | **Confirmé, P2** | `replaceable` n'était lu par aucun code, et un texte affichait « jamais remplacé » | Indicateur sans effet, présenté comme une garantie | Remplacé par `replacement`, affiché dans la proposition, dans l'aperçu et dans la description de la PR | `test_ca_605_05_…` (4) | Corrigé |
| CA-605-06 | **Confirmé, P3** | Le message conseillait `A_ACTUALISER`, un choix interdit pour un fichier non lu | Texte général, jamais essayé sur ce cas | Message exact, code impossible retiré, tableau dans le guide | `test_ca_605_06_…` | Corrigé |

**Sous-cas infirmé.** Si l'autre moitié d'un schéma changeait **pendant** la mission, le résultat devenait déjà obsolète. Les six tests passaient avant correction ; ils sont gardés.

### Défauts supplémentaires trouvés pendant ces reproductions

| ID | Priorité | Problème | Correction | Test |
| --- | --- | --- | --- | --- |
| G11-3-06 | P1 | L'ancien pont `!github`, le tableau de bord et `/depot travail` pouvaient préparer une PR depuis une mission sans contrôler le dossier | Refus : seul `/depot livrables` est accepté pour une mission | `test_ca_605_05_no_other_route…` |
| G11-3-07 | P2 | Un texte écrit à la main devenait « produit ici » après une première proposition | Une version tirée d'un document personnel garde cette origine | `test_ca_605_03_a_text_written_by_hand…` |
| G11-3-08 | P3 | Une édition retouchée pendant la mission était dite « réutilisée » | Empreinte relue à la collecte | `test_ca_605_04_an_edition_retouched…` |
| G11-3-09 | P3 | Un texte pouvait s'appuyer sur un autre document de la mission, refusé depuis, sans le dire | Avertissement dans la proposition et l'aperçu | `test_ca_605_01_a_text_that_may…` |

### Pourquoi une ancienne proposition peut prouver une origine

La question est « qui a écrit ces octets ? », pas « ont-ils été acceptés ? ». Une proposition refusée, obsolète, ou d'un dossier clos ou abandonné compte donc, à trois conditions : même projet, même dépôt, même chemin. Et seulement si le document de départ était lui-même produit ici et inchangé.

### Scénario 37 : ce qui est prouvé

| Situation | Tâches lancées | Fichiers créés | Éditions |
| --- | --- | --- | --- |
| Seconde demande, mission en cours ou proposition prête | 0, demande refusée | Aucun | Celles du projet, identiques |
| Même mission collectée deux fois | 0 | Aucun | Identiques |
| Reprise d'une mission interrompue | Les tâches non finies | Ceux de ces tâches | Celles du projet, identiques |
| Première demande, texte finalement inchangé | 1 | Copies dans la mission, **mêmes empreintes** que les éditions du projet | Signalées comme réutilisées |
| Nouvelle demande après un renvoi ou un refus | 1, annoncée avant l'accord | Une seconde mission ; la première reste intacte | Celles du projet, identiques |
| Même texte, contexte technique changé | 1 : le texte peut devoir changer | Une nouvelle mission | Celles du projet, identiques |
| Édition retouchée | — | Aucune édition concurrente | Gardée à l'octet près |

**Pourquoi `PARTIAL`.** Avant de lancer le modèle, rien ne dit si le texte devra changer. La mission scelle ensuite ses propres fichiers, car l'Auditeur contrôle exactement ces fichiers. « Aucun nouveau fichier » est donc prouvé pour une demande répétée, pas pour une première mission dont le texte reste identique.

### Contrôles après corrections

| Contrôle | Environnement | Résultat |
| --- | --- | --- |
| Suite complète | Python 3.13 local | 5 447 réussis, 23 ignorés, 0 échec |
| Tests G11-3 et contre-audit | Python 3.12 et 3.13 | Réussis |
| `make validate`, Ruff, mypy | Local | Réussis, 249 fichiers |
| Commandes et réglages OpenClaw | OpenClaw 2026.12.21 réel, Node 24, sans réseau | `NATIVE_UPDATE_MISSION`, `NATIVE_CHANGE_JOURNEYS` et `NATIVE_SCHEMA` : `PASS` |
| Taille des demandes | OpenClaw 2026.12.21 réel | `PROMPT_SIZE=PASS` |
| Mesure G11-1B | 54 cas figés | 101 sur 138, précision 80,9 %, aucun recul |
| Fedora, B580, vrais modèles | — | `NOT_RUN` |

Les tests natifs couvrent la préparation d'une mission. Les défauts ci-dessus sont prouvés par les tests Python, avec des modèles et un envoi GitHub simulés.

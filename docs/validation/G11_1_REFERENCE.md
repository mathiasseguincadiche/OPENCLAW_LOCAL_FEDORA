# G11-1 — Jeu de référence du repérage d'impact

[← Matrice G11](G11_MATRICE_QUALIFICATION.md) · [Guide d'annotation](G11_1_ANNOTATION.md) · [Étude G11](../ARCHITECTURE_G11_GESTION_CHANGEMENTS.md) · [Mesures historiques](G11_MESURES_IMPACT.md)

Ce jeu sert à juger le repérage des documents touchés par un changement. Il est écrit **avant** le nouveau moteur, pour que personne n'adapte les réponses au code.

## Où en est G11-1A

| Étape | État |
| --- | --- |
| Cas, règles et outil de mesure | Fait, testé en CI |
| Annotation de Claude | Publiée sans retouche, empreinte identique à celle annoncée |
| Annotation de ChatGPT | Publiée sans retouche, SHA-256 `1730c73a0e3b64e3999043c6609a9e390dbedab93d7d2688ef6ab75a9c90bc83` |
| Comparaison | Faite : [154 écarts](G11_1_ARBITRAGE.md) |
| Arbitrage de Mathias | Fait le 27 décembre 2026 : D1-A, D2-A, D3-A, D4-A, V1, V2 et V3 validés |
| [Jeu réconcilié](../../tests/fixtures/g11-1/reference.json) | Figé, SHA-256 `4894801b3ac0e8dd844d5071bda94c4bd948190b7b9715984ac1d3c6b2e7aa52` |
| Mesure du moteur actuel | Faite : [résultats](G11_1_RESULTATS.md) |
| Jeu réservé | Écrit par ChatGPT, 12 scénarios, hors du dépôt, jamais vu par Claude. SHA-256 `75ca836dd4fa292d51b512d8dc4df5e29c2746f256ca16a44c049a4dc922461f` |

G11-1A n'a modifié aucun comportement de production. Suite : [nouveau moteur, G11-1B](G11_1B_RESULTATS.md), jugé sur ce jeu sans y toucher.

## Contenu

| Origine | Cas | Documents à classer |
| --- | --- | --- |
| Projets inventés (`SYN`) | 39 | 994 |
| Commits réels d'OpsDesk (`OPS`) | 15 | 1 083 |
| **Total** | **54** | **2 077** |

| Projet inventé | Pourquoi |
| --- | --- |
| Atlas | Pile Compose : versions, ports, services, schémas, Word, archive, contrat et règles |
| Boreal | Terraform, Ansible, supervision, CI, décisions, procédures |
| Cobalt | Trois documents, sans historique Git |
| Dune | Ancien projet, sans carte, historique partiel, document de 170 000 octets, noms ressemblants |
| Écume | Plus de 350 documents et 2 000 fichiers |

Les projets tiennent dans cinq fichiers YAML et sont construits à la demande : aucun gros fichier n'est ajouté au dépôt. Chaque cas garde un identifiant stable. L'[inventaire](../../tests/fixtures/g11-1/inventaire.json) donne l'empreinte de chaque état, avant et après.

Un document est un fichier `.md`, `.mmd`, `.drawio`, `.svg`, une image, un PDF ou un fichier bureautique. Le fichier modifié est la cause : il n'est pas à classer.

### Commits OpsDesk

Dépôt public `mathiasseguincadiche/opsdesk`, lu à `079eb1048adab265bef4e59332e361b642db09e3`, jamais modifié. Règles fixées avant toute mesure :

1. Prendre les commits sans fusion, dans l'ordre de l'historique.
2. Écarter ceux sans parent (1), de plus de 60 fichiers (2) ou sans fichier technique (186).
3. Faire deux groupes : **A**, un document existant a aussi été modifié (40 commits) ; **B**, aucun (78 commits).
4. Prendre six commits par groupe, à intervalle régulier.
5. Ajouter trois cas choisis par règle : une suppression, un changement sur plusieurs composants, une infrastructure.

| Cas | Groupe | Départ | Arrivée | Fichiers techniques |
| --- | --- | --- | --- | --- |
| OPS-001 | A | `b41d8e3a94` | `2f817714c5` | 2 |
| OPS-002 | A | `1a3d60dece` | `5cd4562ac4` | 2 |
| OPS-003 | A | `38c98a5e35` | `1a9319f6e3` | 1 |
| OPS-004 | A | `0d54be05bd` | `262cb21a6d` | 2 |
| OPS-005 | A | `4c02754375` | `d5c1400234` | 2 |
| OPS-006 | A | `64523268df` | `1e4bbd51f4` | 3 |
| OPS-007 | B | `38c98a5e35` | `f010db6ba7` | 2 |
| OPS-008 | B | `eb407632f5` | `41f47a61ed` | 1 |
| OPS-009 | B | `7974d9d6ae` | `ff6435aaf2` | 1 |
| OPS-010 | B | `c2d327f383` | `79f41cf455` | 1 |
| OPS-011 | B | `f1e80e027c` | `39e802120e` | 1 |
| OPS-012 | B | `5b8a535539` | `7b0bc14290` | 1 |
| OPS-013 | C-suppression | `c8409b7cca` | `c2d327f383` | 1 |
| OPS-014 | C-composants | `ab627e69df` | `c7dde0dedb` | 3 |
| OPS-015 | C-infrastructure | `63bc0a69dc` | `006d60915a` | 1 |

Seule la partie technique du commit est appliquée. Ce que l'auteur a écrit à l'époque dans les documents **n'est pas la bonne réponse** : il a pu oublier. Le paquet envoyé à l'annotateur ne donne donc ni le commit, ni cette partie.

## Correspondance

Les exigences sont celles de la [matrice officielle](G11_MATRICE_QUALIFICATION.md) et de la mission G11-1A. Numéros de cas `G11-SYN-…`. Un test vérifie que ces tables suivent les données.

### Scénarios et cas

| N° | Scénario | Cas |
| --- | --- | --- |
| 1 | Changement de version | 001, 002 |
| 2 | Ajout d'un service | 003, 032 |
| 3 | Suppression d'un service | 004 |
| 4 | Renommage de fichier | 010, 016 |
| 5 | Déplacement de dossier | 029 |
| 6 | Changement de lien Markdown | 016, 020, 029, 030 |
| 7 | Procédure modifiée | 014, 039 |
| 8 | Modification d'un ADR | 015, 027, 028 |
| 10 | Mise à jour Mermaid | 004 |
| 26 | Dépendances en boucle | 037 |
| 27 | Projet sans carte | 033, 035 |
| 28 | Projet ancien importé | 035, 036 |
| 29 | Copie incomplète | 019 |
| 30 | Projet volumineux | 038 |
| 32 | Aucun changement pertinent | 011, 012, 026, 034 |
| 33 | Correction typographique | 017 |
| 41 | Document trop gros | 036 |
| 42 | Valeur retirée encore écrite | 022 |
| 43 | Historique Git absent | 033, 034 |
| 72 | Jeu de référence | tout le jeu |

Ces cas préparent les scénarios ; ils ne les réussissent pas. Tous restent `NOT_RUN` jusqu'à G11-1B.

### Situations et cas

| N° | Situation | Cas |
| --- | --- | --- |
| 1 | Modification d'une version PostgreSQL | 001 |
| 2 | Modification de la version d'un autre service | 002 |
| 3 | Ajout d'un composant | 003, 032 |
| 4 | Suppression d'un composant | 004 |
| 5 | Changement de port | 005, 038 |
| 6 | Modification d'une variable | 006, 033 |
| 7 | Changement de chemin | 010, 024, 035 |
| 8 | Changement d'un nom de service | 008 |
| 9 | Modification d'un volume | 007 |
| 10 | Modification d'une dépendance entre services | 009 |
| 11 | Changement d'un paramètre Terraform | 022, 023 |
| 12 | Modification d'un rôle Ansible | 024 |
| 13 | Modification d'un workflow CI/CD | 025, 026 |
| 14 | Modification d'une procédure d'installation | 014 |
| 15 | Modification d'une procédure d'exploitation | 031, 037 |
| 16 | Modification d'une procédure de restauration | 036, 039 |
| 17 | Modification d'une décision d'architecture | 015, 028 |
| 18 | Renommage d'un document | 016 |
| 19 | Déplacement d'un dossier | 029 |
| 20 | Suppression d'un fichier référencé | 030 |
| 21 | Modification d'une ancre Markdown | 020 |
| 22 | Référence relative devenue incorrecte | 016, 029 |
| 23 | Document utilisant un synonyme du composant concerné | 004, 025 |
| 24 | Document concerné sans mention explicite du fichier technique | 022, 036 |
| 25 | Valeur technique devenue obsolète dans plusieurs documents | 001, 005, 023 |
| 26 | Modification d'une architecture de supervision | 027, 031 |
| 27 | Ajout d'un composant représenté sur un schéma | 003, 032 |
| 28 | Modification d'un diagramme Draw.io | 018 |
| 29 | Export SVG potentiellement obsolète | 018 |
| 30 | Diagramme Mermaid existant concerné | 003, 004 |
| 31 | Même architecture représentée dans plusieurs supports | 003, 004, 018, 027, 032 |
| 32 | Document bureautique nécessitant une revue non automatisable | 003, 025 |
| 33 | Correction orthographique sans conséquence | 017 |
| 34 | Document contenant un nom ressemblant au fichier modifié | 035 |
| 35 | Modification technique sans conséquence documentaire | 011, 012, 026, 034 |
| 36 | Document volontairement historique | 005, 036 |
| 37 | Archive ne devant pas être actualisée | 005 |
| 38 | Document absent du snapshot | 019 |
| 39 | Fichier trop volumineux | 036 |
| 40 | Dépôt comprenant plus de 350 documents | 038 |
| 41 | Projet sans historique Git | 033, 034 |
| 42 | Historique Git incomplet | 035, 036 |
| 43 | Fichier binaire non analysable | 019 |
| 44 | Modification multiple dans un même commit | 013 |
| 45 | Projet de très petite taille | 033, 034 |
| 46 | Plusieurs références d'un même composant | 004 |
| 47 | Modification indépendante de plusieurs composants | 013 |
| 48 | Changement annulé par un commit ultérieur | 021 |

### Exigences et tests

| Exigence | Test |
| --- | --- |
| Cas valide, incomplet, en double, jeu vide | `test_g11_reference.py` |
| Paquet sans réponse et toujours identique | `test_paquet_neutre_et_identique` |
| Document inexistant, catégorie inconnue, contradiction, mauvaise empreinte | `test_annotation_contradictoire_refusee`, `test_annotation_de_tete_refusee` |
| Rappel, précision, totaux connus d'avance | `test_rappel_precision_et_totaux_connus` |
| Rien d'attendu, rien de proposé | `test_rien_propose_et_rien_attendu` |
| Obligatoire illisible | `test_obligatoire_absent_reste_oublie_meme_nomme`, `test_illisible_n_ameliore_aucun_score` (CA-602-01) |
| Refus du moteur | `test_erreur_du_moteur_comptee_en_oubli` |
| Plafonds pour 3, 4, 5, 8, 16, 46, 350 et 362 documents | `test_plafonds`, `test_plafond_depasse_signale_sans_couper` |
| Régression, deux campagnes, références différentes | `test_regression_et_references_differentes` |
| Campagne incomplète | `test_campagne_incomplete_affichee` |
| Réponses d'origine gardées, jeu figé refait à l'identique | `test_arbitrage_garde_les_originaux`, `test_annotations_publiees_intactes_et_arbitrage_fidele` |
| Effectifs attendus du jeu | `test_effectifs_du_jeu_reconcilie` |
| Campagne publiée cohérente, rien de perdu depuis | `test_campagne_publiee_se_recalcule`, `test_moteur_ne_perd_rien_depuis_la_campagne` |
| Jeu réservé, avec un **faux** jeu | `test_faux_jeu_reserve_lu_et_mesure`, `test_jeu_reserve_mauvais_refuse` |

## Annotation en deux temps

1. Claude et ChatGPT répondent chacun de leur côté, avec le même [guide](G11_1_ANNOTATION.md).
2. Claude ne publie que l'[empreinte de ses réponses](../../tests/fixtures/g11-1/annotation-claude.sha256). Mathias en a gardé le fichier jusqu'à la réponse de ChatGPT.
3. Les deux réponses sont publiées, sans retouche. L'empreinte prouve que celle de Claude n'a pas changé.
4. L'outil liste les écarts, avec une matrice de confusion et un compte séparé pour OpsDesk. Chaque écart reçoit un type et une recommandation. Mathias tranche, par groupes de cas semblables, avec une raison écrite. Le jeu réconcilié est figé par son empreinte.

**Limite connue.** Claude a écrit les cas inventés et connaît les règles du moteur actuel. Son annotation n'est donc pas neutre. Celle de ChatGPT compte d'autant plus.

## Calcul

Les définitions sont celles de la [matrice](G11_MATRICE_QUALIFICATION.md#indicateurs). Précisions :

- **Proposé** : cité par le moteur, dans « références directes » ou « revue possible », si le fichier existe. Les suggestions vers un fichier absent sont comptées à part.
- **Lu** : fichier vraiment ouvert pendant l'appel. L'outil observe la lecture, sans changer le moteur.
- **Obligatoire illisible** : reste oublié, même nommé.
- **Précision** : proposés lisibles, obligatoires ou possibles / (ceux-là + tous les inutiles).
- **Document illisible proposé** (`analysable: false`), quelle que soit sa catégorie : il n'améliore ni ne baisse la précision et reste compté à part. Seule exception : `NON_CONCERNE` reste une suggestion inutile. Il compte toujours dans la lecture demandée.
- **Document illisible déjà signalé** par l'ancien moteur : le nouveau doit encore le proposer ou le nommer comme non lu, sinon c'est une perte.
- **Refus du moteur** : tout l'attendu est oublié. Ce n'est jamais un cas réussi.
- **Zéro au dénominateur** : « sans objet ».
- **Ignoré sans le dire** : non lu, et ni proposé ni nommé.
- **Changement annulé** : l'outil passe quand même le fichier touché, car le moteur actuel ne compare pas deux commits.
- Les totaux additionnent les cas.

Quatre sources restent séparées dans les rapports : le moteur de production, les contrôles de liens et de contrat déjà présents, les [mesures historiques](G11_MESURES_IMPACT.md), et toute méthode d'essai.

## Critères pour G11-1B

[Situation du moteur actuel et point à décider sur le critère 6](G11_1_RESULTATS.md#critères-pour-g11-1b). Repris de la [matrice](G11_MATRICE_QUALIFICATION.md#critères-dacceptation), sans changement de seuil.

| N° | Bloquant | Mesuré par |
| --- | --- | --- |
| 1 | Toutes les relations déclarées et contradictions déterministes lisibles sont retrouvées | `par_nature` et `oubliees` |
| 2 | Aucun document ignoré sans le dire | `ignores_sans_le_dire` à 0 |
| 3 | Rien d'utile trouvé par l'ancien moteur n'est perdu sans raison démontrée | `comparer-campagnes`, `perdues` |
| 4 | Aucune contradiction affirmée dans un cas sans conséquence | `sans_consequence`, puis lecture du rapport |
| 5 | Le rappel implicite progresse | `rappel_implicite`, avant et après |
| 6 | Plafonds de lecture tenus | `charge` |
| 7 | Déplacements et renommages reconnus | SYN-010, 016 et 029 |
| 8 | Limites de lecture dites | `non_lus`, avec un motif |

**Objectifs non bloquants :** rappel implicite d'au moins 50 %, précision d'au moins 50 %. Un objectif peut être revu une seule fois, après la mesure du moteur actuel et avant le code, avec accord de Mathias.

**Plafonds,** hors contradictions et règles déclarées : dix documents par changement en moyenne ; par projet, le plus grand de quatre et du quart des documents Markdown, arrondi au-dessus. Pas de plafond jusqu'à quatre documents. Un dépassement est signalé, jamais coupé. **Option A, décidée par Mathias :** pour juger un cas, le plafond ne descend jamais sous le nombre de ses conséquences implicites lisibles.

| Documents | 3 | 4 | 5 | 8 | 16 | 46 | 350 | 362 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Plafond | aucun | aucun | 4 | 4 | 4 | 12 | 88 | 91 |

## Jeu réservé pour G11-5A

ChatGPT ou Mathias l'écrit, avant le code de G11-1B. **Claude ne reçoit que l'empreinte.** Au moins huit cas, dans une archive ZIP :

| Fichier | Contenu |
| --- | --- |
| `cas.yaml` | Même format que [`cas.yaml`](../../tests/fixtures/g11-1/cas.yaml), identifiants `G11-RES-001` et suivants |
| `projets/<nom>.yaml` | Même format que [les projets inventés](../../tests/fixtures/g11-1/projets) |
| `annotation.json` | Même format que les réponses, avec `"paquet_sha256": "JEU_RESERVE"` |

Le jour de G11-5A, et pas avant :

```bash
PYTHONPATH=src .venv/bin/python scripts/validation/g11_mesure.py reserve JEU.zip --sha256 EMPREINTE > resultat.json
```

L'empreinte est vérifiée avant l'ouverture. Si le jeu montre un défaut, garder ce résultat, corriger, puis demander un **nouveau** jeu : celui-ci est devenu connu.

## Reproduire

Il faut l'environnement du projet et un clone complet d'OpsDesk. Rien ne sort sur le réseau ensuite.

Refaire le tirage des commits :

```bash
.venv/bin/python scripts/validation/g11_reference.py tirage --opsdesk CLONE
```

Vérifier les empreintes :

```bash
.venv/bin/python scripts/validation/g11_reference.py inventaire --opsdesk CLONE
```

Refaire le paquet neutre :

```bash
.venv/bin/python scripts/validation/g11_reference.py paquet --opsdesk CLONE --sortie paquet.zip
```

L'empreinte attendue est dans [`paquet.json`](../../tests/fixtures/g11-1/paquet.json). Une autre version de zlib peut compresser autrement ; `contenu_sha256` reste alors identique.

Contrôler une réponse, comparer, figer, mesurer :

```bash
PYTHONPATH=src .venv/bin/python scripts/validation/g11_mesure.py valider REPONSE.json --opsdesk CLONE
```

```bash
PYTHONPATH=src .venv/bin/python scripts/validation/g11_mesure.py comparer CLAUDE.json CHATGPT.json --opsdesk CLONE > ecarts.json
```

```bash
PYTHONPATH=src .venv/bin/python scripts/validation/g11_mesure.py reconcilier CLAUDE.json CHATGPT.json --arbitrage ecarts.json --opsdesk CLONE > reference.json
```

```bash
PYTHONPATH=src .venv/bin/python scripts/validation/g11_mesure.py mesurer --reference reference.json --controles --opsdesk CLONE > campagne.json
```

Chaque campagne note l'empreinte du moteur, son commit (« inconnu » si Git refuse de répondre), les empreintes des données, la version de Python, la machine, la commande, la date et les durées.

La CI ne lit que les projets inventés. Les cas OpsDesk se rejouent à la demande.

## Ce que ce jeu ne prouve pas

- 54 cas ne représentent pas tous les projets possibles.
- Les projets inventés sont petits, et écrits par Claude.
- OpsDesk est un seul dépôt. Ses commits ne contiennent aucune règle déclarée.
- L'historique des projets inventés est une simple liste de fichiers modifiés ensemble. Les vrais commits sont essayés à part, dans `tests/test_document_impact.py` et sur OpsDesk.
- Durées et mémoire mesurées ici ne sont pas celles du PC Fedora.

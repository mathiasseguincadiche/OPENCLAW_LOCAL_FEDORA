# G11-6 — Repérage des conséquences implicites : résultats

[← Plan d'essai](G11_6_PLAN.md) · [Résultats G11-1B](G11_1B_RESULTATS.md) · [Résultats G11-5A](G11_5A_RESULTATS.md) · [Matrice G11](G11_MATRICE_QUALIFICATION.md)

**Verdict proposé :** `CANDIDATE_IMPACT_ENGINE_READY_FOR_INDEPENDENT_QUALIFICATION`. Cela veut dire « prêt à être jugé », pas « jugé ». Toutes les mesures ci-dessous viennent du développeur.

> **Second candidat, 29 décembre 2026.** ChatGPT a audité le premier candidat, `ae7da159fc40d5218fe6fc2370a83025a45cd8e7`, et trouvé trois défauts. Ils sont corrigés ([partie 8](#8-corrections-du-contre-audit-ca-611)). Les chiffres du premier candidat restent écrits à côté des nouveaux.
>
> **Troisième candidat, 30 décembre 2026.** Deux défauts restaient : CA-611-04 et CA-611-05. Ils sont corrigés ([partie 9](#9-troisième-candidat-ca-611-04-et-ca-611-05)). Les mesures connues ne changent pas.
>
> **Quatrième candidat, 30 décembre 2026.** ChatGPT a trouvé un dernier défaut de confidentialité, CA-611-06. Il est corrigé ([partie 10](#10-quatrième-candidat-ca-611-06)). Les mesures connues ne changent toujours pas.
>
> **Qualification du quatrième candidat, 30 décembre 2026 : `FAIL`.** ChatGPT a joué le second jeu réservé : aucun gain de rappel implicite ([partie 11](#11-second-jeu-réservé--fail)).
>
> **Cinquième candidat, 30 décembre 2026.** Le moteur sait maintenant rapprocher un changement et une page qui parlent du même sujet sans mot commun ([partie 12](#12-cinquième-candidat)). Contre-audit de ChatGPT : `FAIL`, quatre défauts. Le troisième jeu réservé n'a pas été ouvert.
>
> **Sixième candidat, 30 décembre 2026.** Les quatre défauts, CA-611-07 à CA-611-10, sont corrigés ([partie 13](#13-sixième-candidat-ca-611-07-à-ca-611-10)). Contre-audit de ChatGPT : `NO_GO`, un défaut bloquant (CA-611-11). Le troisième jeu réservé n'a pas été ouvert.
>
> **Septième candidat, 30 décembre 2026.** CA-611-11 est corrigé ([partie 14](#14-septième-candidat-ca-611-11)). Contre-audit de ChatGPT : `NO_GO_PENDING_CA_611_12`. Le troisième jeu réservé n'a pas été ouvert.
>
> **Huitième candidat, 30 décembre 2026.** CA-611-12 est corrigé ([partie 15](#15-huitième-candidat-ca-611-12)). Le moteur de repérage est celui du septième, à l'octet près. Il n'a pas été contre-audité : Mathias a demandé d'y ajouter d'abord le correctif des dossiers trop gros.
>
> **Neuvième candidat, 31 décembre 2026.** Un dossier trop gros est refusé avant d'être écrit ([partie 16](#16-neuvième-candidat-dossiers-trop-gros)). Le moteur de repérage ne change toujours pas. Il n'a pas été contre-audité : le dixième l'a remplacé.
>
> **Dixième candidat, 31 décembre 2026.** `main` est intégrée, avec la livraison npm approuvée. Un dossier plein n'empêche plus de traiter les autres ([partie 17](#17-dixième-candidat-un-dossier-plein-nen-bloque-aucun-autre)). Le moteur de repérage ne change toujours pas. Contre-audit de ChatGPT : `NO_GO`, trois défauts (CA-611-13 à CA-611-15). Le troisième jeu réservé n'a pas été ouvert.
>
> **Onzième candidat, 31 décembre 2026.** Les trois défauts sont corrigés ([partie 18](#18-onzième-candidat-ca-611-13-à-ca-611-15)). Le moteur de repérage ne change toujours pas. Contre-audit de ChatGPT : `NO_GO`, trois défauts (CA-611-16 à CA-611-18). Le troisième jeu réservé n'a pas été ouvert.
>
> **Douzième candidat, 31 décembre 2026.** Les trois défauts sont corrigés ([partie 19](#19-douzième-candidat-ca-611-16-à-ca-611-18)). Le moteur de repérage ne change toujours pas. Contre-audit de ChatGPT : ces trois corrections sont confirmées, mais `NO_GO` pour deux autres défauts (CA-611-19 et CA-611-20). Le troisième jeu réservé n'a pas été ouvert.
>
> **Treizième candidat, 1er janvier 2027.** Les deux défauts sont corrigés ([partie 20](#20-treizième-candidat-ca-611-19-et-ca-611-20)). Le moteur de repérage ne change toujours pas. Contre-audit de ChatGPT : ces deux corrections sont confirmées, mais `NO_GO` pour un défaut restant (CA-611-21). Le troisième jeu réservé n'a pas été ouvert.
>
> **Quatorzième candidat, 1er janvier 2027.** Ce défaut est corrigé ([partie 21](#21-quatorzième-candidat-ca-611-21)). Le moteur de repérage ne change toujours pas. Contre-audit de ChatGPT : `GO_WITH_RESERVATIONS`. CA-611-21 est confirmé corrigé ; deux défauts mineurs restent (CA-611-22 et CA-611-23). Mathias a décidé de les corriger tout de suite. Le troisième jeu réservé n'a pas été ouvert.
>
> **Quinzième candidat, 1er janvier 2027.** Ces deux défauts sont corrigés, et la réserve sur l'abandon est réduite ([partie 22](#22-quinzième-candidat-ca-611-22-et-ca-611-23)). Le moteur de repérage ne change toujours pas. Contre-audit de ChatGPT : `GO_WITH_RESERVATIONS`. CA-611-22 et CA-611-23 sont confirmés corrigés ; trois défauts mineurs restent (CA-611-24 à CA-611-26). Mathias a décidé de les corriger avant la qualification. Le troisième jeu réservé n'a pas été ouvert.
>
> **Seizième candidat, 1er janvier 2027.** Ces trois défauts sont corrigés ([partie 23](#23-seizième-candidat-ca-611-24-à-ca-611-26)). Le moteur de repérage ne change toujours pas. Contre-audit de ChatGPT : `NO_GO`. CA-611-24 est confirmé corrigé ; quatre défauts sont démontrés, dont deux bloquants (CA-611-27 à CA-611-30). Le troisième jeu réservé n'a pas été ouvert.
>
> **Dix-septième candidat, 2 janvier 2027.** Ces quatre défauts sont corrigés ([partie 24](#24-dix-septième-candidat-ca-611-27-à-ca-611-30)). Contre-audit de ChatGPT : `NO_GO`. Quatre défauts sont démontrés, dont deux bloquants (CA-611-31 à CA-611-34).
>
> **Dix-huitième candidat, 2 janvier 2027.** Ces quatre défauts sont corrigés ([partie 25](#25-dix-huitième-candidat-ca-611-31-à-ca-611-34)). Contre-audit de ChatGPT : `NO_GO`. Cinq défauts sont démontrés, dont trois bloquants (CA-611-35 à CA-611-39).
>
> **Dix-neuvième candidat, 2 janvier 2027.** Ces cinq défauts sont corrigés ([partie 26](#26-dix-neuvième-candidat-ca-611-35-à-ca-611-39)). Contre-audit de ChatGPT : ces corrections sont confirmées, mais `NO_GO` pour un défaut bloquant plus ancien (CA-611-40).
>
> **Vingtième candidat, 2 janvier 2027.** Ce défaut est corrigé ([partie 27](#27-vingtième-candidat-ca-611-40)). Contre-audit de ChatGPT : cette correction est confirmée, mais `NO_GO` pour un défaut bloquant plus ancien (CA-611-41).
>
> **Vingt et unième candidat, 2 janvier 2027.** Ce défaut est corrigé ([partie 28](#28-vingt-et-unième-candidat-ca-611-41)). Le moteur de repérage ne change toujours pas. Mathias l'a fusionné le 2 janvier 2027.
>
> **Troisième jeu réservé, joué par ChatGPT sur le vingt et unième candidat : `FAIL`.** Cinq critères bloquants sur six sont tenus. Il reste une contradiction affirmée à tort, déjà présente dans la référence historique ([partie 29](#29-après-la-fusion--troisième-jeu-réservé-et-contradictions-sans-preuve)).
>
> **Correction ciblée, 2 janvier 2027.** Le moteur n'affirme plus une contradiction sans preuve suffisante ([partie 29](#29-après-la-fusion--troisième-jeu-réservé-et-contradictions-sans-preuve)). Contre-audit de ChatGPT : les améliorations sont confirmées, mais `NO_GO` pour trois défauts (CA-616-01 à CA-616-03).
>
> **Correction du contre-audit, 2 janvier 2027.** Ces trois défauts sont corrigés ([partie 30](#30-contre-audit-de-la-correction--ca-616-01-à-ca-616-03)). **C'est cette version qui est à contre-auditer, puis à qualifier** avec un nouveau jeu réservé : `NOT_RUN`.

## 1. Point de départ

ChatGPT a joué le premier jeu réservé sur `270cad1148647a9bea449c80ef36a0dd71db8e71`. **Le scénario 73 est `PASS`** : les six critères bloquants sont tenus. Ce résultat reste celui du moteur précédent.

| Mesure de ChatGPT | Valeur |
| --- | --- |
| Rappel total | 11 / 21 (52,38 %), contre 4 / 21 pour l'ancien moteur |
| Rappel implicite | 4 / 13 (30,77 %), **sous l'objectif non bloquant de 50 %** |
| Précision | 84,62 % |

| Fichier gardé par ChatGPT | SHA-256 |
| --- | --- |
| `resultat.json` | `defa7895a67ef4d9af657ffd258972e2d443c42b531a238ffcd5bc9cc8b56515` |
| `ancien.json` | `d89237d559401b411a6faba4645e8498020dda98d176d081108b13e015630ea5` |
| `comparaison.json` | `ac1b0ecdf47b000e1f31e0e4730a68036faac7ac1d2a2051a23aea11a5e7128b` |

Le 29 décembre 2026, Mathias décide un dernier lot d'amélioration avant la consolidation.

## 2. Pourquoi le moteur oubliait

| Cause | Type | Preuve | Suite |
| --- | --- | --- | --- |
| Un **ajout** ne laissait presque aucune trace : le moteur cherchait surtout ce qui disparaît | Détection absente | Petit projet : 1 conséquence sur 12 | Corrigé en partie |
| Fichiers nommés en anglais, pages en français | Détection absente | `backup.yaml` et « Sauvegardes » n'étaient jamais reliés | Corrigé pour quinze sujets courants |
| Un contrôle qui nomme un document était pris pour un simple test | Classement trop prudent | OPS-008 : 22 des 23 oublis d'OpsDesk | Corrigé |
| Deux commits communs ne suffisaient pas pour passer en lecture immédiate | Priorité | 32 pages justes en seconde liste sur ClawFedora, réglage | 13 aujourd'hui |
| `.docx` et images non lus | Source illisible | 9 oublis du jeu connu, tous nommés | Limite gardée |
| Conséquence qui demande de comprendre le sens | Limite d'un moteur sans modèle | Taille d'envoi limitée dans `nginx.conf`, photos du guide | Limite gardée |

## 3. Avant et après

Ces chiffres sont ceux du **premier candidat**. Seule la ligne « OpsDesk, auteurs, contrôle » change avec le second : voir la [partie 8](#8-corrections-du-contre-audit-ca-611).

| Jeu | Rappel avant | Rappel après | Précision avant | Précision après |
| --- | --- | --- | --- | --- |
| Connu, 54 cas | 101 / 138 (73,2 %) | **115 / 138 (83,3 %)** | 80,9 % | 82,4 % |
| Dont implicite | 73 / 110 (66,4 %) | **87 / 110 (79,1 %)** | — | — |
| Dont OpsDesk, 15 commits | 12 / 35 (34,3 %) | **26 / 35 (74,3 %)** | 45,2 % | 63,8 % |
| Petit projet, réglage | 1 / 12 (8,3 %) | **9 / 12 (75,0 %)** | 1 / 1 | 9 / 12 |
| OpsDesk, annotés | 20 / 41 (48,8 %) | **22 / 41 (53,7 %)** | 81,8 % | 82,5 % |
| Le même sans le premier cas | 3 / 12 | **5 / 12** | 9 / 12 | 15 / 19 |
| ClawFedora, annotés | 2 / 6 | **6 / 6** | 13,0 % | 30,8 % |
| OpsDesk, auteurs, contrôle | 30 / 121 (24,8 %) | **35 / 121 (28,9 %)** | 50,8 % | **45,5 %** |
| ClawFedora, auteurs, contrôle | 40 / 125 (32,0 %) | **50 / 125 (40,0 %)** | 24,7 % | 27,8 % |

Les jeux « annotés » et « contrôle » n'ont servi qu'après le choix du candidat. Le moteur n'a pas été réglé depuis ; une correction est décrite plus bas. [Détail cas par cas](preuves/G11_6_MESURES.json).

**À lire avant de conclure :**

- **Seuil manqué par le premier candidat.** Sur les commits d'auteurs d'OpsDesk, la précision perd 5,4 points ; le plan en permettait cinq. Cinq pages justes de plus coûtent treize pages de trop, sur quatorze commits. Le moteur n'a pas été retouché après cette lecture : ce serait régler sur le contrôle. **Mathias décide.**
- **Sur le jeu connu, les quatorze conséquences gagnées viennent toutes d'OPS-008.** Sans lui, OpsDesk reste à 12 sur 13. Le reste du jeu connu ne montre aucune perte, et aucun gain.
- Le petit projet est inventé par le développeur, qui savait quelles faiblesses viser. Il ne prouve rien seul.
- Sur ClawFedora, la précision reste faible avant comme après : beaucoup de pages citent les mêmes fichiers.

- **Une correction après la mesure de contrôle.** La suite complète a montré que le contrat documentaire du dépôt, qui nomme des pages par nature, était pris pour un indice. Il est exclu, avec le relevé de provenance. Toutes les mesures ont été rejouées : **aucun chiffre ne change**.

## 4. Pistes comparées

Chaque piste a été mesurée sur les jeux de réglage, seule ou ajoutée aux pistes déjà gardées.

| Piste | Effet | Décision |
| --- | --- | --- |
| Page ou dossier nommé par un fichier technique | OpsDesk connu : +14 justes ; un peu de bruit ailleurs | **Gardée**, pages Markdown seulement |
| Historique : deux commits communs au lieu de trois | ClawFedora : +18 justes, +20 fausses | **Gardée** ; les preuves datées ne comptent plus |
| Sujets anglais-français | Petit projet : +5 justes, +3 fausses | **Gardée**, si deux pages au plus traitent du sujet |
| Familles de variables, cibles `make`, `just`, `npm run` | Petit projet : +2 justes, dont une trouvée aussi par le sujet | **Gardée** |
| Six pages au plus pour un mot rare | ClawFedora : 9 fausses en moins | **Gardée** |
| Classement statistique des mots | ClawFedora, ajouté aux autres : +4 justes, +13 fausses ; le plus lent | Écartée |
| Mots des lignes ajoutées | Petit projet : aucun gain ; ClawFedora : +3 justes, +46 fausses | Écartée |
| Voisins d'un fichier nouveau | Aucun gain | Écartée |
| Familles de deux éléments | Presque que du bruit | Écartée |
| Sujets cherchés aussi dans les réglages | Jeu connu : cinq points de précision en moins | Écartée |

**Modèle local.** Il pourrait relier des phrases sans mot commun. Il coûterait la reproductibilité, du temps sur la carte graphique et une dépendance du moteur à un modèle. Il n'a été ni essayé ni intégré : ce serait un autre lot, avec l'accord de Mathias.

## 5. Ce qui change dans le moteur

- *Jusqu'au quatrième candidat ; pour la suite, voir la [partie 12](#12-cinquième-candidat).* Deux fichiers, 702 lignes ajoutées depuis le moteur validé. Le premier candidat en ajoutait 142 ; le reste vient des corrections CA-611. Aucune dépendance, aucun service, aucun appel réseau ou modèle.
- Trois motifs nouveaux : `SAME_THEME`, `NAMED_BY_SOURCE`, `LISTS_SETTINGS`. Le format du rapport, des dossiers et des missions ne change pas.
- Un indice reste un indice : aucun de ces motifs n'affirme une contradiction, et la limite de lecture demeure.
- Le texte d'une page sert à la trouver, jamais à donner un ordre à un agent.
- **Retour arrière :** reprendre les deux fichiers de `270cad1148647a9bea449c80ef36a0dd71db8e71`.

| Fichier | SHA-256 du second candidat | SHA-256 du troisième candidat | SHA-256 du quatrième candidat | SHA-256 du cinquième candidat | SHA-256 du sixième candidat | SHA-256 du **septième candidat** |
| --- | --- | --- | --- | --- | --- | --- |
| `document_impact.py` | `b68885cb465854721f774d708af8be533e239f86acd6f21e6dfd0b9507b5ad68` | `a6ec0a599d4572bfff0187af1d658ac0a0581e893abcebf3447eb54f2c2e6aa3` | inchangé | `c869ff52f6eeb0af3a352408e7ac9db60a4ede61f587412e3e15599d19903781` | `cac97d3d41a9d78eebea8cf354ad2d99876475028cdddeb7c0bcadef5b056f64` | `6b1e4e043138150ecccad10d0a93a8011813f81bad1c3fa001c77d1a85d2db02` |
| `document_signals.py` | `072e4867b7dade9fe9960f1028467aa1c92f60df6d02380ecff39d5a841babae` | `fa4b3371016de030583213f32fddf32faedf8a83338ff59e57810cfa85fe9e18` | `997505daa234b18bbe3de2f3ccf316ba40c3aff7879f52baf2491214ed0b816a` | `497df1a6dd7587b5e61b210876ba42963d30a216d3750f282fe5cce419ec0592` | `3f982aa551299dcd6d5ba316d7c1b74da46afe9cfe30b639c1095dd9edf84e4d` | inchangé |
| `document_states.py` | `bc2239c01306adad0e5f2ade6c876750fab067fab47cfe57a0aa81ce87a7703b` | inchangé | inchangé | inchangé | inchangé | inchangé |
| `github_document_coherence.py` | `1d516c4379c0c7fe90006e43b46150cc93abad5c24879f2b882e64c1a78eab19` | inchangé | inchangé | inchangé | inchangé | inchangé |
| `github_document_links.py` | `947d95f179dcddef7aa2e9404abab39198e7afd1f95ea284b017f945bc9377d2` | inchangé | inchangé | inchangé | inchangé | inchangé |

## 6. Critères

| Critère historique, jeu connu | Résultat |
| --- | --- |
| 1. Conséquences déclarées et déterministes lisibles | 18 / 18 et 10 / 10 |
| 2. Document ignoré sans être nommé | 0 |
| 3. Conséquence perdue | 0 |
| 4. Contradiction affirmée à tort | 0 |
| 5. Rappel implicite en hausse | 66,4 % → 79,1 % |
| 6. Lecture demandée | 2,3 pages en moyenne, 14 au plus ; aucun plafond dépassé |

Premier candidat, durée du jeu connu : 2,4 s → 2,6 à 2,8 s selon la charge. Sur ClawFedora entier : 1,94 s → 2,14 s, 87 → 88 Mio. Mesuré dans le conteneur de développement, pas sur le PC.

## 7. Pour la qualification indépendante

Le troisième jeu réservé, `G11-OPT-RESERVE-v3.zip`, SHA-256 `c7bbebcbc4f1ae819670719926d8f7e3b4088561c573e5dc429a29698b8e0fc8`, est chez ChatGPT. Claude ne l'a ni demandé ni vu. La [procédure du premier jeu](G11_5A_JEU_RESERVE.md) s'applique, avec trois changements : le commit figé donné par Mathias, les empreintes du **septième candidat** en partie 5, inchangées pour les huitième et neuvième, et le nom et l'empreinte du nouveau ZIP.

Comparer au moteur de `270cad1148647a9bea449c80ef36a0dd71db8e71` : c'est la référence du contrat. La comparaison avec le quatrième candidat, `27d12dcceec96c134ce0726239df007feea68cbf`, est un complément.

ChatGPT est aussi invité à relire [`annotations.json`](../../tests/fixtures/g11-6/annotations.json), sa [revue justifiée](../../tests/fixtures/g11-6/annotations-revue.json) [`petits.json`](../../tests/fixtures/g11-6/petits.json) et les [projets variés](../../tests/fixtures/g11-6/varies), écrits par le développeur.

Rien n'est qualifié sur le PC, la carte B580 ou les vrais modèles.

## 8. Corrections du contre-audit CA-611

Les trois constats ont été reproduits avant toute correction. Les nouveaux essais donnaient 56 échecs sur le premier candidat, et aucun sur le second.

| Constat | Défaut reproduit | Correction |
| --- | --- | --- |
| CA-611-01 | Une valeur, un commentaire ou une valeur par défaut écrits comme un nom de réglage apparaissaient dans le motif | Un réglage est reconnu par sa place, jamais par son allure. Dans le doute, le moteur se tait |
| CA-611-02 | `docs/guide.md.bak` désignait `docs/guide.md` ; un commentaire suffisait | Un chemin est lu en entier, puis comparé. Commentaires et textes d'aide du code ne comptent plus |
| CA-611-03 | `make build` retiré était « retrouvé » dans `make build:prod`, et `npm run test` dans `npm run test:unit` | La commande doit être exacte. Une commande encore offerte, même par un autre fichier, n'est pas retirée |

Trois autres faux signaux de même nature sont corrigés avec eux : plusieurs cibles sur une ligne Make, recettes `just` avec paramètres ou alias, chemin formé par `dossier / "README.md"`.

**Trouvé ensuite par le développeur, dans ses propres corrections.** Un fichier piégé, par exemple une très longue ligne de Makefile ou un commentaire HTML jamais fermé, pouvait bloquer l'analyse. C'est corrigé, essai à l'appui, et toutes les mesures ont été rejouées.

**Limite connue.** `RETIRED_VALUE`, déjà présent avant G11-6, cite une ancienne valeur quand la page l'écrit elle-même : c'est ce qu'il faut corriger dans la page. Les lignes au nom sensible (mot de passe, jeton, secret, clé) en sont exclues. Ce comportement n'a pas changé.

### Mesures rejouées

Le code a été figé dans le commit `415d6ee1ee79f2be79fd9b991cf6852e5da8ad20` avant ces mesures. [Détail](preuves/G11_6_MESURES_CA611.json).

| Jeu | Moteur validé | Premier candidat | Second candidat |
| --- | --- | --- | --- |
| Connu, rappel | 101 / 138 | 115 / 138 | 115 / 138 |
| Connu, précision | 80,9 % | 82,4 % | 82,4 % |
| OpsDesk annotés, rappel | 20 / 41 | 22 / 41 | 22 / 41 |
| OpsDesk annotés, précision | 81,8 % | 82,5 % | 82,5 % |
| ClawFedora annotés, rappel | 2 / 6 | 6 / 6 | 6 / 6 |
| ClawFedora annotés, précision | 13,0 % | 30,8 % | 30,8 % |
| **OpsDesk contrôle, rappel** | 30 / 121 (24,8 %) | 35 / 121 (28,9 %) | **33 / 121 (27,3 %)** |
| **OpsDesk contrôle, précision** | 50,8 % | 45,5 % | **33 / 65 (50,8 %)** |
| ClawFedora contrôle, rappel | 40 / 125 | 50 / 125 | 50 / 125 |
| ClawFedora contrôle, précision | 24,7 % | 27,8 % | 27,8 % |
| Petit projet, rappel | 1 / 12 | 9 / 12 | 9 / 12 |

- **Le seuil de précision est tenu.** Le second candidat ne perd plus de précision sur ce jeu. Tout l'écart vient de deux commits, où une page ou un dossier n'était nommé que dans un commentaire ou un texte d'aide : exactement le défaut CA-611-02. Rien n'a été réglé sur ce jeu.
- **Ce n'est pas une preuve neuve.** Le développeur connaissait déjà le résultat du contrôle avant de corriger. Seul le second jeu réservé peut juger.
- **Deux pages justes sont perdues** sur ces deux commits : elles n'étaient trouvées que grâce à un commentaire. L'une reste en seconde liste.
- Les six critères historiques sont tenus, et les listes du jeu connu sont identiques cas par cas à celles du premier candidat.

### Annotations relues

Chaque document obligatoire a maintenant son passage antérieur, avec sa ligne, et la conséquence du commit, dans [`annotations-revue.json`](../../tests/fixtures/g11-6/annotations-revue.json). Les annotations initiales ne changent pas.

- **Une correction de fait.** `G11-OPSV-006` : la phrase de `CONTRIBUTING.md` était déjà fausse avant le commit. Le document passe d'obligatoire à possible.
- **Effet :** OpsDesk annotés passe de 22 / 41 à 22 / 40 pour le rappel. La précision ne bouge pas. **Les chiffres du tableau restent ceux des annotations initiales.**
- Quatre pages sont seulement incomplètes, pas fausses ; la revue le dit. C'est le point le plus discutable, à juger par ChatGPT.

### Calcul sur un gros projet

Projets inventés, avec un ajout de 400 chemins par fichier technique. Mesuré dans le conteneur de développement, pas sur le PC.

| Pages | Fichiers techniques changés | Moteur validé | Premier candidat | Second candidat |
| --- | --- | --- | --- | --- |
| 500 | 20 | 0,3 s | 1,7 s | 0,4 s |
| 2 000 | 40 | 0,8 s | 8,6 s | 1,0 s |
| 5 000 | 40 | 1,4 s | **22,2 s** | **1,5 s** |

La remarque de ChatGPT était fondée : le premier candidat relisait tout le texte pour chaque page. Le texte est maintenant lu une ou deux fois par fichier changé, quel que soit le nombre de pages ; un essai le vérifie. La mémoire ne change presque pas.

Sur ClawFedora entier : 1,93 s, puis 2,19 s, puis 2,36 s. Lire le code sans ses commentaires coûte donc un peu : **22 % de plus que le moteur validé**.

## 9. Troisième candidat : CA-611-04 et CA-611-05

Les deux constats de ChatGPT ont été reproduits d'abord : 68 des nouveaux essais échouaient sur le second candidat, aucun sur le troisième.

### CA-611-04 : un texte sur plusieurs lignes devenait un réglage

Le moteur fermait un bloc dès qu'il voyait son mot de fin **quelque part** dans une ligne, et prenait un guillemet échappé pour une fermeture. La suite du texte était alors lue comme des réglages. Le défaut touchait plus de formes que l'exemple de départ : listes Bash, blocs imbriqués, fichiers `.env`, `.ini`, `.toml` et `Dockerfile`.

- **Nouvelle règle :** une ligne ne compte que si une vraie commande peut y commencer. Le moteur suit les guillemets, les blocs, les listes et les continuations.
- **Fichiers de réglages :** deux lectures doivent être d'accord, celle d'un shell et celle d'un fichier « une valeur par ligne ». `.toml` est lu par le lecteur standard de Python.
- **Dans le doute, rien n'est montré.** Un texte jamais fermé ou une forme inconnue ne donne aucun nom.
- **Aucune liste de mots sensibles** n'intervient dans cette règle.

Contrôle croisé avec le vrai `bash`, sans réseau : des scripts tirés au hasard, mêlant guillemets, blocs et faux réglages. Sur 14 039 scripts valides joués avec la version finale de cette lecture, **aucun nom que `bash` n'a pas réellement réglé**. Les premiers passages avaient montré deux écarts, un `case` dans une substitution et une espace échappée avant un `#` ; ils sont corrigés. Un tirage au hasard ne prouve pas l'absence de tout autre cas.

**Prix de cette prudence.** Sur les fichiers de ClawFedora et d'OpsDesk, 338 réglages sur 340 restent lus. Les deux perdus sont dans `scripts/linux/lib/runtime.sh`, qui a un `case` dans une fonction entre parenthèses. Un moteur prudent peut donc oublier une page ; il ne doit pas montrer un texte privé.

### CA-611-05 : la même commande dans un autre dossier

`npm run build` retiré à la racine était « retrouvé » dans `frontend/package.json`. Le moteur tient maintenant compte de l'endroit.

| Situation | Réponse du moteur |
| --- | --- |
| Retirée là où la page fait taper la commande | Signalée, indice fort |
| Encore offerte là où la page la fait taper (`cd web`, ou page rangée dans `web/`) | Rien |
| Recette passée dans un fichier vraiment inclus (`include`, `import` de Just), même en chaîne | Rien |
| Recette du même nom dans un fichier indépendant | Signalée |
| La page parle de l'autre dossier sans dire où taper, ou une inclusion est illisible | Signalée, indice moyen, « à vérifier selon le dossier » |

**Limites.** Le moteur ne lance rien et ne suit ni `make -C`, ni `npm --prefix`, ni les modules Just. Un dossier nommé seulement dans une phrase donne un doute, jamais une certitude.

### Mesures rejouées

Moteur figé dans le commit `e648d7b748adb79cac9a6a9abad2fc850ab9f8e6` avant ces mesures. [Détail](preuves/G11_6_MESURES_CA611_2.json).

| Jeu | Rappel, second → troisième | Précision, second → troisième |
| --- | --- | --- |
| Connu, 54 cas | 115 / 138 → 115 / 138 (83,3 %) | 82,4 % → 82,4 % |
| OpsDesk contrôle | 33 / 121 → 33 / 121 (27,3 %) | 33 / 65 → 33 / 65 (50,8 %) |
| ClawFedora contrôle | 50 / 125 → 50 / 125 (40,0 %) | 50 / 180 → 50 / 180 (27,8 %) |
| OpsDesk annotés | 22 / 41 → 22 / 41 | 33 / 40 → 33 / 40 |
| ClawFedora annotés | 6 / 6 → 6 / 6 | 8 / 26 → 8 / 26 |
| Petit projet | 9 / 12 → 9 / 12 | 9 / 12 → 9 / 12 |

- **Ni gain, ni perte, ni page de trop :** les listes sont identiques cas par cas. Ces jeux ne contiennent donc aucun des deux défauts ; ce sont les nouveaux essais qui prouvent les corrections.
- Les six critères historiques sont tenus. Annotations, seuils et jeu connu ne changent pas.
- **Durée :** environ 2,1 s sur ClawFedora entier, comme avant. Sur un projet inventé de 2 000 pages et 40 sous-projets aux commandes toutes homonymes : 3,0 s → 5,4 s, car le moteur examine des commandes qu'il écartait à tort.

## 10. Quatrième candidat : CA-611-06

**Le défaut, trouvé par ChatGPT.** Dans `DEMO_TEXT=$(printf x)#"`, le `#` fait partie du mot. Le moteur le prenait pour un commentaire, ratait le guillemet ouvert et lisait la suite du texte comme un réglage. Le nom privé arrivait jusqu'au rapport.

**Confirmé avec le vrai Bash 5.2.** Les deux exemples de ChatGPT sont valides. Bash range tout le texte dans `DEMO_TEXT` ; `PRIVATE_FRAGMENT` n'existe pas.

**La cause.** Le moteur décidait d'après le seul caractère placé avant le `#`. Or `)`, un accent grave ou une espace ne terminent pas toujours un mot. Quinze autres écritures avaient le même défaut, dont `$((1+1))#`, `(x)#`, `<(x)#`, `[[ x =~ (x)# ]]` et les indices de tableau.

**La correction.** Le moteur retient ce que chaque parenthèse et chaque accent grave ouvre :

| Ce qui se ferme | Le `#` collé juste après |
| --- | --- |
| Un morceau de mot : `$(…)`, accents graves, `$((…))`, `<(…)`, `NOM=(…)` | Du texte |
| Un groupe de commandes : `(…)` en début de commande | Un commentaire |
| Autre chose : motif, fonction, forme inconnue | Doute : aucun nom de ce fichier n'est montré |

Un indice de tableau qui contient une espace suivie d'un `#`, ou un retour à la ligne, est aussi un doute. Aucune liste de mots sensibles, aucune exécution, aucune dépendance. Un seul fichier du moteur change.

**Essais ajoutés : 32.** 19 échouent sur le troisième candidat et réussissent maintenant. 8 témoins (vrais commentaires, vrais indices) et 5 essais de durée réussissaient déjà. Les 25 premiers cas sont comparés au vrai Bash à chaque passage de la suite.

**Tirage au hasard, comparé au vrai Bash.** 12 858 scripts valides, dont 9 580 avec les écritures de ce constat : aucun nom que Bash n'a pas réglé. Sur un même tirage de 1 393 scripts, le troisième candidat en montrait dans 49 et la nouvelle règle dans aucun. Un tirage ne prouve pas l'absence de tout autre cas.

**Mesures.** Moteur figé dans `d2a51f00773c3e7ddce848cff4da1b3cd8339b78` avant de mesurer. Tous les jeux de la partie 9 donnent des listes identiques, cas par cas : ni gain, ni perte, ni page de trop. [Détail](preuves/G11_6_MESURES_CA611_06.json).

- Aucun réglage de ClawFedora ou d'OpsDesk n'est perdu par rapport au troisième candidat.
- Durées, mesurées à la suite sur la même machine : ClawFedora entier 2,2 s avant et après ; projet inventé de 2 000 pages 5,7 s avant, 5,5 s après.

**Limites.** Le moteur se tait sur tout un fichier dans quelques écritures rares et valides : `f()# note`, `commande |# note`, `if (vrai # note`. Il peut alors oublier une page, pas montrer un texte privé.

Second jeu réservé, le jour de ce gel : `NOT_RUN`. Il a été joué ensuite, voir la partie 11.

## 11. Second jeu réservé : `FAIL`

Joué par ChatGPT sur `27d12dcceec96c134ce0726239df007feea68cbf`, sous Linux x86-64 et Python 3.12.14 : 24 cas sur 24, sans erreur. Le développeur n'a reçu que ces chiffres.

| Mesure | Référence historique | Quatrième candidat |
| --- | --- | --- |
| Rappel total | 19 / 46 (41,30 %) | 19 / 46 (41,30 %) |
| Rappel implicite | 5 / 32 (15,62 %) | 5 / 32 (15,62 %) |
| Précision | 20 / 22 (90,91 %) | 20 / 22 (90,91 %) |

| Critère | Résultat |
| --- | --- |
| 1. Conséquences déclarées (9 / 9) et déterministes (5 / 5) lisibles | `PASS` |
| 2. Documents ignorés nommés | `PASS` |
| 3. Aucune conséquence perdue | `PASS` |
| 4. Aucune contradiction affirmée à tort | `PASS` |
| 5. Rappel implicite en hausse | **`FAIL`** |
| 6. Limites de lecture (0,33 page en moyenne, deux au plus) | `PASS` |

**Ce que cela dit :** les gains mesurés par le développeur ne se généralisaient pas. Sur le jeu connu, ils venaient tous d'un seul cas, OPS-008. Le scénario 73 reste `PASS` pour l'ancien moteur, sur le premier jeu ; il est `FAIL` pour le quatrième candidat.

## 12. Cinquième candidat

Moteur figé : `6ffd5725fc1164a4abfd7bff98f6e82c3dcdfcd5`. [Détail cas par cas](preuves/G11_6_MESURES_CANDIDAT_5.json).

### Où les pages se perdaient

Dix projets nouveaux ont été écrits, de langages et de métiers différents : cinq pour régler, cinq pour contrôler. Ils ont été **figés dans `2f1f6fd799a413e92737e517d7959dfea82c7d6d`, avant toute nouvelle règle**. Le quatrième candidat y trouve 4 conséquences sur 34 et 2 sur 32, comme sur le jeu réservé : il se tait.

| Étape | Constat sur les 60 oublis | Conclusion |
| --- | --- | --- |
| Lecture des pages | Toutes lues | Pas la cause |
| **Détection** | **60 oublis sans aucun indice** | **La cause** |
| Classement, seconde liste | 0 page juste en seconde liste | Pas la cause |
| Limite de lecture | Jamais atteinte | Pas la cause |

Le moteur cherchait surtout l'**ancienne valeur écrite telle quelle**. Or une page dit « cinq ouvrages » quand le code dit `MAX_BOOKS = 5`, et « rien n'est retenté » quand on ajoute une boucle `attempt`. Sans mot commun, il n'y avait aucun lien.

### Pistes comparées, sur le réglage seulement

Prototype hors du moteur, 46 conséquences attendues (cinq projets variés et petit projet).

| Piste | Trouvées | Pages de trop | Décision |
| --- | --- | --- | --- |
| Mots rares communs, sans vocabulaire | 15 | 11 | Insuffisant |
| **Vocabulaire français-anglais, notions rares** | 36 | 15 | **Gardée**, puis durcie |
| Ancienne quantité seule en plus (« cinq », « dix minutes ») | +1 | 0 | Gardée comme second indice |
| L'appliquer à tous les fichiers changés | 0 à 1 de plus sur le jeu connu | 9 à 11 de plus | Écartée |
| **Seulement si aucun autre indice n'existe** | Même gain sur les projets variés | 2 à 3 sur le jeu connu | **Gardée** |
| La garder aussi quand une page cite le fichier | +2 sur OpsDesk | Précision du jeu connu : 75,3 % | Écartée : plus de cinq points perdus |
| Seuil fixe | 27 à 28 sur 34 | Plus de bruit sur les gros projets | Remplacé par un seuil selon le nombre de pages |

Un modèle local n'a été ni essayé ni intégré.

### Ce que fait le moteur

1. **Dernier recours seulement.** Si un fichier changé n'a donné aucun indice fort ou moyen, il est comparé à chaque passage des pages Markdown.
2. Le changement et le passage sont traduits en **notions générales** (« nouvel essai », « remboursement », « pare-feu »…), en français comme en anglais.
3. Une notion rare dans le projet compte plus qu'une notion répandue. Il faut au moins une vraie notion commune.
4. **Deux pages au plus par fichier, trois par changement.** Elles suivent la limite de lecture existante.
5. Le résultat est un indice (`SAME_NOTIONS`), jamais une contradiction.

Deux fichiers du moteur changent. Aucun agent, modèle, service, dépendance ou connexion en plus. **Retour arrière :** reprendre les deux fichiers de `27d12dcceec96c134ce0726239df007feea68cbf`.

### Confidentialité

Le motif ne montre **aucun mot lu dans le contenu modifié**, même un mot banal. Il montre le chemin, déjà visible, les notions que ce chemin contient, un nombre, et la ligne de la page. Exemple : « passage au sujet proche de `app/refunds.py` (remboursement) : 1 notion en commun avec le changement ; simple rapprochement, à vérifier ». Trente-six essais le vérifient, avec les écritures pièges de CA-611-04 et CA-611-06. La lecture des réglages, corrigée par CA-611, n'a pas changé.

### Mesures

| Jeu | Rappel : référence → 4e → **5e** | Précision : référence → 4e → **5e** |
| --- | --- | --- |
| **Projets variés, contrôle** | 1 → 2 → **19 sur 32 (59,4 %)** | 1 / 3 → 3 / 5 → **21 / 29 (72,4 %)** |
| Projets variés, réglage | 0 → 4 → **29 sur 34 (85,3 %)** | aucune page → 4 / 4 → **30 / 36 (83,3 %)** |
| Connu, 54 cas | 101 → 115 → **116 sur 138 (84,1 %)** | 80,9 % → 82,4 % → **79,9 %** |
| OpsDesk contrôle | 30 → 33 → **36 sur 121 (29,8 %)** | 50,8 % → 50,8 % → **48,0 %** |
| ClawFedora contrôle | 40 → 50 → **61 sur 125 (48,8 %)** | 24,7 % → 27,8 % → **26,4 %** |
| OpsDesk annotés | 20 → 22 → **22 sur 41** | 81,8 % → 82,5 % → **80,5 %** |
| ClawFedora annotés | 2 → 6 → **6 sur 6** | 13,0 % → 30,8 % → **26,7 %** |
| Petit projet, réglage | 1 → 9 → **11 sur 12** | 1 / 1 → 9 / 12 → **11 / 15** |

- **Conséquences perdues depuis le quatrième candidat : aucune**, sur 267 cas joués.
- Depuis la référence historique, trois pages d'un commit d'OpsDesk (réglage) passent de la lecture immédiate à la seconde liste. C'était déjà le cas au quatrième candidat : le fichier technique n'a changé que dans un commentaire. Le jeu connu ne perd rien.
- Les six critères historiques sont tenus sur le jeu connu : 18 / 18 et 10 / 10, zéro ignoré sans être nommé, zéro perte, zéro contradiction à tort, rappel implicite 66,4 % → 80,0 %, 2,4 pages en moyenne et 14 au plus.
- **Durée :** jeu connu 2,6 s, inchangé. Commits réels de ClawFedora : 16,0 s → 25,8 s pour 40 commits, soit environ 0,25 s de plus par analyse. Projet inventé de 2 000 pages : 5,5 s → 5,1 s. **Mémoire** sur ClawFedora : 98 → 117 Mio. Mesuré dans le conteneur, pas sur le PC.

### À lire avant de conclure

- **Ces projets sont écrits par le développeur**, qui a aussi écrit le vocabulaire. Le contrôle était figé avant les règles et n'a pas servi à régler, mais son auteur le connaissait. L'écart entre réglage (85 %) et contrôle (59 %) montre la part apprise. Un jeu réservé peut donner moins.
- **Le vocabulaire fait presque tout le gain.** Un métier absent de la liste ne sera pas reconnu.
- **La précision peut baisser de plus de cinq points sur un petit projet.** Sur le second jeu réservé, l'ancien moteur avait 90,9 % parce qu'il ne proposait presque rien. Sur les projets variés, plus d'une page proposée sur quatre est de trop. Cet objectif n'est pas bloquant ; s'il est manqué, **Mathias décide**.
- Un changement interne sans effet peut encore proposer une page inutile : le moteur ne comprend pas ce que fait le code.
- Dès qu'un indice existe, le dernier recours ne sert pas. Une seconde page peut donc rester oubliée.
- **Le contrôle a été joué deux fois**, avec des résultats identiques. Entre les deux, une retouche : une version corrective seule ne propose plus rien. Elle vient d'un essai existant du réglage, qui n'a pas été assoupli.

## 13. Sixième candidat : CA-611-07 à CA-611-10

Moteur figé : `e21a418b70cee1c9b7438abf194793134713b065`. [Détail cas par cas](preuves/G11_6_MESURES_CANDIDAT_6.json).

ChatGPT a contre-audité le cinquième candidat : **`FAIL`**. Il a confirmé le gain sur les projets de contrôle, et trouvé quatre défauts. Tous ont été reproduits avant correction. Il n'a pas ouvert le troisième jeu réservé.

| Constat | Défaut | Correction |
| --- | --- | --- |
| **CA-611-07**, bloquant | Quand la lecture immédiate était pleine, un rapprochement par sujet pouvait prendre la place d'une page déjà trouvée | Il ne prend que la place restante. Il ne passe devant aucun autre indice et ne compte pas comme un motif de plus. Sans place, il va en seconde liste |
| CA-611-08 | Un fichier illisible ou trop gros était traité comme vide | Pas de rapprochement sans les deux versions ; le rapport dit « contenu non comparé ». Un fichier vraiment absent ou vide reste comparé |
| CA-611-09 | Le dernier recours servait même quand une règle déclarée ou une contradiction répondait déjà | **Règle choisie : toute réponse suffit** (règle déclarée, contradiction, indice fort ou moyen). Seuls des indices faibles laissent le dernier recours agir |
| CA-611-10 | Temps et mémoire excessifs sur de grandes pages répétitives | Deux passages équivalents comptent une fois ; seules les notions utiles sont gardées ; le travail est borné |

**Deux défauts voisins, trouvés en corrigeant :**

- Le résumé envoyé à un agent, limité en taille, pouvait perdre des pages établies à cause d'un rapprochement. Les rapprochements en sortent maintenant les premiers, et le total reste compté.
- `NAMED_BY_SOURCE` disait « nomme maintenant cette page » sans pouvoir lire l'ancienne version. Il se tait dans ce cas.

**Les plafonds ne changent pas.** Les bornes de travail sont nouvelles : 6 millions de caractères de pages (ClawFedora en compte 2,8) et 3 millions de comparaisons. Une borne atteinte est écrite dans les limites du rapport et à côté de chaque fichier concerné. Au-delà, les pages les plus courtes et les changements les moins coûteux passent d'abord.

### Mesures

- **Mêmes pages retrouvées que le cinquième candidat sur les 267 cas**, et aucune perte depuis le quatrième. Les tableaux de la partie 12 restent valables, sauf un : OpsDesk contrôle propose une page inutile de moins (36 / 74, soit 48,6 % au lieu de 48,0 %).
- Depuis la référence historique, seules les trois pages d'OpsDesk décrites en partie 12 passent en seconde liste.
- 150 projets tirés au hasard : rapprochements identiques à ceux du cinquième candidat, ligne pour ligne. L'accélération ne change donc pas le résultat.
- 12 projets tirés au hasard, lecture pleine ou non : avec ou sans rapprochement, les pages établies restent les mêmes, dans le même ordre.

| Durée et mémoire, dans le conteneur | 4e | 5e | **6e** |
| --- | --- | --- | --- |
| 25 fichiers, 30 000 paragraphes répétés | 0,1 s, 36 Mio | 6,1 s, 78 Mio | **0,1 s, 36 Mio** |
| 500 fichiers, 100 000 paragraphes répétés | 0,7 s, 52 Mio | non joué, trop long | **0,5 s, 53 Mio** |
| 100 fichiers, 28 000 paragraphes tous différents | 0,2 s, 40 Mio | 35,2 s, 100 Mio | **0,6 s, 45 Mio** |
| 24 Mo de pages (borne atteinte et dite) | 3,9 s, 203 Mio | 18,7 s, 846 Mio | **3,9 s, 209 Mio** |
| 40 commits réels de ClawFedora, moyenne de deux passages | 25,7 s | 37,3 s | **32,6 s** |

Sur ClawFedora, une analyse prend donc environ 0,17 s de plus qu'au quatrième candidat.

### Limites

- Les limites de la partie 12 demeurent : projets et vocabulaire écrits par le développeur, métiers absents non reconnus, pages parfois inutiles.
- Une règle déclarée fait taire le dernier recours pour ce fichier : une autre page utile peut rester oubliée. Aucun cas mesuré n'est touché.
- **Confidentialité, réserve de ChatGPT :** aucun mot privé n'est montré, mais un texte privé peut influencer le choix d'une page et le nombre de notions annoncé.
- Une règle à valeur déclencheuse (`contains`) lit encore un contenu illisible comme vide. C'est le comportement de l'ancien moteur : au pire, il demande une relecture de trop. Si les deux versions sont illisibles, la règle ne se déclenche pas, mais le rapport dit « contenu non comparé ».

Troisième jeu réservé : `NOT_RUN`. Réception physique : `NOT_RUN`.

## 14. Septième candidat : CA-611-11

Moteur figé : `6836128dcd5f16556106775961d2653c22c766b6`. [Détail cas par cas](preuves/G11_6_MESURES_CANDIDAT_7.json).

ChatGPT a contre-audité le sixième candidat : **`NO_GO`**. Il a confirmé les gains de repérage et de vitesse, et trouvé un défaut bloquant dans le **résumé envoyé aux agents**. Le rapport complet, lui, était juste.

### Le défaut

| Situation, 40 pages à relire par règle | Pages dans le résumé | Taille |
| --- | --- | --- |
| Quatrième candidat | 40 | 23 752 octets |
| Cinquième et sixième candidats | **30** | 18 501 octets |
| **Septième candidat** | **40** | 23 751 octets |

**Cause profonde.** Le résumé tient dans 24 000 octets et se réduit par paliers : 60, 30, 15, 6 puis 2 pages. Le palier se choisissait sur un rapport qui contenait déjà les rapprochements par sujet. Quelques octets de plus pouvaient donc faire changer de palier et retirer dix pages obligatoires.

La correction du sixième candidat ne retirait que les pages trouvées **seulement** par sujet. Elle laissait six autres effets, tous reproduits :

1. un rapprochement ajouté à une page qui a déjà un indice établi ;
2. une page à indice faible, traitée à tort comme trouvée seulement par sujet ;
3. un indice faible caché par le rapprochement quand le palier ne montre qu'un motif ;
4. les références en plus dans `potential_review` ;
5. les notes et la limite ajoutées par cette recherche ;
6. les totaux, qui peuvent prendre un chiffre de plus.

### La correction

1. Le moteur reconstruit le rapport **tel qu'il serait sans rapprochement**, et choisit le palier sur lui seul, avec la règle d'avant.
2. Les rapprochements prennent ensuite les octets qui restent. Si tout ne tient pas, le résumé retire d'abord leurs notes, puis les rapprochements un par un, puis la mention de limite.
3. Les totaux restent ceux du rapport complet, et `shortened` dit toute coupe.

La garantie vient de cet ordre, pas d'un cas particulier. Le budget, les paliers, les plafonds et les seuils ne changent pas. Au pire, pour loger un chiffre de plus dans les totaux, le résumé retire le nombre `other_files`, purement informatif.

**Défaut voisin corrigé, même principe.** Un dossier de changement refuse plus de 200 conséquences. Une simple page au sujet proche pouvait faire refuser un dossier de 200 conséquences établies. Elle n'est plus ajoutée dans ce cas, et la couverture du dossier le dit. Au-delà de 200 conséquences établies, le refus demeure. Un seul fichier change pour cela : `change_dossier.py`.

### Les preuves

- 71 essais ajoutés, aucun essai existant modifié. Ils comparent chaque résumé à un **témoin** : la même analyse, sans rapprochement, et l'ancien algorithme recopié dans l'essai. Sur le sixième candidat, 49 échouent.
- Les budgets sont essayés à l'octet près autour de chaque palier, de 3 à 180 pages, avec des noms longs, accentués, japonais et des emojis.
- Hors de la suite : 600 projets de plus tirés au hasard, soit 33 823 budgets, et 120 vrais commits d'OpsDesk et de ClawFedora. Aucune conséquence établie perdue.
- Sans rapprochement, le résumé est **identique octet pour octet** à celui d'avant G11-6.

| Invariant maintenant vérifié | Essais |
| --- | --- |
| Tout ce que montre le témoin reste montré, motifs compris | T01 à T09, T11, T14, T15, T18 |
| Budget tenu, en octets, avec tout alphabet | T08, T09, T10 |
| Totaux vrais, toute coupe dite | T11, T15, et l'essai du chiffre de plus |
| Une page rapprochée n'est citée que si le résumé montre pourquoi | T07, T12, T14 |
| Rapport complet intact, résultat stable | T16 |
| Même résultat depuis l'outil des agents | T17 |
| Aucun changement sans rapprochement | T13, vérifié dans chaque scénario |

### Mesures

Le rapport complet ne change pas : **résultats identiques au sixième candidat sur les 267 cas**. Les mesures des parties 12 et 13 restent donc valables.

| Durée et mémoire, dans le conteneur | 6e | **7e** |
| --- | --- | --- |
| 25 fichiers, 30 000 paragraphes répétés | 0,1 à 0,2 s, 36 Mio | 0,1 s, 36 Mio |
| 500 fichiers, 100 000 paragraphes répétés | 0,7 s, 51 Mio | 0,5 à 0,7 s, 52 Mio |
| 100 fichiers, 28 000 paragraphes différents | 0,6 à 0,7 s, 45 Mio | 0,7 s, 45 Mio |
| 24 Mo de pages (borne atteinte et dite) | 4,0 à 4,5 s, 209 Mio | 3,7 à 4,6 s, 209 Mio |
| Résumé d'un rapport de 180 pages | 0,7 ms | 1,0 ms |

Les 40 commits réels de ClawFedora ont pris 40 s puis 44 s, un seul passage chacun : l'écart est du même ordre que le bruit de la machine, car l'analyse elle-même n'a pas changé.

### Limites

- Les limites des parties 12 et 13 demeurent.
- Un rapport trop gros reste réduit, comme avant : le résumé montre alors moins de pages que le rapport, et le dit.
- Quand la place manque, un agent peut ne pas voir une suggestion. Le total et `shortened` le signalent.
- Un dossier déjà ouvert garde ses anciennes suggestions. S'il contient des suggestions et atteint 200 lignes, une nouvelle conséquence établie peut encore le faire refuser, sans coupe muette. Les retirer effacerait un historique : ce n'est pas fait.

Troisième jeu réservé : `NOT_RUN`. Réception physique : `NOT_RUN`.

## 15. Huitième candidat : CA-611-12

Code figé : `1fd0463ee4a9281c39db8a806eae7ac910462b97`. [Preuves](preuves/G11_6_MESURES_CANDIDAT_8.json).

ChatGPT a contre-audité le septième candidat : **`NO_GO_PENDING_CA_611_12`**. Il a confirmé la correction de CA-611-11 et celle du dossier de 200 conséquences. Il a trouvé un défaut bloquant dans les **dossiers de changement**.

### Le défaut

Un dossier accepte 200 conséquences, et 1 000 motifs par conséquence. Le septième candidat protégeait la première limite, pas la seconde.

| Une page, 1 000 motifs établis | Sans rapprochement | Avec un rapprochement |
| --- | --- | --- |
| Sixième et septième candidats | Dossier enregistré | **Dossier refusé** : 1 001 motifs |
| **Huitième candidat** | Dossier enregistré | Dossier enregistré, 1 000 motifs, rapprochement écarté et annoncé |

Reproduit avant correction dans les deux formes de ChatGPT : 250 fichiers et 4 règles, 25 fichiers et 40 règles.

**Cause.** `_reconcile_items` ajoutait tous les motifs du moteur sans compter la place. Le dépassement n'apparaissait qu'à la validation, qui refuse le dossier entier.

### La correction

Un seul fichier de production change : `change_dossier.py`. `_fit_subjects` compte d'abord les motifs enregistrés et les nouveaux motifs établis, doublons fusionnés. Les rapprochements n'entrent que dans la place restante, dans l'ordre du moteur. Le reste est annoncé dans `coverage.limitations`, avec le nom de la page.

- Le même calcul sert aux trois cas : page nouvelle, page déjà suivie, page reportée d'un dossier clos.
- Un rapprochement déjà enregistré ne prend pas de place une seconde fois.
- Quand rien n'est gardé, la ligne reste comme si l'analyse n'avait rien trouvé : décision, contexte et preuves ne bougent pas.
- Plus de 1 000 motifs établis : toujours refusé. Le message dit maintenant la limite.

**Écarté** : couper dans la validation, qui doit contrôler et non modifier ; couper dans le moteur, qui ne connaît pas les motifs déjà enregistrés ; retirer d'anciens rapprochements pour faire de la place, car cela réécrirait l'historique.

### Les preuves

31 essais ajoutés, aucun essai existant modifié. Tous vont jusqu'au dossier écrit et relu. Joués sur le septième candidat, `clawfedora.__file__` vérifié :

| Essais | Septième candidat | Huitième |
| --- | --- | --- |
| Reproduction, 1 000 motifs et un rapprochement (2) | Échec | Réussi |
| Trois rapprochements, deux places (1) | Échec | Réussi |
| Page déjà pleine et décidée, nouvelle analyse, répétition (1) | Échec | Réussi |
| Rapprochement déjà enregistré qui revient (1) | Échec | Réussi |
| Page reportée d'un dossier clos (1) | Échec | Réussi |
| Comparaison avec un témoin, limites réduites (12 projets) | 6 échecs | Réussi |
| Historique plein : refus dit, rien n'est touché (1) | Échec sur le texte du message seulement | Réussi |
| Témoins : 999 et 1 000 motifs, 1 001 refusés (6) | Réussi | Réussi |
| Dossiers de 199, 200 et 201 conséquences (6) | Réussi | Réussi |

Hors de la suite : 200 projets de plus tirés au hasard, deux analyses successives, neuf couples de limites réduites. 441 analyses ont annoncé une coupe. Aucun motif établi perdu, aucun refus légitime contourné.

### Mesures

Les cinq fichiers du moteur ont les mêmes empreintes que le septième candidat. Les 267 cas publics, rejoués, donnent des **résultats identiques, cas par cas**.

Sur le code figé, en local : 6 297 essais réussis, 23 ignorés, aucun échec, en Python 3.12 et 3.13 ; sept parcours OpenClaw (modèles et services simulés), 59 verdicts sur 59 `PASS`, arrêt propre ; 1 647 scripts valides comparés au vrai Bash, aucune fuite.

### Limites

- Une page dont l'historique est plein, **rapprochements anciens compris**, refuse encore un nouveau motif établi. Le refus est dit et le dossier reste intact. Faire de la place demanderait d'effacer un historique : décision à prendre par Mathias, pas dans ce lot.
- L'annonce d'une coupe vaut pour la dernière analyse, comme les autres limites de couverture.
- **Défaut voisin constaté, non corrigé, déjà présent sur `main`** : un dossier peut respecter les deux limites et dépasser 16 Mo. Il est alors écrit, mais plus relisible. Constaté à 52 Mo, avec 490 fichiers et 200 pages, sans aucun rapprochement. Près de cette taille, un rapprochement pourrait aussi faire franchir la limite. **Corrigé depuis, au neuvième candidat** ([partie 16](#16-neuvième-candidat-dossiers-trop-gros)).
- La partie 14 dit ses six effets « tous reproduits ». Les effets 4 et 5 le sont par des essais (T14, T15) qui en mêlent plusieurs, pas isolément.

Troisième jeu réservé : `NOT_RUN`. Réception physique : `NOT_RUN`. La V1 n'est pas clôturée.

## 16. Neuvième candidat : dossiers trop gros

Code figé : `5aca70c0616ced5e9cc990080a349ce2572a99ff`. [Preuves](preuves/G11_6_MESURES_CANDIDAT_9.json).

Mathias a demandé d'intégrer le correctif du défaut signalé en partie 15, sans attendre le contre-audit du huitième candidat.

### Le défaut

ClawFedora refuse de lire un fichier privé de plus de 16 Mo, mais ne vérifiait pas la taille avant d'écrire. Un dossier conforme aux limites de 200 conséquences et 1 000 motifs pouvait peser 52 Mo : l'analyse répondait `ANALYSED`, puis plus aucun dossier du projet n'était lisible. Près de la limite, une simple suggestion par sujet suffisait. Ce défaut existe sur `main`.

### La correction

1. Toute écriture d'un fichier privé de suivi est refusée avant de toucher au fichier précédent, si le résultat ne pourrait plus être relu. L'export suit la même règle.
2. Si une suggestion par sujet fait seule franchir la limite, l'analyse est refaite sans elle, et la couverture le dit.
3. Une clôture, un abandon, ou l'annonce d'une coupe s'écrit sans indentation quand la place manque. Le contenu est le même ; le fichier, lui, pèse environ un quart de moins (12,0 Mo contre 9,0 Mo sur un dossier de 120 pages).

La limite de 16 Mo ne change pas.

### La réserve de 500 Ko, essayée puis retirée

La première version de ce correctif (`4f367ab8`) gardait 500 Ko libres dans un dossier ouvert. **Vérification faite, elle dégradait l'existant** :

| Dossier existant de 15,7 Mo | Huitième candidat | Réserve de 500 Ko | **Neuvième candidat** |
| --- | --- | --- | --- |
| Décider une ligne | Accepté | **Refusé** | Accepté |
| Enregistrer un résultat de publication | Accepté | **Refusé** | Accepté |
| Nouvelle analyse | Accepté | **Refusé** | Accepté |
| Abandonner | Accepté | Accepté | Accepté |

L'écriture sans indentation protège mieux, sans rien retirer aux dossiers existants.

### Les preuves

- 10 essais ajoutés, aucun essai antérieur à ce correctif modifié. Tous échouent sur le huitième candidat. Celui du dossier existant échoue aussi sur la version à réserve.
- 2 essais ajoutés après le gel du code, sans le modifier : si la place manque avant un envoi, rien ne part ; si elle manque après, le résultat est refusé avec un message clair, rien n'est renvoyé, et le dossier s'abandonne.
- La vraie limite de 16 Mo est essayée sans la modifier : dossier trop gros refusé, dossier de 15,7 Mo utilisé puis clos, dossier à 200 octets du bord abandonné.
- Hors de la suite, 75 projets au hasard comparés à un témoin sans rapprochement, avec des limites placées de 1 octet sous à 2 000 octets au-dessus de sa taille : 490 dossiers acceptés puis abandonnés, 264 coupes annoncées, 70 refus légitimes, aucune conséquence établie perdue.

### Mesures

Les cinq fichiers du moteur ont les mêmes empreintes. Les 267 cas publics, rejoués, donnent des **résultats identiques, cas par cas**.

Sur le code figé, en local : 6 307 essais réussis, 23 ignorés, aucun échec, en Python 3.12 et 3.13 ; sept parcours OpenClaw (modèles et services simulés), 59 verdicts sur 59 `PASS`, arrêt propre ; 1 649 scripts valides comparés au vrai Bash, aucune fuite.

### Limites

- Un dossier déjà écrit au-delà de 16 Mo reste illisible.
- Un dossier ouvert plein refuse décisions, missions et résultats de publication, sans rien abîmer. Il reste à le clore ou à l'abandonner. Un envoi en cours garde alors son état « tenté » : il demande une vérification et n'est pas renvoyé seul.
- Une clôture ou un abandon serait encore refusé si le dossier restait trop gros sans indentation : cas non rencontré, le gain dépasse 20 % sur les dossiers mesurés.
- Les suggestions déjà enregistrées comptent dans la taille et ne sont pas purgées.

Troisième jeu réservé : `NOT_RUN`. Réception physique : `NOT_RUN`. La V1 n'est pas clôturée.

## 17. Dixième candidat : un dossier plein n'en bloque aucun autre

Code figé : `bb501089bdf4aa2ed0f7b39939aab828a82a608c`. [Preuves](preuves/G11_6_MESURES_CANDIDAT_10.json).

Mathias a demandé de stabiliser le moteur, sans nouvelle fonctionnalité. Ce candidat intègre `main` (`d64f013f`), puis corrige deux défauts trouvés en revérifiant la limite de 16 Mo.

### Les deux défauts

Il faut deux dossiers ouverts dans le même projet, dont un plein, avec un envoi déjà préparé ou tenté.

1. **Reprise après une coupure.** Le dossier plein ne pouvait pas noter ce que l'on savait de son envoi. La reprise s'arrêtait là : les dossiers suivants n'étaient pas repris. Une erreur de projet était enregistrée, et elle **interdisait encore de clore les autres dossiers après l'abandon du dossier plein**.
2. **Restauration d'une sauvegarde.** Chaque destination doit être marquée « à relire », car la sauvegarde peut être plus ancienne que GitHub ou Notion. Le dossier plein arrêtait ce marquage : lui et les suivants gardaient leur ancien état.

Dans les deux cas, rien n'était envoyé une seconde fois.

### La correction

- À la reprise, le dossier plein est laissé tel quel et les autres sont traités. Il garde son état « tenté », ne peut pas être clos tel quel, et peut être abandonné.
- Après une restauration, l'avertissement « à relire » s'écrit même dans un dossier plein, sans indentation. Une nouvelle décision y reste refusée.
- Si la place manque même sans indentation, les autres dossiers sont marqués, et l'erreur de projet reste : aucune clôture n'est possible.

La limite de 16 Mo et les gardes d'approbation ne changent pas.

### Les preuves

3 essais ajoutés : tous échouent sur le neuvième candidat et réussissent sur celui-ci. Aucun essai antérieur n'est modifié.

Les 75 projets au hasard de la partie 16 sont rejoués : 490 dossiers acceptés puis abandonnés, 264 coupes annoncées, 70 refus légitimes, comme avant. Le dossier existant de 15,7 Mo reste utilisable.

### Mesures

Les cinq fichiers du moteur ont les mêmes empreintes. Les 267 cas publics, rejoués, donnent des **résultats identiques, cas par cas**. La durée ne change pas (24,7 s et 24,8 s sur les 40 cas de contrôle de ClawFedora).

Sur le code figé, en local : 6 323 essais réussis, 23 ignorés, aucun échec, en Python 3.12 et 3.13 ; sept parcours OpenClaw sur la livraison npm approuvée (modèles et services simulés), 59 verdicts sur 59 `PASS`, arrêt propre ; 1 710 scripts valides comparés au vrai Bash, aucune fuite.

Un premier lancement des sept parcours a été refusé : l'espace de processus de l'essai n'avait pas d'init. Le lancement a été corrigé hors du dépôt, et la garde n'a pas changé.

### Limites

- À la reprise, un dossier plein ne crée plus d'erreur de projet. Il se reconnaît à son envoi resté « tenté », et toute action dessus répond qu'il est trop volumineux.
- Un dossier plein même sans indentation, au moment d'une restauration, laisse une erreur de projet que l'abandon de ce dossier n'efface pas. Cas provoqué dans un essai, jamais rencontré : le gain sans indentation dépasse 20 % sur les dossiers mesurés.
- Les autres limites de la partie 16 restent vraies.

Troisième jeu réservé : `NOT_RUN`. Réception physique : `NOT_RUN`. La V1 n'est pas clôturée.

## 18. Onzième candidat : CA-611-13 à CA-611-15

ChatGPT a contre-audité le dixième candidat (`453a072c`) : `NO_GO`. Le repérage, l'intégration de `main` et la livraison npm sont corrects ; les trois défauts concernent les dossiers saturés. Ils ont été reproduits sous Linux avant toute correction, avec la vraie limite de 16 Mo.

### Les causes

| Constat | Cause |
| --- | --- |
| **CA-611-13**, bloquant : dossier impossible à abandonner | Toute sortie réécrivait le dossier entier. Saturé, il ne pouvait plus rien enregistrer, pas même son abandon. Chaque restauration ajoutait aussi un avertissement identique, et l'erreur de projet bloquait les autres dossiers |
| **CA-611-14**, bloquant : fausse fraîcheur | Une destination passait pour relue dès que l'avertissement « à relire » manquait. Si le marquage échouait, une ancienne lecture devenait donc récente |
| **CA-611-15** : reprise peu visible | `recover()` renvoyait le refus d'écriture, mais personne ne le lisait. La préparation restait `PREPAREE` |

### La correction

1. **Un fichier voisin, seulement en dernier recours.** Quand un dossier ne tient plus, même sans indentation, seul le changement est écrit dans `suite-chg-….json`, à côté. Le dossier plein n'est pas modifié. Le fichier est lié à l'empreinte du dossier et relu avec lui partout ; il est vérifié avant d'être écrit.
2. **Pour cinq cas seulement :** avertissement après restauration, reprise après interruption, relecture d'une destination, clôture et abandon. Une décision ou un nouvel envoi restent refusés dans un dossier plein.
3. **Un avertissement identique n'est écrit qu'une fois**, tant que personne n'a relu la destination.
4. **Le début du marquage est noté dans l'état du projet.** Tant qu'il n'est pas fini, toute lecture antérieure est affichée « à relire ». Une vraie relecture rétablit la fraîcheur de sa destination seule. La reprise termine le marquage.
5. **Un projet déjà bloqué par une version précédente** est libéré par `/changement reprendre`, même si une autre erreur a remplacé celle de la restauration. Les autres erreurs de projet ne sont jamais effacées.
6. Si le disque refuse d'enregistrer jusqu'à l'erreur, la restauration s'arrête et la destination n'est pas créée.

La limite de 16 000 000 octets, les approbations et l'envoi unique ne changent pas.

### Les preuves

- 27 essais ajoutés dans `tests/test_change_dossier_saturated.py`. Sur le dixième candidat, 24 échouent ; les 3 autres vérifient des garde-fous qui tenaient déjà.
- Le parcours de ChatGPT est rejoué : départ à 15 999 800 octets, douze restaurations de suite, taille stable, abandon avec un motif d'un caractère, autre dossier clos.
- Dossiers sans indentation à 0, 1, 10, 192, 193 et 400 octets de la limite : tous abandonnés, historique antérieur identique.
- Code figé `4cbcc27d07fe52bbad4eaac694a58fec596e6761` : 6 350 essais réussis et 23 ignorés sur Python 3.12, autant sur 3.13 ; 267 cas publics identiques au dixième candidat ; sept parcours OpenClaw, 59 vérifications sur 59 (modèles et services simulés) ; 1 710 scripts Bash sans fuite, joués sur `d7cda294`, où le code concerné est identique. [Preuves](preuves/G11_6_MESURES_CANDIDAT_11.json).
- Cinq essais antérieurs changent, aucun n'est supprimé. Quatre attendaient qu'un dossier plein ne note rien : ils exigent maintenant que l'état connu soit écrit. Le cinquième remplaçait une fonction interne et accepte son nouveau paramètre.

- Hors suite, 24 parcours tirés au hasard (restaurations, pannes, relectures, fusion, abandon) sont joués sur un dossier plein et sur un dossier libre : mêmes états, même fraîcheur, aucun envoi en plus. Seule différence, voulue : le dossier plein refuse une nouvelle analyse et le dit.

### Limites

- Un dossier plein n'accepte plus de nouvelle analyse. Après une restauration, s'il reste une analyse à faire, il faut donc l'abandonner plutôt que le clore.
- Après la mise à jour, un projet restauré par une ancienne version peut demander une fois de relire des destinations déjà relues. C'est le choix prudent.
- Une version antérieure de ClawFedora ignore le fichier voisin : elle verrait encore ouvert un dossier saturé abandonné ici.
- Si le dossier est modifié à la main après une clôture gardée à côté, il est refusé à la lecture.
- L'export d'un projet reste refusé si l'ensemble dépasse 16 Mo.
- Un dossier déjà écrit au-delà de 16 Mo reste illisible.
- Deux dossiers ouverts pour le même dépôt empêchent toujours une nouvelle analyse, comme avant : il faut en clore ou en abandonner un.

Troisième jeu réservé : `NOT_RUN`. Réception physique : `NOT_RUN`. La V1 n'est pas clôturée.

## 19. Douzième candidat : CA-611-16 à CA-611-18

ChatGPT a contre-audité le onzième candidat (`872d1306`) : `NO_GO`. Les corrections CA-611-13 à CA-611-15 tiennent dans les cas normaux. Trois nouveaux défauts bloquants touchent les états gardés sur disque. Ils ont été reproduits sous Linux sur ce commit exact, avant toute correction.

### Une cause commune

Le code concluait à partir d'un **signe manquant** ou indirect. Quatre hypothèses étaient fausses :

1. une empreinte différente veut dire que la suite est déjà intégrée ;
2. un fichier voisin absent veut dire qu'il n'y en a jamais eu ;
3. une date plus récente que la restauration prouve une relecture ;
4. un texte d'erreur qui ressemble désigne la même erreur.

La règle est maintenant : **un état n'est cru que s'il est prouvé. Sinon, il est dit perdu ou à relire.**

### CA-611-16 : la suite d'un dossier plein pouvait se perdre sans un mot

| Reproduction | Onzième candidat | Douzième candidat |
| --- | --- | --- |
| Un saut de ligne ajouté au dossier | « à relire » perdu, lecture dite récente | Rien ne change : le contenu est comparé, pas la mise en page |
| Fichier voisin supprimé | Retour muet à l'ancien état | Dossier signalé, non lu |
| Ancien fichier voisin remis après un abandon | Dossier rouvert | Dossier signalé, non lu |

- Un petit registre, `context/changes/suites.json`, dit quelle suite va avec quel dossier. Il n'existe que si un dossier est plein.
- Chaque écriture est annoncée, faite, puis confirmée. Après une coupure, on retrouve l'état d'avant ou celui d'après, jamais un mélange.
- Un dossier dont la suite manque ou ne correspond pas n'est **ni lu ni deviné**. Il apparaît dans l'état du projet, pour la personne et pour les agents. Les autres restent utilisables.
- Deux issues : remettre les fichiers ensemble depuis une sauvegarde, ou `/changement abandonner ID raison`. Les fichiers douteux sont gardés sous un nom `ecart-…`.
- L'envoi, l'export et l'analyse du même dépôt restent refusés tant que ce dossier est incohérent : il peut contenir un envoi au sort inconnu ou une réserve acceptée.

### CA-611-17 : le temps qui passe créait une fausse fraîcheur

- Après une restauration interrompue, une ancienne lecture datée dans le futur devenait « récente » quand l'horloge la rattrapait.
- Chaque restauration porte maintenant un numéro. Un dossier prouve son marquage en portant ce numéro. **Aucune date n'est plus comparée.**
- Seule une vraie relecture rétablit la fraîcheur de sa destination. Finir un marquage interrompu ne l'efface pas.

### CA-611-18 : une erreur sans rapport était effacée

- La reprise effaçait toute erreur contenant « trop volumineux ». Elle n'efface plus que l'erreur exacte d'un dossier précis, quand la reprise entière a réussi et que ce dossier se relit.
- La décision est prise sous le verrou : une nouvelle erreur arrivée entre-temps est gardée. Ce cas, que ChatGPT n'avait pas joué, est confirmé sur le onzième candidat.

### Défauts voisins trouvés et corrigés

1. Une ligne reprise d'un dossier clos avant la restauration gardait sa lecture comme récente.
2. Une erreur qui peut partir seule remplaçait une autre erreur, ensuite perdue. L'ancienne est maintenant gardée et affichée.
3. Un projet restauré sans son fichier d'état n'était pas marqué.
4. Un état de projet illisible laissait les lectures passer pour récentes.
5. Une seconde restauration qui échoue tout de suite laissait croire aux lectures de la première.
6. Une destination relue avant la fin du marquage était refusée ou oubliée.

### Les preuves

- Code figé : `6f95553ed8f4f63cbc2237d3745900e04519c3d3`. Sous `src/`, il est identique à `c8497d56653d2af20a107a342638b508abbe4d35`, sur lequel les campagnes locales ont été jouées ; seul le nouveau fichier d'essais est plus rapide.
- 75 essais ajoutés dans `tests/test_change_dossier_persistence.py`. **56 échouent sur le onzième candidat**, mais tous ne prouvent pas un défaut. En définissant à vide trois noms internes nouveaux, il en reste 50 : 2 appellent encore une fonction qui n'existait pas, 5 n'attendent qu'un autre message, 2 comptent les écritures. **41 montrent un mauvais comportement.**
- Coupures avant et après chaque écriture, l'une après l'autre : restauration, relecture, abandon, réintégration, réparation. L'état est relu depuis le disque.
- Tailles exactes : 15 999 800, 15 999 990, 15 999 999, 16 000 000 et 16 000 001 octets.
- Hors suite : 80 suites d'opérations tirées au hasard (coupures, horloge fausse, fichiers abîmés) et 24 parcours comparés entre dossier plein et dossier libre, sans écart.
- Suites complètes de `c8497d56` : 6 424 essais réussis et 23 ignorés sur Python 3.12, autant sur 3.13 ; 267 cas publics identiques au onzième candidat ; sept parcours OpenClaw, 59 vérifications sur 59 (modèles et services simulés) ; 1 710 scripts Bash sans fuite. [Preuves](preuves/G11_6_MESURES_CANDIDAT_12.json).
- **Première CI non verte, le 31 décembre (`6fe2878c`).** `python-3.12`, `python-3.13` et `fedora-45-contract` ont dépassé leur durée maximale de 20 minutes et ont été arrêtés. Aucun essai n'avait échoué ; Fedora les avait tous finis. Cause : machines lentes et nouveaux essais trop longs (248 s). Ils passent à 117 s : la plupart utilisent une petite limite, et les cas clés restent joués à 16 Mo.
- **Deuxième CI non verte, le 1er janvier (`e41772bd`).** 17 contrôles obligatoires sur 18 sont verts. `python-3.12` est arrêté deux fois à 20 minutes, sans essai en échec. Les nouveaux essais y ajoutent environ 3 min 30, et les machines de GitHub varient beaucoup. **Mathias a décidé** de porter à 35 minutes la durée maximale de `python-3.12`, `python-3.13`, `fedora-45-contract` et `quality`. Aucun essai, contrôle ni seuil ne change.
- **Un essai antérieur est adapté**, aucun n'est supprimé : `test_the_file_beside_is_bound_to_its_dossier`. Un dossier modifié à la main sous sa clôture était refusé avec le message « après sa clôture » ; il l'est toujours, avec le message commun « derniers états ». La protection est la même.

### Format et compatibilité

- Nouveaux éléments : `suites.json`, `restore_id` dans l'état du projet, `restored` dans un dossier, `before` dans une erreur de projet. Les anciens dossiers se lisent sans conversion.
- Une restauration interrompue par une version précédente est reconnue et terminée.
- Un fichier voisin écrit par le onzième candidat n'a pas de registre : son dossier est signalé comme incohérent. Cette version n'a jamais été publiée ni installée.
- **Ne pas revenir à une version antérieure quand `suites.json` existe** : elle ignorerait la suite et pourrait montrer ouvert un dossier abandonné ici.

### Limites

- Si le fichier voisin **et** le registre disparaissent ensemble, rien ne signale la perte : le dossier plein ne peut plus recevoir de marque. De même, remettre ensemble trois anciens fichiers cohérents équivaut à restaurer une sauvegarde.
- Une sauvegarde faite pendant une écriture peut contenir des fichiers désaccordés. Ils sont alors signalés, pas devinés.
- Un dossier plein se lit plus lentement : environ 0,14 s au lieu de 0,05 s pour l'état d'un projet. Un dossier ordinaire ne change pas.
- Les limites de la partie 18 sur les dossiers pleins restent valables.

Troisième jeu réservé : `NOT_RUN`. Réception physique : `NOT_RUN`. La V1 n'est pas clôturée.

## 20. Treizième candidat : CA-611-19 et CA-611-20

ChatGPT a contre-audité le douzième candidat (`0e0c8fbc`). Les corrections CA-611-16 à CA-611-18 sont confirmées. Verdict : `NO_GO`, pour deux défauts bloquants. Ils ont été reproduits à l'identique sous Linux sur ce commit, avant toute correction.

### CA-611-19 : un dossier encore connu pouvait disparaître sans un mot

- **Cause.** L'inventaire ne regardait que les fichiers `chg-….json` présents. Si ce fichier disparaissait, la suite et le registre n'étaient même pas consultés.
- **Avant.** Le dossier sortait de la liste sans erreur, et l'export réussissait sans lui.
- **Maintenant.** L'inventaire réunit trois preuves déjà présentes : les dossiers, leurs suites et `suites.json`. Aucun registre n'est ajouté.
- Un dossier connu dont le fichier principal manque ou est illisible est signalé, pour la personne, les agents et la reprise. Rien n'est reconstruit et aucun fichier restant n'est touché.
- Son dépôt n'est plus connu : il n'est pas deviné. L'export, l'analyse et l'envoi sont donc refusés pour tout le projet. Les autres dossiers se consultent, se décident et s'abandonnent normalement.

### CA-611-20 : le bilan se disait relu alors qu'un dossier était illisible

- **Cause.** La fraîcheur était calculée sur les seuls dossiers lisibles.
- **Avant.** `READ_AFTER_RESTORE`, avec aucune destination restante, à côté d'une erreur pourtant affichée.
- **Maintenant.** Un dossier illisible empêche de dire « tout est relu ». L'état existant `PARTLY_READ` suffit, aucun état n'est ajouté.
- Le bilan distingue les destinations relues, celles à relire, et les dossiers dont les destinations ne peuvent plus être établies (`destinations_unknown`, qui nomme les dossiers, pas des destinations supposées).
- Les lectures prouvées des autres dossiers sont gardées. Réparer ou abandonner le dossier ne crée aucune lecture.

### Défaut voisin corrigé

La reprise recopiait l'incohérence dans l'état du projet. L'erreur y restait après la réparation, et prenait la place d'une erreur sans rapport. Elle est maintenant lue sur les fichiers à chaque consultation, et disparaît avec sa cause.

### Les preuves

- Code figé : `473e12cc3b866003bf729742f809e9699f0484a9`. Un seul fichier du logiciel change : `change_dossier.py`.
- 16 essais ajoutés dans `tests/test_change_dossier_inventory.py`. 15 échouent sur le douzième candidat, mais tous ne prouvent pas un défaut : 3 butent seulement sur un champ nouveau, 1 sur un nom interne, 2 sur une phrase nouvelle. **9 montrent un mauvais comportement.** Parmi ces 9, un fichier principal illisible était déjà annoncé, mais il arrêtait tout le projet.
- Suite complète, Python 3.12 et 3.13 : 6 441 essais réussis, 23 ignorés, aucun échec.
- 267 cas publics : résultats identiques au douzième candidat, cas par cas.
- Sept parcours OpenClaw, modèles et services simulés : 59 verdicts sur 59 `PASS`.
- 80 suites d'opérations tirées au hasard, avec pertes de fichiers, et 24 parcours comparés entre dossier plein et dossier libre : aucun écart.
- Mesures : [`preuves/G11_6_MESURES_CANDIDAT_13.json`](preuves/G11_6_MESURES_CANDIDAT_13.json).
- Aucun essai antérieur n'est modifié ni supprimé.

### Sauvegarder et restaurer sans rien perdre

1. Sauvegarder l'ensemble avec la sauvegarde de ClawFedora, qui copie tout le dossier `context/`.
2. Ne jamais remettre un seul fichier. `chg-….json`, `suite-chg-….json` et `suites.json` vont ensemble, et viennent de la même sauvegarde.
3. Une sauvegarde cohérente est un **ancien état**. La restauration de ClawFedora marque ses lectures « à relire ». Des fichiers recopiés à la main ne sont pas marqués : relire alors les destinations.
4. Ne pas revenir à une version de ClawFedora qui ne connaît pas `suites.json` tant que ce fichier existe. En cas de besoin, restaurer une sauvegarde complète faite avec cette ancienne version.

### Limites, à accepter par Mathias

- **Perte ensemble du fichier voisin et du registre.** ChatGPT l'a reproduite : un dossier plein abandonné redevient ouvert sans alerte. Plus rien ne prouve la perte. Aucun troisième registre n'est ajouté, par décision. La protection est la sauvegarde complète.
- De même, un dossier **ordinaire** dont l'unique fichier est supprimé à la main ne laisse aucune preuve dans ces fichiers.
- Si le fichier principal d'un dossier plein est perdu **sans sauvegarde**, le projet reste consultable, mais l'export, l'analyse et l'envoi y restent refusés. Ce dossier ne peut pas être abandonné : il n'y a plus rien à clore.
- Un dossier ordinaire illisible bloque toujours l'état de tout le projet, et le dit, comme avant.
- Les autres limites des parties 18 et 19 restent valables.

Troisième jeu réservé : `NOT_RUN`. Réception physique : `NOT_RUN`. La V1 n'est pas clôturée.

## 21. Quatorzième candidat : CA-611-21

ChatGPT a contre-audité le treizième candidat (`f3a33252`). Les corrections CA-611-19 et CA-611-20 sont confirmées. Verdict : `NO_GO`, pour un défaut P2. ChatGPT l'a reproduit sous Windows, avec une adaptation locale de certaines fonctions du système. Il a été reproduit à l'identique sous Linux, sur ce commit, avant toute correction.

### Le défaut

- **Reproduction.** Un dossier plein de `example/ops`, avec un recalcul dû. Dans son fichier principal, seul le nom du dépôt est changé à la main.
- **Attendu.** Le recalcul est refusé et reste dû.
- **Obtenu.** L'incohérence était vue, mais attribuée au dépôt modifié. Le dossier sortait de l'inventaire de son vrai dépôt. Le recalcul répondait `NOT_NEEDED`, et l'obligation `context_stale` était effacée du disque.
- **Cause.** Le dépôt était lu dans le fichier que l'on venait de juger incohérent. Un fichier lisible n'est pas un fichier intègre.
- La garde des publications refusait toujours l'envoi : aucun envoi non autorisé n'a été démontré.

### La correction

- Le dépôt d'un dossier incohérent n'est retenu que si `suites.json` confirme encore l'empreinte de ce contenu, et si le nom est valide. Sinon il est **inconnu**, et aucun inventaire complet n'est possible.
- L'empreinte est celle du contenu, comme avant : une autre mise en forme ne change rien.
- L'état à venir (`next`) ne compte que s'il a été annoncé depuis un état enregistré.
- Si seule la suite est perdue, le dépôt reste connu : les autres dépôts ne sont pas bloqués.
- `NOT_NEEDED` reste possible quand l'inventaire est fiable. Un recalcul préparé reste dû jusqu'à sa fin.
- Un seul fichier du logiciel change : `change_dossier.py`. Aucun registre, format ni droit n'est ajouté.

### Deux effets de la même cause, reproduits et corrigés

- **Plantage.** Un nom de dépôt remplacé par une liste ou un objet arrêtait l'état du projet avec une `TypeError`. L'incohérence est maintenant signalée normalement.
- **Abandon.** Abandonner le dossier modifié l'attribuait pour de bon à l'autre dépôt. Il manquait alors dans l'historique du vrai dépôt. L'abandon est maintenant refusé, sans rien modifier, dans un seul cas : le registre ne confirme pas le fichier, **et** l'état du projet ne suit pas ce dépôt ou attribue le dossier à un autre. Dans les autres cas, l'abandon reste possible comme avant.

**Décision à confirmer par Mathias :** ce refus restreint un peu l'abandon. Pour en sortir, il faut remettre les fichiers d'une sauvegarde.

### Les preuves

- Code figé : `c06dee3805dd371a4b2491dcdfc2e5d418ea91a7`.
- 20 essais ajoutés dans `tests/test_change_dossier_repository.py`. 13 échouent sur le treizième candidat, tous sur un comportement. Dans 3 de ces 13, le nom affiché était juste, mais plus rien ne le prouvait.
- Les 7 autres sont des témoins, déjà réussis avant : recalcul mené jusqu'au bout, `NOT_NEEDED` légitime, suite seule perdue, écriture en cours.
- Suite complète, Python 3.12 et 3.13 : 6 461 essais réussis, 23 ignorés, aucun échec.
- 267 cas publics : résultats identiques au treizième candidat, cas par cas.
- Sept parcours OpenClaw, modèles et services simulés : 59 verdicts sur 59 `PASS`.
- 80 suites d'opérations tirées au hasard, avec pertes de fichiers et dépôts modifiés, et 24 parcours comparés entre dossier plein et dossier libre : aucun écart. Ces scripts ne sont pas dans le dépôt.
- Mesures : [`preuves/G11_6_MESURES_CANDIDAT_14.json`](preuves/G11_6_MESURES_CANDIDAT_14.json).
- Incident : une première version refusait l'abandon trop largement. Deux essais existants l'ont montré. La règle a été réduite, et ces essais sont inchangés.
- Aucun essai antérieur n'est modifié ni supprimé.

### Limites

- Si le registre est perdu ou illisible, le dépôt d'un dossier plein n'est plus prouvé. L'export, l'analyse et l'envoi sont alors refusés pour tous les dépôts du projet, jusqu'à la réparation.
- Les empreintes prouvent une concordance, pas une origine. Une modification coordonnée du dossier, de la suite et du registre n'est pas détectée.
- Si le registre ne confirme plus le fichier et que le nom est changé pour un autre dépôt suivi, l'abandon n'est refusé que si la dernière analyse contredit ce nom.
- Un dossier **ordinaire** n'est pas dans le registre : une modification valide de son fichier n'est pas détectée.
- Les limites de la partie 20 restent valables. Aucune n'est encore acceptée par écrit par Mathias.

Troisième jeu réservé : `NOT_RUN`. Réception physique : `NOT_RUN`. La V1 n'est pas clôturée.

## 22. Quinzième candidat : CA-611-22 et CA-611-23

ChatGPT a contre-audité le quatorzième candidat (`a8fc8f7d`) : `GO_WITH_RESERVATIONS`. CA-611-21 est confirmé corrigé. Deux défauts P3, non bloquants, ont été trouvés. Ils ont été reproduits à l'identique sous Linux sur ce commit, avant toute correction.

### CA-611-22 : une preuve mal formée était acceptée

- **Avant.** Une entrée de `suites.json` comme `["not-a-digest", {}]` suffisait pour croire l'état annoncé ensuite, et donc le dépôt du dossier.
- **Maintenant.** Un couple ne compte que s'il a la forme écrite par ClawFedora : deux éléments, une empreinte SHA-256, puis une empreinte ou rien. L'état à venir ne compte pas si l'état enregistré est mal formé.
- **Récupération inchangée.** Seule l'identification du dépôt est plus stricte. Un couple de fichiers réellement présent se lit et se confirme comme avant, même si l'état précédent est absent (réparation après perte du registre).

### CA-611-23 : un état de projet mal formé arrêtait l'abandon

- **Avant.** Une dernière analyse remplacée par une liste non vide, un texte ou un nombre donnait une `AttributeError`. Une valeur vide (`[]`, `0`) passait pour « aucune analyse », et l'abandon était accepté. Un numéro de schéma de type invalide donnait une `TypeError`.
- **Maintenant.** L'abandon est refusé avec sa raison, et aucun fichier n'est modifié. « Aucune analyse » (`null`) reste une valeur normale.

### Réserve sur l'abandon : réduite, pas supprimée

Au quatorzième candidat, un dossier dont le dépôt avait été changé à la main pour un autre dépôt **suivi** pouvait être abandonné sous ce nom, si aucune dernière analyse ne disait le contraire. Le recalcul dû pour le vrai dépôt pouvait alors être oublié.

- **Preuve déjà présente.** ClawFedora garde la copie locale de chaque commit sous son dépôt. Si le commit du dossier n'est pas gardé pour le dépôt indiqué, mais l'est pour un autre dépôt suivi, l'abandon est maintenant refusé. Aucun registre ni format n'est ajouté.
- **Ce qui reste possible.** Il faut réunir tout ceci : le nom est changé pour un autre dépôt suivi, le registre ne confirme plus le fichier, aucune dernière analyse ne nomme ce dossier, **et** la copie locale ne départage pas les dépôts. C'est le cas si elle est absente ou modifiée, si les deux dépôts ont ce commit, ou si l'analyse porte sur une livraison sans commit.
- **Conséquence.** Le dossier est abandonné sous le mauvais dépôt. Un recalcul demandé ensuite pour le vrai dépôt peut répondre `NOT_NEEDED` et effacer l'obligation.
- **Que faire.** Quand un dossier est signalé incohérent, ne pas l'abandonner pour contourner l'erreur. Remettre d'abord les fichiers cohérents d'une sauvegarde complète.

**Décision à prendre par Mathias :** accepter ou non cette réserve réduite, et le refus d'abandon qui l'accompagne. Elle n'était pas encore acceptée à ce stade ; la suite est en [partie 23](#23-seizième-candidat-ca-611-24-à-ca-611-26).

### Les preuves

- Code figé : `f827845708472e4694f2577d11e9b1b264579acd`. Un seul fichier du logiciel change : `change_dossier.py`.
- 17 essais ajoutés dans `tests/test_change_dossier_proofs.py`. 12 échouent sur le quatorzième candidat, tous sur un comportement. Les 5 autres sont des témoins déjà réussis : preuves valides, transitions récupérables, abandons légitimes.
- Les fichiers sont comparés octet par octet après chaque refus.
- Suite complète, Python 3.12 et 3.13 : 6 478 essais réussis, 23 ignorés, aucun échec.
- 267 cas publics : résultats identiques au quatorzième candidat, cas par cas.
- Sept parcours OpenClaw, modèles et services simulés : 59 verdicts sur 59 `PASS`.
- 80 suites d'opérations tirées au hasard, avec pertes de fichiers et dépôts modifiés, et 24 parcours comparés entre dossier plein et dossier libre : aucun écart. Ces scripts ne sont pas dans le dépôt.
- Mesures : [`preuves/G11_6_MESURES_CANDIDAT_15.json`](preuves/G11_6_MESURES_CANDIDAT_15.json).
- Aucun essai antérieur n'est modifié ni supprimé.

### Limites

Les limites des parties 20 et 21 restent valables, sauf celle sur l'abandon, remplacée par la réserve ci-dessus.

Troisième jeu réservé : `NOT_RUN`. Réception physique : `NOT_RUN`. La V1 n'est pas clôturée.

## 23. Seizième candidat : CA-611-24 à CA-611-26

ChatGPT a contre-audité le quinzième candidat (`967ddd0f`) : `GO_WITH_RESERVATIONS`. CA-611-22 et CA-611-23 sont confirmés corrigés. Trois défauts P3, non bloquants, ont été trouvés. Ils ont été reproduits sous Linux sur ce commit, avant toute correction.

### CA-611-24 : un numéro de schéma approximatif était accepté

- **Cause.** Pour Python, `true` et `1.0` sont égaux à `1`. Une liste ou un texte donnait une `TypeError`.
- **Avant.** Un état de projet avec `"schema": true` ou `1.0` était lu comme valide.
- **Maintenant.** Le type est vérifié avant la valeur. Un numéro absent ou d'un autre type, un numéro plus récent et un numéro plus ancien donnent trois refus différents. Rien n'est converti, et aucun fichier n'est modifié. Un état absent reste normal.
- **Même règle aux endroits liés :** le fichier d'un dossier, et l'import d'un export. Un état importé avec `true` aurait été refusé à la lecture suivante.

### CA-611-25 : un commit partagé passait pour une preuve d'appartenance

- **Cause.** L'abandon d'un dossier abîmé était refusé dès que la copie locale de son commit manquait pour son dépôt et existait pour un autre. Or un fork a les mêmes commits. Et la copie initiale était reconnue même si son contenu avait changé.
- **Avant.** Le dossier d'un dépôt dont la dernière analyse était juste ne pouvait pas être abandonné, et le message l'attribuait au fork.
- **Maintenant.** Trois cas, dans cet ordre :
  1. La dernière analyse d'un **autre** dépôt nomme le dossier : refus.
  2. La dernière analyse de **son** dépôt le nomme, avec le même commit ou la même analyse : l'abandon est possible.
  3. Aucune ne le nomme, et un autre dépôt suivi connaît aussi son commit : refus. Le message dit que rien ne départage les dépôts, sans en désigner un.
- **Copie modifiée.** La présence d'une copie sert seulement à douter, jamais à prouver. Une copie modifiée n'est donc plus présentée comme intacte. L'analyse refuse toujours une copie de révision qui ne correspond plus à son manifeste.
- **Plus prudent qu'avant** quand les deux dépôts ont le commit et qu'aucune analyse ne nomme le dossier : l'abandon était accepté, il est refusé. Il faut alors restaurer une sauvegarde.

### CA-611-26 : une erreur de projet mal formée arrêtait la consultation

- **Cause.** `project_error` était utilisé comme un objet sans vérifier son type.
- **Avant.** Un texte, une liste ou un nombre donnait une `AttributeError`. Une valeur vide (`""`, `[]`, `0`, `{}`) passait pour « aucune erreur ». La reprise remplaçait ensuite l'erreur illisible par une autre.
- **Maintenant.** La consultation continue et montre ce qui est établi. L'erreur illisible est signalée sans son contenu, interdit toute clôture, et reste dans le fichier à l'identique. Une nouvelle erreur la garde derrière elle. Si une partie est lisible, elle est montrée. La lecture s'arrête à deux niveaux.
- **Mêmes défauts aux endroits liés, corrigés aussi :**
  - Les lignes suivies pour chaque dépôt (`last_error`, `pending`, `last_analysis`, `remote`) provoquaient la même erreur, ou étaient ignorées.
  - Une erreur de livraison effaçait une erreur indépendante valide, qui disparaissait avec elle. Elle est maintenant gardée.

### Réserves de persistance : acceptées par Mathias

Mathias a accepté les réserves de persistance déjà documentées, le 1er janvier 2027. Cette acceptation couvre la perte simultanée de certaines preuves, décrite dans les parties 20 à 22. Elle n'autorise aucun affaiblissement des contrôles d'intégrité, de publication ou de reprise.

Pour l'abandon, il reste ce cas : le nom du dépôt est changé pour un autre dépôt suivi, le registre ne confirme plus le fichier, aucune dernière analyse ne nomme le dossier, **et** son commit n'est plus connu pour aucun autre dépôt suivi (ou l'analyse porte sur une livraison sans commit). Le recalcul dû pour le vrai dépôt peut alors être oublié. Il faut restaurer une sauvegarde complète plutôt qu'abandonner.

### Les preuves

- Code figé : `089942182d6fe6e2a54d5839aa0817f44366677e`. Un seul fichier du logiciel change : `change_dossier.py`. Aucun registre, format, droit ni dépendance n'est ajouté.
- 53 essais ajoutés dans `tests/test_change_dossier_state.py`. Sur le quinzième candidat, 43 échouent sur un comportement, 3 seulement sur le message, et 7 témoins réussissent déjà.
- Les fichiers sont comparés octet par octet après chaque refus et chaque consultation.
- **Échec en CI, corrigé.** La première version (`ec5099b1`) a échoué sur GitHub : un nouvel essai modifiait la copie initiale, que ClawFedora garde en lecture seule. En local, les essais tournent en administrateur, et cette protection n'y joue pas. L'échec a été reproduit avec un compte ordinaire, puis l'essai lève la lecture seule avant d'écrire. Son exigence et le logiciel ne changent pas.
- Les mesures locales ci-dessous ont été prises sur `39a29fc4715853cdb4b4e5954c0f6f4124353dbf`. Le code figé n'en diffère que par cette ligne d'essai. Les essais du dossier de changement ont été rejoués dessus avec un compte ordinaire.
- Suite complète, Python 3.12 et 3.13 : 6 531 essais réussis, 23 ignorés, aucun échec.
- 267 cas publics : résultats identiques au quinzième candidat, cas par cas.
- 1 710 scripts valides comparés au vrai Bash : aucune fuite.
- Sept parcours OpenClaw, modèles et services simulés : 59 verdicts sur 59 `PASS`.
- 80 suites d'opérations tirées au hasard et 24 parcours comparés entre dossier plein et dossier libre : aucun écart. Ces scripts ne sont pas dans le dépôt.
- Mesures : [`preuves/G11_6_MESURES_CANDIDAT_16.json`](preuves/G11_6_MESURES_CANDIDAT_16.json).
- Aucun essai antérieur n'est modifié ni supprimé.

### Limites

- Une erreur illisible ne part pas toute seule : il faut remettre une sauvegarde cohérente.
- L'intégrité de la copie initiale est contrôlée par l'inventaire du projet, pas par l'abandon.
- Les autres limites des parties 20 à 22 restent valables.

Troisième jeu réservé : `NOT_RUN`. Réception physique : `NOT_RUN`. La V1 n'est pas clôturée.

## 24. Dix-septième candidat : CA-611-27 à CA-611-30

ChatGPT a contre-audité le seizième candidat (`5acc9460`) : `NO_GO`. CA-611-24 est confirmé corrigé, CA-611-25 et CA-611-26 le sont en partie. Quatre défauts sont démontrés. Ils ont été reproduits sous Linux sur ce commit, avant toute correction.

**Cause commune.** Chaque fonction lisait l'état d'un dépôt à sa façon. La même ligne pouvait être dite incohérente à l'écran et servir de preuve à l'abandon. Une seule description dit maintenant ce que le logiciel écrit dans cette ligne, avec quel type. La consultation, la clôture, l'abandon, l'analyse et l'import s'en servent tous.

### CA-611-27 (P1, bloquant) : une livraison effaçait une erreur indépendante

- **Avant.** Préparer une livraison valide remettait l'erreur du projet à zéro, même si elle n'avait aucun rapport avec cette livraison. Elle disparaissait aussi quand elle était gardée derrière une erreur de livraison.
- **Maintenant.** Seule l'erreur de livraison part. Les erreurs indépendantes et les parties illisibles restent.
- **Essais** sur le vrai parcours : préparation, analyse, deuxième préparation de la même livraison, reprise. Aucun dossier n'est créé en double.

### CA-611-28 (P1, bloquant) : un morceau d'analyse autorisait un abandon

- **Avant.** Une dernière analyse réduite à l'identifiant du dossier et à son commit suffisait à abandonner un dossier sous un mauvais dépôt. Une ligne déjà signalée comme incohérente suffisait aussi.
- **Maintenant.** L'abandon d'un dossier abîmé est refusé si la ligne d'un dépôt suivi est incohérente, ou si sa dernière analyse est incomplète. Une preuve valide du registre garde la priorité, et les abandons légitimes restent possibles.
- **Essais** : chaque champ manquant un par un, lignes incohérentes de l'un ou l'autre dépôt, dossier de 15 999 990 octets avec sa suite. Fichiers identiques octet par octet après chaque refus.

### CA-611-29 (P2) : `"remote": null` faisait planter la consultation

- **Maintenant.** Une valeur absente, vide ou `null` veut dire partout la même chose : rien n'est encore connu de l'état distant. La consultation, l'analyse et la restauration la traitent ainsi.

### CA-611-30 (P2) : le contenu d'une erreur mal formée était affiché

- **Avant.** Un objet placé dans `reason` était transmis tel quel à l'écran et aux agents. Un balayage a montré le même défaut dans presque tous les champs de la ligne.
- **Maintenant.** Un champ d'un type inattendu est signalé par un message général, sans son contenu. Un champ inconnu ajouté à côté de champs valides n'est pas transmis. Tout reste dans le fichier.

### Trouvés en plus et corrigés

- Les marques de restauration de l'état du projet (`destination_freshness`, `closed_before`, `restore_id`) sont contrôlées de la même façon.
- L'import acceptait une ligne mal formée, refusée ensuite à chaque lecture. Il la refuse maintenant, sans rien écrire.
- Une liste à la place d'un mot dans un dossier donnait une erreur technique. C'est maintenant un refus lisible.

### Les preuves

- Code figé : `56a3960be758aa4929f0d108cb5d188830f73b0e`. Un seul fichier du logiciel change : `change_dossier.py`. Aucun registre, format, droit ni dépendance n'est ajouté.
- 39 essais ajoutés dans `tests/test_change_dossier_rows.py`. Sur le seizième candidat, 33 échouent, 6 témoins réussissent déjà. L'un d'eux abîme **chaque champ** écrit dans l'état du projet avec chaque type JSON.
- Un balayage des actions (reprendre, analyser, clore, abandonner, restaurer, livrer, exporter) a été fait en plus : aucune erreur imprévue, aucun contenu affiché, aucune ligne incohérente réécrite. Il n'est pas dans le dépôt.
- Tous les essais du dossier de changement ont aussi été joués avec un compte ordinaire, avant l'envoi : 706 réussis, aucun échec.
- Suite complète, Python 3.12 et 3.13 : 6 570 essais réussis, 23 ignorés, aucun échec.
- 267 cas publics : résultats identiques au seizième candidat, cas par cas.
- 1 710 scripts valides comparés au vrai Bash : aucune fuite.
- Sept parcours OpenClaw, modèles et services simulés : 59 verdicts sur 59 `PASS`.
- 80 suites d'opérations tirées au hasard et 24 parcours comparés entre dossier plein et dossier libre : aucun écart. Ces scripts ne sont pas dans le dépôt.
- Mesures : [`preuves/G11_6_MESURES_CANDIDAT_17.json`](preuves/G11_6_MESURES_CANDIDAT_17.json).
- Aucun essai antérieur n'est modifié ni supprimé.

### Limites

- **Une erreur indépendante ne part plus jamais d'elle-même**, même quand sa cause est réparée : par exemple une carte documentaire illisible, puis corrigée. Elle interdit la clôture, mais pas l'abandon. Jusqu'ici, la livraison suivante l'effaçait par accident. Il faut restaurer une sauvegarde. Un essai antérieur (CA-611-18) exige ce comportement : le changer demande une décision de Mathias.
- Le contrôle porte sur le type des champs et sur la forme des commits. Un texte faux mais bien formé reste affiché comme un texte.
- Une analyse complète et cohérente, écrite à la main sous un mauvais dépôt, reste crue : les empreintes prouvent une concordance, pas une origine.
- Un dossier abîmé ne peut plus être abandonné tant que la ligne d'un des dépôts suivis est incohérente. Il faut restaurer une sauvegarde.
- Les réserves acceptées par Mathias et les autres limites des parties 20 à 23 restent valables.

Troisième jeu réservé : `NOT_RUN`. Réception physique : `NOT_RUN`. La V1 n'est pas clôturée.

## 25. Dix-huitième candidat : CA-611-31 à CA-611-34

ChatGPT a contre-audité le dix-septième candidat (`8c97d667`) : `NO_GO`. Les quatre défauts ont été reproduits sur ce commit, avant toute correction. Mathias a fixé la règle : une erreur indépendante est gardée, mais une erreur vraiment résolue ne doit pas bloquer pour toujours.

### CA-611-31 (P1, bloquant) : une preuve vide autorisait un abandon

- **Avant.** Une dernière analyse dont l'identifiant ou une empreinte était vide, ou valait « invalid », suffisait à abandonner un dossier de 15 999 990 octets sous un mauvais dépôt.
- **Maintenant.** Identifiants, empreintes, commits et dates ont la forme exacte que le logiciel écrit, sinon la ligne du dépôt est dite illisible et l'abandon est refusé. Deux références sans commit ne sont plus jugées égales pour autant.
- **Ce qui reste permis.** Une analyse ancienne sans `rules`, ou une analyse incomplète mais lisible, sert toujours. La preuve valide du registre garde la priorité.

### CA-611-32 (P2, bloquant) : une carte réparée bloquait toujours la clôture

- **Avant.** L'erreur `JSON illisible: documentary-map.json` restait après la réparation. La reprise disait « à jour », l'analyse « doublon », et la clôture était refusée pour toujours.
- **Maintenant.** `/changement reprendre` la lève, sous verrou, si tout ceci est vrai :
  - l'erreur nomme exactement la carte, et c'est toujours la même que celle vue au début de la reprise ;
  - la carte existe, se lit, et passe toute la validation ;
  - la dernière analyse de chaque dépôt suivi, s'il y en a une, a été faite avec cette carte, et rien n'y est en attente ni en erreur ;
  - aucune étape de la reprise n'a échoué à cause d'elle.
- Une carte **absente** n'est pas une carte réparée. Un texte qui ressemble à cette erreur, sans la nommer exactement, ne part jamais.
- Lever l'erreur n'autorise rien d'autre : une ligne à examiner, une analyse due ou un envoi incertain interdisent encore la clôture.

### CA-611-33 (P2) : des règles malformées étaient rendues par la consultation

- **Maintenant.** `rules` ne contient que des noms de règles et leurs empreintes. Vide, absent et `null` restent valables. Sinon la ligne est signalée sans son contenu, qui reste dans le fichier.

### CA-611-34 (P2) : une seconde erreur effaçait la première

- **Maintenant.** Deux causes indépendantes ont chacune leur place, en plus de l'erreur de livraison et de celle de restauration. La même cause répétée ne s'empile pas : ses derniers mots remplacent les précédents. Chaque cause part seule, après sa propre vérification.
- **Au-delà de deux**, les causes partagent une place qui commence par « trop de causes distinctes pour être vérifiées une à une ». Elle ne part jamais d'elle-même.
- Le champ existant `before` suffit : aucun registre ni journal ajouté.

### Quelles erreurs partent, et comment

| Erreur du projet | Ce qui la lève |
| --- | --- |
| Livraison refusée | La même livraison préparée avec succès |
| Restauration inachevée | La fin du marquage, à la reprise |
| Carte documentaire | `/changement reprendre`, carte réparée et analysée |
| Ligne de dépôt malformée | `/changement reprendre`, toutes les lignes de nouveau lisibles |
| Dossier plein ou illisible, nommé | `/changement reprendre`, ce dossier relu en entier |
| Verrou déjà pris | `/changement reprendre`, une reprise complète réussie |
| Tout autre texte, erreur illisible, trop de causes | Une personne : remettre une sauvegarde cohérente |

Corriger une cause puis la faire vérifier n'est pas effacer une erreur : aucune commande n'efface une erreur sur demande.

### Trouvés en plus et corrigés

- Une livraison refusée n'était plus reprise quand une autre erreur arrivait après elle.
- Un texte quelconque à la place d'une date, d'un commit ou d'un mot d'état du suivi était affiché tel quel. Il est signalé sans son contenu.
- Une analyse abîmée dans un dossier pouvait être recopiée dans l'état du projet. Elle est refaite.
- Après un refus de clôture pour une erreur du projet, le message conseillait `/changement analyser`, qui n'y pouvait rien. Il conseille `/changement reprendre`.

### Les preuves

- Code figé : `9683ffc9a27f7c18fae020839c6feae040890362`. Un seul fichier du logiciel change : `change_dossier.py`. Aucun registre, format, droit ni dépendance n'est ajouté.
- 95 essais ajoutés dans `tests/test_change_dossier_errors.py`. Sur le dix-septième candidat, 68 échouent, tous sur le comportement et aucun sur un nom interne ; 27 témoins réussissent déjà. Deux constantes nouvelles y ont été remplacées par leur valeur pour cette mesure.
- **Anciens états.** Six états (base, référence, livraison, deux dossiers, restauration, import) ont été écrits par le vrai code de cinq versions antérieures, dont celle de `2aa0468f` où `rules` n'existait pas. Les 30 sont lus, réparés après une carte abîmée, et leur dossier, quand il y en a un, peut être abandonné. Ce script n'est pas dans le dépôt.
- Tous les essais du dossier de changement ont aussi été joués avec un compte ordinaire : 801 réussis, aucun échec.
- Suite complète, Python 3.12 et 3.13 : 6 665 essais réussis, 23 ignorés, aucun échec.
- 267 cas publics : résultats identiques au dix-septième candidat, cas par cas.
- 1 710 scripts valides comparés au vrai Bash : aucune fuite.
- Sept parcours OpenClaw, modèles et services simulés : 59 verdicts sur 59 `PASS`.
- 80 suites d'opérations tirées au hasard et 24 parcours comparés entre dossier plein et dossier libre : aucun écart. Ces scripts ne sont pas dans le dépôt.
- Mesures : [`preuves/G11_6_MESURES_CANDIDAT_18.json`](preuves/G11_6_MESURES_CANDIDAT_18.json).
- Aucun essai antérieur n'est modifié ni supprimé.

### Limites

- **Carte supprimée volontairement** : son erreur reste. Remettre une carte valide, même vide (`{"schema": 1, "checks": []}`), puis lancer `/changement reprendre`.
- Une version antérieure écrivait certaines erreurs de carte sans la nommer. Celles qui ne permettent pas de reconnaître la carte restent, par prudence.
- Une erreur dont le logiciel ne sait pas vérifier la cause (disque plein, texte inconnu) reste, même résolue. Il faut remettre une sauvegarde cohérente. Elle interdit la clôture, pas l'abandon.
- Au-delà de deux causes indépendantes, les textes les plus anciens peuvent être coupés à 1 000 caractères ; la coupe est marquée « … ».
- Une ligne dont une empreinte, un commit, une date ou un mot d'état a été changé à la main est refusée entière. Le motif d'une erreur et le chemin d'un manifeste restent des textes libres, affichés comme tels.
- Une analyse complète et cohérente, écrite à la main sous un mauvais dépôt, reste crue : les empreintes prouvent une concordance, pas une origine. Réserve acceptée par Mathias.
- Les réserves acceptées et les autres limites des parties 20 à 24 restent valables, sauf le blocage permanent d'une erreur réparée.

Troisième jeu réservé : `NOT_RUN`. Réception physique : `NOT_RUN`. La V1 n'est pas clôturée.

## 26. Dix-neuvième candidat : CA-611-35 à CA-611-39

ChatGPT a contre-audité le dix-huitième candidat (`3aa60393`, code `9683ffc9`) : `NO_GO`. Les cinq défauts ont été reproduits sur ce code avant d'être corrigés.

**Deux causes communes.**

- Une valeur mal écrite était prise pour une valeur absente, ou pour une valeur normale qui lui ressemble.
- Une vérification levait une erreur qu'elle n'avait pas vraiment contrôlée.

### CA-611-35 (P1, bloquant) : une marque de fraîcheur fausse devenait normale

- **Avant.** `false`, `0`, `[]` ou `{}` à la place de la marque valaient « rien à signaler ». Des lectures faites avant un import redevenaient `READ`, et la clôture passait. C'était un recul : le dix-septième candidat les refusait.
- **Maintenant.** Seuls les trois mots écrits par une version du logiciel sont reconnus. Absent et `null` gardent leur sens d'origine, mais n'effacent pas ce que l'import avait noté. Tout le reste rend la fraîcheur inconnue et interdit la clôture.

### CA-611-36 (P1, bloquant) : une date impossible servait de preuve

- **Avant.** `2027-99-99T99:99:99Z` ou un décalage `+99:99` avaient la bonne forme, et permettaient d'abandonner un dossier de 15 999 990 octets sous un mauvais dépôt. Un mot inconnu en majuscules passait pour un état.
- **Maintenant.** Une date doit exister dans le calendrier. Chaque champ n'accepte que les mots que le logiciel y a déjà écrits, relevés dans toutes ses versions.

### CA-611-37 (P2, bloquant) : une livraison refusée pouvait être oubliée

- **Avant.** Derrière une erreur illisible, une seconde erreur absorbait celle de la livraison. Après réparation, la livraison n'était pas refaite.
- **Maintenant.** L'erreur de livraison et celle de restauration gardent toujours leur place. Seules les erreurs indépendantes partagent la leur. Une analyse ne répond que de la livraison qu'elle a lue, si c'est encore celle du disque.

### CA-611-38 (P2) : une nouvelle erreur partait avec l'ancienne

- **Avant.** La même erreur, revenue pendant une reprise, était levée par la vérification faite juste avant.
- **Maintenant.** Chaque enregistrement d'erreur porte un numéro tiré au hasard. La reprise ne lève que celui qu'elle a vu au début. Ni l'heure ni le texte ne décident.

### CA-611-39 (P2) : un numéro de schéma `true` ou `1.0` était accepté

- **Maintenant.** La carte, le registre, le fichier voisin et l'import ne reconnaissent que le nombre entier `1`. Une version plus récente est refusée sans être modifiée.

### Défauts voisins trouvés et corrigés

Chacun a été reproduit avant correction et vient d'une des deux causes ci-dessus.

- Un commit, un recalcul ou une restauration levait l'erreur d'une livraison refusée, sans l'avoir analysée.
- Une livraison préparée pendant l'analyse de la précédente était perdue, sans aucune erreur. Ce défaut est plus ancien que le dix-huitième candidat.
- Un commit ou un recalcul pouvait prendre la place d'une livraison en attente.
- Un manifeste lu avant le verrou pouvait effacer un refus plus récent.
- Un numéro de restauration vide ou mal formé était ignoré.
- Une date impossible dans une destination la faisait passer pour relue.
- Une date quelconque dans une erreur du projet était affichée.

### Effet visible

`/changement reprendre` traite maintenant, dans le même passage, l'analyse en attente, le recalcul dû puis la livraison refusée. Rien n'est envoyé.

### Les preuves

- Code figé : `0385947989084f2f058ae692823b2472ed212c0d`. Un seul fichier du logiciel change : `change_dossier.py`. Aucun fichier, registre, droit ni dépendance n'est ajouté. L'enregistrement d'erreur existant gagne un champ, `occurrence`, que les versions antérieures ignorent.
- 203 essais ajoutés dans `tests/test_change_dossier_trust.py`. Sur le code du dix-huitième candidat, 109 échouent : 105 sur le comportement, 4 seulement sur le texte d'un message, aucun sur un nom interne. 94 témoins réussissent déjà. Tous passent ici.
- Certains essais placent une action à un instant précis : c'est reproductible, mais ce n'est pas de la vraie concurrence. Un essai de la suite emploie un vrai second processus. Hors du dépôt, 40 suites à cinq processus simultanés n'ont rien perdu.
- **Anciens états.** Les 36 états écrits par le vrai code de six versions antérieures, dont la dix-huitième, sont lus et réparés. Ce script n'est pas dans le dépôt.
- Essais du dossier de changement joués aussi avec un compte ordinaire : 1 004 réussis, aucun échec.
- Suite complète, Python 3.12 et 3.13 : 6 868 essais réussis, 23 ignorés, aucun échec.
- 267 cas publics : résultats identiques au dix-huitième candidat, cas par cas.
- 1 710 scripts valides comparés au vrai Bash : aucune fuite.
- Sept parcours OpenClaw, modèles et services simulés : 59 verdicts sur 59 `PASS`.
- 80 suites d'opérations tirées au hasard et 24 parcours comparés entre dossier plein et dossier libre : aucun écart. Ces scripts ne sont pas dans le dépôt.
- Mesures : [`preuves/G11_6_MESURES_CANDIDAT_19.json`](preuves/G11_6_MESURES_CANDIDAT_19.json).

### Deux essais antérieurs modifiés

Aucun n'est supprimé.

- `test_change_dossier_rows.py` : les témoins `INCONNU` et `CONNU`, qu'aucune version n'a écrits, sont remplacés par de vrais mots du logiciel. Aucune vérification ne change.
- `test_change_dossier_state.py` : un essai exigeait que l'erreur suivante prenne la place de la livraison, et qu'une erreur répétée reste inchangée. C'était exactement CA-611-37 et CA-611-38. Il vérifie toujours que la partie illisible est conservée à l'identique.

### Limites

- Avec une erreur illisible, une seule place reste pour les causes indépendantes ; les suivantes la partagent. Le projet demande alors une sauvegarde cohérente, comme avant.
- Une erreur dont le logiciel ne sait pas vérifier la cause reste affichée, même résolue.
- Si une livraison en attente est remplacée sur le disque par une autre, refusée puis réparée, l'analyse en attente lit les fichiers du disque mais porte l'empreinte de la première. La reprise enregistre ensuite la bonne livraison dans le même passage. L'historique garde donc une ligne mal nommée, sans perte. Comportement ancien, non modifié. *Ajout du vingtième candidat : ChatGPT a montré que ce n'était pas une simple limite mais un défaut bloquant, CA-611-40. Il est corrigé en partie 27.*
- Un projet livré qui suit deux dépôts refuse l'analyse de sa livraison et reste bloqué, comme avant.
- Un import remplace l'état du projet, donc aussi son erreur, comme avant.
- Une date future reste acceptée : l'horloge de la machine ne décide de rien.
- Une valeur juste et cohérente, écrite à la main, reste crue. Réserve acceptée par Mathias.
- Les réserves acceptées et les autres limites des parties 20 à 25 restent valables.

Troisième jeu réservé : `NOT_RUN`. Réception physique : `NOT_RUN`. La V1 n'est pas clôturée.

## 27. Vingtième candidat : CA-611-40

ChatGPT a contre-audité le dix-neuvième candidat (`d761282a`, code `03859479`) : CA-611-35 à CA-611-39 sont confirmés corrigés, mais `NO_GO` pour un défaut plus ancien.

**Règle tenue maintenant :** une empreinte ne désigne que le contenu qu'elle identifie.

### CA-611-40 (P1, bloquant) : une livraison analysée sous le nom d'une autre

Reproduit sur `03859479` avant toute correction :

- **Première variante.** La livraison A (`VERSION` 18) attend son analyse. B (`VERSION` 19) la remplace sur le disque. La reprise répondait `ANALYSED`, sans erreur : empreinte de A, copie contenant 19.
- **Seconde variante.** A attend, B est refusée puis réparée. La reprise analysait B sous le nom de A, puis enregistrait B. L'historique gardait une fausse analyse de A.

**Cause.** L'attente garde l'identité de A, mais le traitement relisait le disque sans la comparer. Rien ne reliait ce qui avait été préparé à ce qui était lu.

La même séparation existait à trois autres endroits, chacun reproduit :

- **Le commit.** Un commit connu pendant l'attente servait de base à l'analyse, qui annonçait pourtant le commit d'avant.
- **Les octets.** Chaque fichier était lu pour être vérifié, puis relu pour être copié. Changé entre les deux, il entrait dans la copie sans contrôle.
- **Les fichiers sans place connue dans le dépôt.** Si eux seuls changeaient, la nouvelle livraison était prise pour la précédente. Le fichier changé n'était pas signalé, et l'ancienne décision restait valable.

### La correction

Un seul fichier du logiciel change, `change_dossier.py`.

- L'empreinte du manifeste est comparée à celle qui a été préparée, avant toute écriture. Si elle diffère, l'analyse est refusée avec un message clair, et A reste en attente.
- L'analyse part du commit noté à la préparation.
- Chaque fichier est lu une seule fois : les octets vérifiés sont ceux qui sont copiés. La copie conservée est ensuite comparée au contenu analysé.
- Une autre livraison n'est plus jamais confondue avec la précédente.
- Si B a été refusée **après** la préparation de A, la reprise prépare d'abord ce qui est sur le disque, avec le mécanisme existant. B réparée est analysée sous son propre nom ; A n'est jamais enregistrée.

**Si B a seulement été posée sur le disque**, rien ne dit qu'elle a été validée. L'état `COMPLETE` du projet ne suffit pas : il a été donné pour A. L'analyse est refusée et la clôture aussi. Pour en sortir, remettre les fichiers de A, ou rouvrir le projet par une révision approuvée et valider B.

### Solutions écartées

- Prendre B automatiquement parce que le projet est `COMPLETE` : ce serait une approbation implicite.
- Enregistrer sous l'empreinte de B ce qui avait été préparé pour A : même problème.
- Garder une copie de chaque livraison dès sa préparation, ou un registre des approbations : un état de plus à maintenir, pour un cas que la comparaison suffit à refuser.
- Comparer des dates : l'horloge ne prouve rien.

### Les preuves

- Code figé : `3cf29138db4188e2a5cb951625e6ed514a075423`. Aucun fichier de données, champ, registre, droit ni dépendance n'est ajouté.
- 107 essais ajoutés dans `tests/test_change_dossier_delivery.py`. Sur le dix-neuvième candidat, 64 échouent, tous sur le comportement ; 43 témoins réussissent déjà. Tous passent ici. **Aucun essai antérieur n'est modifié.**
- Après chaque parcours, ces essais relisent le disque et recalculent l'empreinte à partir de la copie conservée. Elle doit être celle que porte l'analyse.
- Chacune des huit parties de la correction a été retirée seule : à chaque fois, au moins un essai échoue.
- **Concurrence.** La plupart des essais placent une action à un instant précis : c'est reproductible, mais simulé. Un essai de la suite emploie deux vrais processus et le vrai verrou : l'un livre 25 fois pendant que l'autre reprend. Hors du dépôt, 40 suites à cinq vrais processus n'ont rien perdu.
- **Anciens états.** 42 états écrits par le vrai code de sept versions antérieures sont lus et réparés. Une livraison en attente, écrite par chacune de ces versions puis remplacée, est refusée ; remise en place, elle est analysée sous son nom. Ces scripts ne sont pas dans le dépôt.
- Essais du dossier de changement joués aussi avec un compte ordinaire : 1 111 réussis, aucun échec.
- Suite complète, Python 3.12 et 3.13 : 6 975 essais réussis, 23 ignorés, aucun échec.
- 267 cas publics : résultats identiques au dix-neuvième candidat, cas par cas.
- 1 593 scripts valides comparés au vrai Bash : aucune fuite.
- Sept parcours OpenClaw, modèles et services simulés : 59 verdicts sur 59 `PASS`.
- 80 suites d'opérations tirées au hasard et 24 parcours comparés entre dossier plein et dossier libre : aucun écart. Ces scripts ne sont pas dans le dépôt.
- Mesures : [`preuves/G11_6_MESURES_CANDIDAT_20.json`](preuves/G11_6_MESURES_CANDIDAT_20.json).

### Limites

- Une analyse mal nommée déjà écrite par une version antérieure n'est ni détectée ni corrigée : sa propre empreinte de contenu est cohérente. En cas de doute, refaire l'analyse après une nouvelle livraison validée.
- Après un refus visible, la reprise prépare la livraison présente sur le disque à ce moment-là, même si ce n'est plus exactement celle qui avait été refusée. Elle porte toujours son propre nom. Règle ancienne, non modifiée. *Ajout du vingt et unième candidat : ChatGPT a montré que ce n'était pas une simple limite mais un défaut bloquant, CA-611-41. Il est corrigé en partie 28.*
- Si l'erreur de livraison est cachée derrière une erreur devenue illisible, rien ne dit plus ce qui a été refusé : A reste en attente et il faut valider B de nouveau.
- Un fichier posé dans `deliverables/` sans être nommé par le manifeste n'appartient pas à la livraison : il n'est ni analysé ni signalé par cette analyse.
- Les autres limites des parties 20 à 26 restent valables, ainsi que les réserves acceptées par Mathias.

Troisième jeu réservé : `NOT_RUN`. Réception physique : `NOT_RUN`. La V1 n'est pas clôturée.

## 28. Vingt et unième candidat : CA-611-41

ChatGPT a contre-audité le vingtième candidat (`7844a288`, code `3cf29138`) : CA-611-40 est confirmé corrigé, mais `NO_GO` pour un défaut plus ancien.

**Décision de Mathias :** une empreinte correcte prouve l'identité d'un contenu, pas sa validation humaine.

### CA-611-41 (P2, bloquant) : un refus servait d'autorisation

Reproduit sur `3cf29138` avant toute correction, avec `/changement reprendre` puis `/changement analyser` :

1. la livraison A (`VERSION` 18) est préparée ;
2. B (19) est refusée, car son manifeste est faux ;
3. C (20) est posée sur le disque, avec un manifeste juste, sans aucune validation ;
4. la reprise analyse C, efface le refus et prend C pour référence. Le dossier s'appelle « Livraison validée » et peut être clos.

**Cause.** L'erreur de B disait seulement « une livraison est à refaire ». La reprise préparait alors ce qui se trouvait sur le disque, avec la même fonction que l'approbation finale.

### La correction

Un seul fichier du logiciel change, `change_dossier.py`. L'approbation finale d'une personne ne change pas. Une **reprise**, elle, n'accepte plus que trois livraisons :

- celle qui attend déjà son analyse ;
- la dernière analysée ;
- celle dont les fichiers sont exactement ceux scellés par les **deux rapports d'audit** d'un projet livré.

Cette troisième preuve existait déjà. Chaque audit note l'empreinte de tous les livrables. L'approbation finale exige que les deux audits soient réussis et à jour. Ensuite, le logiciel ne peut plus les réécrire sans une révision approuvée, qui les archive.

Dans les autres cas, rien n'est analysé. Le refus reste affiché avec sa raison, la clôture est refusée, et la livraison qui attendait attend toujours.

| Ce qui est sur le disque | Ce que fait la reprise |
| --- | --- |
| B réparée, scellée par les deux audits | Elle est analysée, sans nouvelle approbation |
| B réparée, sans cette preuve | Elle est refusée : une nouvelle validation est nécessaire |
| C, jamais validée | Elle est refusée |
| Les fichiers de A remis en place | A est analysée sous son nom, le refus part |
| C après une révision approuvée et une vraie validation | C est analysée sous son nom |

### Solutions écartées

- Noter l'empreinte de B dans l'erreur : un champ de plus, inutile quand le manifeste est illisible, et un refus n'est pas une approbation.
- Croire l'état `COMPLETE`, une date ou un ordre supposé : rien de cela ne parle de ces fichiers.
- Refaire tout l'audit à la reprise : un changement sans rapport dans `work/` bloquerait une livraison approuvée.
- Toujours redemander une validation : inutile quand la preuve existe déjà.

### Les preuves

- Code figé : `71eabcb840e74e0322cf8d7110948b649198e096`. Aucun fichier de données, champ, registre, droit ni dépendance n'est ajouté.
- 146 essais ajoutés dans `tests/test_change_dossier_approval.py`. Sur le vingtième candidat, 117 échouent : 114 sur le comportement, 3 parce qu'ils visent un nom interne nouveau. 29 témoins réussissent déjà. Tous passent ici.
- Deux essais suivent le vrai parcours : audits, approbation finale, puis révision approuvée et nouvelle validation. Seules les réponses des modèles sont simulées.
- La correction a été retirée partie par partie, de 13 façons : à chaque fois, au moins un essai échoue.
- **Quatre endroits d'anciens essais sont adaptés** (liste plus bas). Aucune de leurs vérifications ne change.
- **Concurrence.** Dans 40 suites, trois vrais processus reprennent pendant qu'un quatrième échange les fichiers : aucune livraison non approuvée n'a été analysée. 40 autres suites à cinq processus n'ont rien perdu. Ces scripts ne sont pas dans le dépôt. Les essais qui placent une action à un instant précis sont reproductibles, mais simulés.
- **Anciens états.** 48 états écrits par le vrai code de huit versions antérieures sont lus et réparés. 16 autres contiennent une livraison refusée : une autre livraison n'y est jamais reprise, la bonne l'est si sa preuve existe.
- Essais du dossier de changement joués aussi avec un compte ordinaire : 1 257 réussis, aucun échec.
- Suite complète, Python 3.12 et 3.13 : 7 121 essais réussis, 23 ignorés, aucun échec.
- 267 cas publics : résultats identiques au vingtième candidat, cas par cas.
- 1 596 scripts valides comparés au vrai Bash : aucune fuite.
- Sept parcours OpenClaw, modèles et services simulés : 59 verdicts sur 59 `PASS`.
- 80 suites d'opérations tirées au hasard et 24 parcours comparés entre dossier plein et dossier libre : aucun écart. Ces scripts ne sont pas dans le dépôt.
- Mesures : [`preuves/G11_6_MESURES_CANDIDAT_21.json`](preuves/G11_6_MESURES_CANDIDAT_21.json).

### Les anciens essais adaptés

Leurs projets synthétiques étaient marqués « livrés » sans les rapports d'audit qu'une vraie livraison laisse. Ils demandaient donc la reprise automatique d'une livraison que rien ne montrait approuvée : c'est le comportement contesté. Ils déposent maintenant ces deux rapports, pour B seulement :

- `second_delivery` dans `test_change_dossier_trust.py` ;
- `second_delivery_on` dans `test_change_dossier_delivery.py` ;
- `test_a_refused_delivery_is_still_done_again_after_another_error` ;
- `test_missing_manifest_is_visible_and_retried_by_reprise`.

Les nouveaux essais jouent les mêmes situations sans la preuve et exigent le refus.

### Limites

- Les rapports d'audit prouvent une concordance, pas une signature : une falsification coordonnée à la main n'est pas détectée. Réserve déjà acceptée.
- Une livraison non validée, déjà analysée par une version antérieure, compte comme « la dernière analysée ». Rien ne permet de la reconnaître.
- Remettre les fichiers de A après une approbation de B refusée fait analyser A, sous son propre nom.
- Tant qu'une livraison refusée n'est pas réglée, elle retarde aussi l'analyse d'un nouveau commit du même dépôt, comme avant.
- Les autres limites des parties 20 à 27 restent valables, ainsi que les réserves acceptées par Mathias.

Troisième jeu réservé : `NOT_RUN`. Réception physique : `NOT_RUN`. La V1 n'est pas clôturée.

## 29. Après la fusion : troisième jeu réservé et contradictions sans preuve

### Le troisième jeu réservé : `FAIL`

ChatGPT l'a joué sur trois versions : 37 cas sur 37, sans erreur. Claude n'a reçu que les totaux ci-dessous, aucun cas ni aucune réponse.

| Mesure de ChatGPT | Référence historique | Quatrième candidat | Vingt et unième candidat |
| --- | --- | --- | --- |
| Rappel total | 19 / 65 (29,23 %) | 22 / 65 (33,85 %) | 27 / 65 (41,54 %) |
| Rappel implicite | 10 / 56 (17,86 %) | 13 / 56 (23,21 %) | 18 / 56 (32,14 %) |
| Précision | 20 / 24 (83,33 %) | 23 / 28 (82,14 %) | 28 / 38 (73,68 %) |
| Relations déclarées | 4 / 4 | 4 / 4 | 4 / 4 |
| Contradictions déterministes | 5 / 5 | 5 / 5 | 5 / 5 |
| Contradictions affirmées à tort | 1 | 1 | **1** |

Sur le vingt et unième candidat : aucun document ignoré en silence, aucune conséquence perdue, 0,7838 page à consulter en moyenne, aucun plafond dépassé.

- **Verdict : `FAIL`, cinq critères bloquants sur six.** Le critère manqué : aucune contradiction affirmée à tort. C'est la même erreur dans les trois versions : un défaut ancien, pas une régression.
- **Deux objectifs non bloquants sont manqués :** le rappel implicite reste sous 50 %, et la précision baisse de 9,65 points, soit plus que les 5 points prévus.
- **Réserve de méthode :** la mesure a été faite sous Windows, avec Python 3.13.13 et un adaptateur externe. L'exécution sous Linux natif est `NOT_RUN`.

### G11-6-FINAL-01 (P1) : des contradictions affirmées sans preuve

Claude ne connaît pas le cas en cause. Il a donc cherché les façons de se tromper avec des projets inventés, sur le code de départ. **Rien ne prouve que le cas réservé soit l'un d'eux.** Seul un nouveau jeu réservé peut le dire.

Le moteur affirme une contradiction à quatre endroits. Chacun supposait quelque chose sans le vérifier :

| Motif | Ce qui est demandé | Supposé à tort avant |
| --- | --- | --- |
| `BROKEN_REFERENCE` | Un fichier retiré, encore cité | Toute mention demande le fichier ; tout ce qui manque à la copie est supprimé |
| `BROKEN_ANCHOR` | Un titre retiré, encore visé par un lien | Seuls les titres Markdown et `<a name>` sont des ancres |
| `BROKEN_LINK` | Un lien neuf vers rien | Tout texte qui a la forme d'un lien en est un ; tout ce qui manque à la copie n'existe pas |
| `VERSION_DRIFT` | Deux versions différentes selon une règle | Deux écritures différentes sont deux versions |

Exemples affirmés à tort avant la correction :

- « Ce script n'existe plus », ou la commande qui crée le fichier ;
- « Les scripts sont expliqués ici », quand le dossier `scripts` a disparu ;
- `[Retour](..)`, un lien juste vers la racine du projet ;
- un lien montré en exemple dans un bloc de code ;
- une ancre `<a id="…">` ou un titre HTML ;
- `v3.3.0` face à `3.3.0`, `3.3` face à `3.3.1` ;
- un fichier laissé hors de la copie importée.

### La correction

Deux fichiers changent : `document_impact.py` et `github_document_links.py`. Le rapprochement par sujet (`SAME_NOTIONS`), son vocabulaire, les seuils, les plafonds et le budget du résumé ne changent pas.

| Situation | Niveau |
| --- | --- |
| Vrai lien vers un fichier ou un dossier disparu, ancre perdue, versions incompatibles | **Contradiction démontrée** |
| Texte ou commande qui nomme un fichier disparu, sans lien | Citation constatée, à relire maintenant |
| Fichier hors de la copie, illisible, ou dont le nom est privé | Non vérifié |
| Versions peut-être identiques | Relecture demandée par la règle |

- **Un lien se juge seul : sa cible existe ou non.** Une phrase, elle, peut demander d'employer le fichier, de le créer ou de l'oublier. C'est au lecteur de trancher.
- La page reste en tête de la liste « à relire maintenant », juste après les contradictions et les règles, sans prendre la place d'un autre indice. Seule exception : un mot ordinaire égal au nom d'un dossier disparu passe dans la seconde liste.
- Aucune liste d'exceptions ne vise un exemple précis.
- **À valider par Mathias :** le contrat d'architecture disait « les citations d'un fichier supprimé deviennent des contradictions démontrées ». C'est maintenant vrai pour les liens seulement.

### Les preuves

- Code figé : `4f8f1045ceb94014c392b642854ea96c8223d737`.
- 95 essais ajoutés dans `tests/test_document_contradictions.py`. Sur le code de départ, 64 échouent et 31 réussissent déjà. Aucun ancien essai n'est modifié.
- La correction a été retirée partie par partie, de 37 façons : à chaque fois, au moins un essai échoue.
- **267 cas publics :** mêmes pages proposées que le vingt et unième candidat, aucune perdue, aucune ajoutée. Le rappel et la précision ne changent donc pas.
- Deux cas diffèrent. G11-SYN-010 : `docs/sauvegarde.md`, qui cite un script déplacé, passe de « démontrée » à « à relire maintenant ». Sur un vrai commit d'OpsDesk, l'ordre des pages change.
- Dans le jeu connu, les contradictions affirmées passent donc de 10 à 9, toutes justes. Les 10 pages attendues sont toujours trouvées.
- Face au quatrième candidat : aucune page perdue, 181 de plus. Face à la référence historique : 42 pages ne sont plus proposées, dont 3 attendues, et 329 le sont en plus, dont 136 attendues. C'est exactement le résultat du vingt et unième candidat.
- Suite complète : 7 216 essais réussis avec Python 3.12, 7 216 avec Python 3.13, aucun échec.
- Essais du dossier de changement joués aussi avec un compte ordinaire : 1 257 réussis, aucun échec.
- 1 637 scripts valides comparés au vrai Bash : aucune fuite.
- Sept parcours OpenClaw, modèles et services simulés : 59 verdicts sur 59 `PASS`.
- Opérations tirées au hasard, parcours comparés et accès simultanés au dossier de changement : mêmes séries que pour le vingt et unième candidat, aucun échec. Ces scripts ne sont pas dans le dépôt.
- Durée et mémoire, sur douze vrais commits de ce dépôt : 18,3 s contre 18,2 s avant, 94 Mio dans les deux cas.
- Mesures : [`preuves/G11_6_MESURES_CONTRADICTIONS.json`](preuves/G11_6_MESURES_CONTRADICTIONS.json).

### Limites

- **La précision ne s'améliore pas sur les jeux publics.** La correction change ce qui est affirmé, pas ce qui est proposé. Les deux objectifs non bloquants restent manqués ; Mathias décidera après la prochaine mesure.
- Une commande qui lance un fichier supprimé est souvent une vraie erreur. Elle reste en tête de liste, mais n'est plus dite « démontrée ».
- Un lien par référence, `[texte][r]`, n'est vu que si sa définition écrit le chemin complet du fichier disparu. Limite ancienne.
- Un lien juste pour un générateur de site mais cassé sur GitHub peut encore être affirmé cassé, sauf dans les formes reconnues.
- Un fichier devenu absent parce qu'il est produit à la compilation reste un lien cassé pour le dépôt.

Nouveau jeu réservé : `NOT_RUN`. Exécution indépendante sous Linux natif : `NOT_RUN`. Réception physique : `NOT_RUN`. La V1 n'est pas clôturée.

## 30. Contre-audit de la correction : CA-616-01 à CA-616-03

### Le contre-audit de ChatGPT : `NO_GO`

ChatGPT a contre-audité `35e6d3b59c826e363488ec22f65eb965ac32be0f`. Ses résultats, et non ceux de Claude :

- **Confirmé :** la différence entre mention et lien, les références historiques, les identifiants HTML et la relecture des versions incertaines.
- Aucune page perdue sur 128 cas publics rejoués. Sur les 39 cas inventés : rappel 89 / 103 inchangé, contradictions affirmées de 10 à 9, aucune fausse, précision 89,72 %.
- Sous Windows, essais ajoutés par la correction : 94 réussis, et un bloqué par le droit de créer des liens symboliques. Campagne plus large : 589 réussis, 29 échecs dus aux limites de Windows et de Bash, un ignoré. **Cela ne remplace pas une qualification sous Linux.**
- **Trois défauts bloquants**, ci-dessous. Deux sont plus anciens que la correction ; le troisième vient d'elle.

### Les trois défauts

Une même idée les relie : une information incomplète était prise pour une preuve.

| Défaut | Ce qui arrivait | Cause | Maintenant |
| --- | --- | --- | --- |
| **CA-616-01** (P1, ancien) | Un dossier vide était dit inexistant | Un dossier n'était connu que par ses fichiers | L'état retient aussi les dossiers, même vides |
| **CA-616-02** (P1, ancien) | Un fichier exclu, au chemin de plus de 240 caractères, était dit absent | L'import coupe le nom ; le moteur lisait ce nom comme un chemin complet | Un nom coupé est lu comme un début de chemin |
| **CA-616-03** (P1, régression de la partie 29) | `{#nom}` dans un commentaire ou un exemple cachait une vraie ancre perdue | Le texte entier était cherché, sans regarder où il se trouvait | L'ancre ne compte que là où un générateur de site la lit |

Pourquoi les anciens essais ne voyaient rien : aucun n'avait de dossier vide, aucun ne passait par l'import avec un long chemin, et l'essai sur `{#nom}` ne le plaçait que dans un titre.

### Défauts voisins, reproduits puis corrigés

- Un dossier devenu illisible : ses fichiers étaient dits supprimés.
- Un projet entièrement illisible était analysé comme un projet vide ; il est maintenant refusé, avec un message.
- Un sous-module Git, jamais copié, était oublié sans être annoncé par l'import.
- Un dossier qui ne contient qu'un fichier privé était dit inexistant.
- Deux longs noms identiques une fois coupés faisaient croire qu'une liste pleine était complète.
- Une page déplacée, dont le lien vers un dossier ne mène plus à rien, n'était pas signalée.
- Un fichier privé rendait tout incertain, même quand il ne cachait rien.
- Dans un dossier de changement, une partie de ce que l'import savait se perdait.
- L'écriture `{id="nom"}` n'était pas reconnue comme une ancre de générateur.

Examiné sans rien trouver à corriger : `VERSION_DRIFT`. Sa règle ne change pas.

### La correction

| Fichier | Pourquoi il change |
| --- | --- |
| `document_states.py` | Retenir les dossiers, dans une copie et dans un commit Git |
| `document_impact.py` | Employer cette information avant d'affirmer une absence |
| `github_document_links.py` | Reconnaître une ancre de générateur avec l'analyseur Markdown existant |
| `source_connectors.py` | Dire ce que l'import n'a pas copié, sans révéler de nom privé |
| `change_dossier.py` | Une seule fonction : lire ces informations comme le moteur. La persistance ne change pas |

- **Confidentialité :** l'import ajoute un seul nombre, `unnamed_folders`. Il compte les dossiers qui ne contiennent que des fichiers privés, sans les nommer. Les noms restent coupés à 240 caractères.
- Les anciennes copies restent lisibles.
- `SAME_NOTIONS`, le vocabulaire, les seuils, les plafonds, le budget du résumé et la règle des versions ne changent pas.

### Les preuves

Mesures de Claude, développeur du moteur : elles ne sont pas indépendantes.

- Code figé : `54a20c074e26260fd73884bb1cc335d9856a430c`.
- 123 essais ajoutés dans `tests/test_document_evidence.py`. Sur `35e6d3b5`, 63 échouent et 60 réussissent déjà : ce sont les témoins. Sur les 63, trois échouent seulement parce que le nouveau champ ou la nouvelle fonction n'existait pas.
- Un premier gel, `a1be7abc7aa42588c641f2bd79e61e8d580796e9`, a été abandonné : CodeQL y signalait trois accès au disque réécrits. La correction laisse maintenant ces accès comme dans `main`. Les mesures longues ont été refaites sur le code figé ci-dessus.
- CA-616-02 est aussi reproduit en passant par le véritable import, avec un GitHub simulé.
- Les 95 essais de la partie 29 passent, sans modification.
- La correction a été abîmée de 53 façons : toujours détectée. Neuf ne l'étaient pas au premier passage ; des essais ont été ajoutés.
- 67 502 projets tirés au hasard, comparés au disque : aucune contradiction affirmée à tort. Sur une copie complète, aucune vraie n'est oubliée. Ce script n'est pas dans le dépôt.
- **267 cas publics :** résultats identiques au premier candidat de cette correction, un par un. Rien n'est perdu, rien n'est ajouté. Le rappel et la précision ne changent donc pas.
- Face au vingt et unième candidat, au quatrième et à la référence historique : mêmes écarts que dans la partie 29.
- Suite complète : 7 336 essais réussis avec Python 3.12, 7 336 avec Python 3.13, 26 ignorés, aucun échec.
- Avec un compte ordinaire, essais du dossier de changement et nouveaux essais : 1 380 réussis. Les trois essais de dossier interdit, ignorés pour l'administrateur, y sont joués.
- 1 637 scripts valides comparés au vrai Bash : aucune fuite.
- Sept parcours OpenClaw avec la livraison approuvée, modèles et services simulés : 59 verdicts sur 59 `PASS`.
- Dossier de changement : opérations au hasard, parcours comparés et accès simultanés rejoués, aucun échec.

Durée et mémoire, avant puis après, au mieux de trois passages alternés :

| Projet inventé | Avant | Après |
| --- | --- | --- |
| 3 000 dossiers | 0,47 s, 6,0 Mo | 0,65 s, 6,8 Mo |
| 9 000 dossiers, dont 90 % vides | 0,56 s, 4,5 Mo | 1,11 s, 6,0 Mo |
| 1 000 exclusions | 0,47 s, 6,7 Mo | 0,67 s, 7,1 Mo |
| 1 000 exclusions aux longs chemins | 0,48 s, 6,3 Mo | 0,71 s, 7,2 Mo |
| Une page de 4 000 ancres, avec commentaires et code | 0,40 s, 29,5 Mo | 0,46 s, 29,8 Mo |

Retenir la liste des dossiers coûte donc du temps : environ une demi-seconde pour 9 000 dossiers. Sur douze vrais commits de ce dépôt : de 16,0 à 16,6 s avant, de 16,9 à 18,5 s après, pour 94 puis 95 Mio. Ces écarts varient d'un passage à l'autre.

Mesures : [`preuves/G11_6_MESURES_CA_616.json`](preuves/G11_6_MESURES_CA_616.json).

### Limites

- Un fichier vraiment absent, dont le chemin commence par les 240 caractères d'un fichier exclu, reste « non vérifié ».
- Une ancienne copie qui contient un fichier privé sans nom rend l'absence d'un dossier incertaine, jusqu'au prochain import.
- Un changement dont le chemin dépasse 240 caractères fait refuser l'analyse, avec un message. Limite ancienne.
- Git et GitHub ne gardent pas les dossiers vides : un dossier vide n'est connu que dans une copie locale.
- L'écriture `(nom)=` de MyST n'est pas reconnue comme une ancre.
- Les limites de la partie 29 restent vraies, dont les deux objectifs non bloquants manqués.
- Le cas du troisième jeu réservé reste inconnu de Claude : rien ne prouve qu'il soit corrigé.

Troisième jeu réservé : toujours `FAIL`. Quatrième jeu réservé, scénario 73 pour cette version, exécution indépendante sous Linux natif et réception physique : `NOT_RUN`. La V1 n'est pas clôturée.

## Refaire les mesures

```bash
PYTHONPATH=src .venv/bin/python scripts/validation/g11_reels.py PET
```

```bash
PYTHONPATH=src .venv/bin/python scripts/validation/g11_reels.py CLF . --partie annotes --partie controle
```

```bash
PYTHONPATH=src .venv/bin/python scripts/validation/g11_reels.py VAR --partie reglage --partie controle
```

Pour OpsDesk, remplacer `CLF .` par `OPS` et le chemin d'une copie locale.

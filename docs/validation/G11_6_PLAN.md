# G11-6 — Dernière amélioration du repérage : plan d'essai

[← Résultats G11-1B](G11_1B_RESULTATS.md) · [Résultats G11-5A](G11_5A_RESULTATS.md) · [Matrice G11](G11_MATRICE_QUALIFICATION.md)

Écrit et publié **avant** de modifier le moteur. L'historique Git en donne la preuve.

## Pourquoi ce lot

Le scénario 73 est `PASS` : ChatGPT a joué le premier jeu réservé sur `270cad1148647a9bea449c80ef36a0dd71db8e71`. Les six critères bloquants sont tenus. Le rappel implicite atteint 30,77 %, sous l'objectif non bloquant de 50 %. **Ce verdict ne change pas.**

Le 29 décembre 2026, Mathias décide un **dernier** lot d'amélioration avant la consolidation. Ce n'est pas le début d'une série. Si rien de convaincant n'en sort, le moteur actuel est gardé.

## Moteur de départ

| Fichier | SHA-256 |
| --- | --- |
| `document_impact.py` | `93680ca08a9f8946e6af767f714eb45ff02633791162923a1ebd0e5876e6b1a8` |
| `document_signals.py` | `95b9a4b0d7d22b8c8390d7438d1c3a9807e2cb73f636dadf1f80763017e7acf2` |
| `document_states.py` | `bc2239c01306adad0e5f2ade6c876750fab067fab47cfe57a0aa81ce87a7703b` |

Le jeu connu de 54 cas a été rejoué : résultat **identique** à la mesure publiée.

## Les jeux et leur usage

| Jeu | Contenu | Usage |
| --- | --- | --- |
| Connu | 54 cas, dont 15 d'OpsDesk | Réglage et non-régression |
| Petit projet | 18 changements inventés, dont 6 sans conséquence | Réglage, ajouté le même jour, avant sa mesure |
| Auteurs, réglage | OpsDesk 14 commits, ClawFedora 40 | Réglage |
| Auteurs, contrôle | OpsDesk 14 commits, ClawFedora 40, **autres** que ceux du réglage | Mesuré une fois le candidat choisi |
| Annotés | 8 commits d'OpsDesk, 8 de ClawFedora | Mesuré une fois le candidat choisi |

**Auteurs** : le moteur voit la partie technique d'un vrai commit. Désigne-t-il les documents que l'auteur a changés en même temps ? Aucun jugement humain n'intervient. L'essai est sévère : un auteur change aussi des pages sans rapport, et en oublie d'autres.

**Annotés** : Claude a lu chaque commit et noté les documents qui deviennent faux ou incomplets, dans [`annotations.json`](../../tests/fixtures/g11-6/annotations.json). **Claude est aussi le développeur : ce jeu n'est pas indépendant**, et ChatGPT doit le relire. Le premier cas compte 29 documents à lui seul : les résultats sont donnés avec et sans lui.

**Petit projet** : [`petits.json`](../../tests/fixtures/g11-6/petits.json) porte surtout sur des **ajouts**, que les autres jeux de réglage montrent mal. Claude l'a inventé et annoté : il sert à régler, jamais à prouver.

Règle de tirage, dans [`g11_reels.py`](../../scripts/validation/g11_reels.py) :

1. Commits sans fusion, dans l'ordre de l'historique, avec au moins un fichier technique et 60 fichiers au plus.
2. Les 15 commits déjà connus sont exclus.
3. Annotés : quatre commits où un document a changé, quatre sans, à intervalle régulier.
4. Auteurs : dans le reste, un commit sur deux pour le réglage, l'autre pour le contrôle, à intervalle régulier, 40 au plus.

Aucun commit n'est écarté parce que le résultat déplaît. Les deux dépôts sont seulement lus.

Le second jeu réservé, SHA-256 `4aa40ea7060f7983da8c4f060b6a7016be6e452804103ba2411f1193fe20374f`, reste chez ChatGPT. Claude ne l'a pas vu. Le premier jeu n'est pas utilisé.

## Ce que la lecture du code fait supposer

| N° | Défaut supposé | Amélioration à essayer |
| --- | --- | --- |
| H1 | Les réglages ont des noms anglais (`backup`, `retention`), les pages sont en français | Petit lexique technique anglais-français |
| H2 | Un **ajout** seul ne laisse presque aucune trace : le moteur cherche surtout ce qui a été retiré | Chercher aussi ce que les lignes ajoutées concernent |
| H3 | Un fichier **nouveau** n'est pas étudié | Pages qui citent ses voisins de dossier |
| H4 | Un contrôle qui nomme un document est traité comme un test sans effet (OPS-008) | Un fichier technique qui nomme un document le désigne |
| H5 | Plusieurs indices moyens valent autant qu'un seul | Meilleur classement |
| H6 | L'historique ne regarde que des paires exactes de fichiers | Voisins de dossier, si le gain est net |
| H7 | Des valeurs retirées d'un exemple ou d'un test font du bruit | Écarter ces sources |

Chaque piste est mesurée **seule**, puis ajoutée seulement si elle gagne plus qu'elle ne coûte. Un modèle local n'est pas essayé dans ce lot : le moteur doit rester reproductible.

## Quand le candidat est accepté

| Critère | Seuil |
| --- | --- |
| Six critères bloquants de la [matrice](G11_MATRICE_QUALIFICATION.md#critères-dacceptation) | Inchangés, tous tenus sur le jeu connu |
| Jeu connu | Aucune conséquence perdue ; précision en baisse de cinq points au plus |
| Commits réels d'OpsDesk, 15 cas connus | Rappel en hausse, 50 % visés |
| Auteurs, contrôle, et annotés | Rappel en hausse ; précision en baisse de cinq points au plus |
| Durée et mémoire | Du même ordre qu'avant, mesurées |

Un seuil manqué est écrit tel quel. Le candidat ne sera qualifié que par ChatGPT, avec le second jeu réservé : rappel implicite d'au moins 50 % visé, en hausse sur le moteur actuel, précision d'au moins 50 %, en baisse de cinq points au plus.

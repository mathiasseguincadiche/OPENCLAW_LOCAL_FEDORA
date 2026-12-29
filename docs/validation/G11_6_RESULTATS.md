# G11-6 — Repérage des conséquences implicites : résultats

[← Plan d'essai](G11_6_PLAN.md) · [Résultats G11-1B](G11_1B_RESULTATS.md) · [Résultats G11-5A](G11_5A_RESULTATS.md) · [Matrice G11](G11_MATRICE_QUALIFICATION.md)

**Verdict proposé :** `CANDIDATE_IMPACT_ENGINE_READY_FOR_INDEPENDENT_QUALIFICATION`. Cela veut dire « prêt à être jugé », pas « jugé ». Toutes les mesures ci-dessous viennent du développeur. Un seuil est manqué de peu (partie 3).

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

- **Seuil manqué.** Sur les commits d'auteurs d'OpsDesk, la précision perd 5,4 points ; le plan en permettait cinq. Cinq pages justes de plus coûtent treize pages de trop, sur quatorze commits. Le moteur n'a pas été retouché après cette lecture : ce serait régler sur le contrôle. **Mathias décide.**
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

- Deux fichiers, 136 lignes de plus environ. Aucune dépendance, aucun service, aucun appel réseau ou modèle.
- Trois motifs nouveaux : `SAME_THEME`, `NAMED_BY_SOURCE`, `LISTS_SETTINGS`. Le format du rapport, des dossiers et des missions ne change pas.
- Un indice reste un indice : aucun de ces motifs n'affirme une contradiction, et la limite de lecture demeure.
- Le texte d'une page sert à la trouver, jamais à donner un ordre à un agent.
- **Retour arrière :** reprendre les deux fichiers de `270cad1148647a9bea449c80ef36a0dd71db8e71`.

| Fichier | SHA-256 du candidat |
| --- | --- |
| `document_impact.py` | `a6c3b86be63950f67623d84b495178f07478ca388ecb348f1c683e1eb8d70e3a` |
| `document_signals.py` | `f3834b771e6aa0a55f64aa543b0255458d55bb3b066a5d64db469b753d266fc6` |
| `document_states.py` | `bc2239c01306adad0e5f2ade6c876750fab067fab47cfe57a0aa81ce87a7703b`, inchangé |
| `github_document_coherence.py` | `1d516c4379c0c7fe90006e43b46150cc93abad5c24879f2b882e64c1a78eab19`, inchangé |
| `github_document_links.py` | `947d95f179dcddef7aa2e9404abab39198e7afd1f95ea284b017f945bc9377d2`, inchangé |

## 6. Critères

| Critère historique, jeu connu | Résultat |
| --- | --- |
| 1. Conséquences déclarées et déterministes lisibles | 18 / 18 et 10 / 10 |
| 2. Document ignoré sans être nommé | 0 |
| 3. Conséquence perdue | 0 |
| 4. Contradiction affirmée à tort | 0 |
| 5. Rappel implicite en hausse | 66,4 % → 79,1 % |
| 6. Lecture demandée | 2,3 pages en moyenne, 14 au plus ; aucun plafond dépassé |

Durée du jeu connu : 2,4 s → 2,6 à 2,8 s selon la charge. Sur ClawFedora entier : 1,94 s → 2,14 s, 87 → 88 Mio. Mesuré dans le conteneur de développement, pas sur le PC.

## 7. Pour la qualification indépendante

Le second jeu réservé, SHA-256 `4aa40ea7060f7983da8c4f060b6a7016be6e452804103ba2411f1193fe20374f`, est chez ChatGPT. Claude ne l'a ni demandé ni vu. La [procédure du premier jeu](G11_5A_JEU_RESERVE.md) s'applique, avec trois changements : le commit figé donné par Mathias, les empreintes de la partie 5, et le nom et l'empreinte du nouveau ZIP. Comparer au moteur de `270cad1148647a9bea449c80ef36a0dd71db8e71`.

ChatGPT est aussi invité à relire [`annotations.json`](../../tests/fixtures/g11-6/annotations.json) et [`petits.json`](../../tests/fixtures/g11-6/petits.json), écrits par le développeur.

Rien n'est qualifié sur le PC, la carte B580 ou les vrais modèles.

## Refaire les mesures

```bash
PYTHONPATH=src .venv/bin/python scripts/validation/g11_reels.py PET
```

```bash
PYTHONPATH=src .venv/bin/python scripts/validation/g11_reels.py CLF . --partie annotes --partie controle
```

Pour OpsDesk, remplacer `CLF .` par `OPS` et le chemin d'une copie locale.

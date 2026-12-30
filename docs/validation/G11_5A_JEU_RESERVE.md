[← Résultats G11-5A](G11_5A_RESULTATS.md) · [Critères](G11_MATRICE_QUALIFICATION.md#critères-dacceptation) · [Index des validations](README.md)

# G11-5A — Jouer le jeu réservé

> **Ce jeu est joué.** Résultat de ChatGPT : `PASS` ([détail](G11_6_RESULTATS.md#1-point-de-départ)). Le second jeu, joué sur le quatrième candidat de G11-6, a donné `FAIL`. Pour le troisième, voir [ce qui change](G11_6_RESULTATS.md#7-pour-la-qualification-indépendante).

- **État :** `NOT_RUN`. Cette page prépare la campagne ; elle n'en donne aucun résultat
- **Qui :** ChatGPT ou Mathias. Claude ne reçoit ni le fichier, ni son contenu
- **Fichier :** `G11-5A-RESERVE-v1.zip`, SHA-256 `75ca836dd4fa292d51b512d8dc4df5e29c2746f256ca16a44c049a4dc922461f`
- **Durée :** quelques minutes. Aucun compte, modèle, OpenClaw ni PC Fedora n'est nécessaire

**La règle : une seule ouverture, aucun réglage ensuite.** Un mauvais résultat est gardé et publié tel quel.

## 1. Ce qu'il faut

Un Linux ordinaire (machine virtuelle ou conteneur), `git`, `python3` 3.12 ou plus récent avec `venv`. Internet sert seulement à l'installation.

## 2. Installer

Remplacer `COMMIT` par le commit à qualifier, écrit en entier dans la PR.

```bash
git clone https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA.git reserve && cd reserve
```

```bash
git checkout --detach COMMIT
```

```bash
python3 -m venv .venv && .venv/bin/pip install -e .
```

## 3. Vérifier que le moteur est figé

```bash
sha256sum src/clawfedora/document_impact.py src/clawfedora/document_signals.py src/clawfedora/document_states.py src/clawfedora/github_document_coherence.py src/clawfedora/github_document_links.py
```

| Fichier | Empreinte attendue |
| --- | --- |
| `document_impact.py` | `93680ca08a9f8946e6af767f714eb45ff02633791162923a1ebd0e5876e6b1a8` |
| `document_signals.py` | `95b9a4b0d7d22b8c8390d7438d1c3a9807e2cb73f636dadf1f80763017e7acf2` |
| `document_states.py` | `bc2239c01306adad0e5f2ade6c876750fab067fab47cfe57a0aa81ce87a7703b` |
| `github_document_coherence.py` | `1d516c4379c0c7fe90006e43b46150cc93abad5c24879f2b882e64c1a78eab19` |
| `github_document_links.py` | `947d95f179dcddef7aa2e9404abab39198e7afd1f95ea284b017f945bc9377d2` |

Une empreinte différente : **s'arrêter là**, sans ouvrir le jeu.

## 4. Jouer la campagne

Garder le ZIP et les résultats **hors** du dossier `reserve` : un fichier en plus rendrait la copie « modifiée ».

```bash
PYTHONPATH=src .venv/bin/python scripts/validation/g11_mesure.py reserve ../G11-5A-RESERVE-v1.zip --sha256 75ca836dd4fa292d51b512d8dc4df5e29c2746f256ca16a44c049a4dc922461f > ../resultat.json
```

Le programme contrôle l'empreinte **avant** d'ouvrir le ZIP. `"etat": "REFUSE"` : rien n'est mesuré, et la raison est écrite. Un refus de lecture n'est pas un échec du moteur ; le noter et ne pas modifier le ZIP.

## 5. Mesurer l'ancien moteur, pour comparer

Les critères 3 et 5 demandent le moteur d'avant G11-1B, sur les mêmes cas.

```bash
git worktree add ../ancien 24541658fe82bf86d46d7fbadf69eb56c18be43b
```

```bash
(cd ../ancien && PYTHONPATH=src ../reserve/.venv/bin/python scripts/validation/g11_mesure.py reserve ../G11-5A-RESERVE-v1.zip --sha256 75ca836dd4fa292d51b512d8dc4df5e29c2746f256ca16a44c049a4dc922461f > ../ancien.json)
```

```bash
.venv/bin/python scripts/validation/g11_mesure.py comparer-campagnes ../ancien.json ../resultat.json > ../comparaison.json
```

## 6. Contrôler que le résultat est recevable

Dans `resultat.json`, partie `provenance` :

| Champ | Valeur attendue |
| --- | --- |
| `commit` | Le commit de l'étape 2 |
| `propre`, `inchange`, `code_de_cette_copie` | `true` |
| `donnees.jeu_reserve_sha256` (hors `provenance`) | L'empreinte du ZIP |
| `totaux.campagne_complete` (hors `provenance`) | `true` : tous les cas ont été joués |

Une seule valeur différente : le scénario 73 reste `NOT_RUN`.

## 7. Lire le résultat

Les [six critères bloquants](G11_MATRICE_QUALIFICATION.md#critères-dacceptation) ont été fixés avant le code. Aucun ne change ici.

| Critère | Où le lire dans `totaux` |
| --- | --- |
| 1. Toutes les conséquences déclarées et déterministes lisibles | `detection.par_nature`, puis le détail des cas |
| 2. Aucun document ignoré sans être nommé | `couverture.ignores_sans_le_dire` : 0 |
| 3. Rien de perdu depuis l'ancien moteur | `comparaison.json` |
| 4. Aucune contradiction affirmée à tort sans conséquence | `signaux.contradictions_a_tort` : 0 |
| 5. Rappel implicite meilleur que l'ancien | `comparaison.json` |
| 6. Lecture demandée | `charge.moyenne_depassee` : `false`, `charge.plafonds_depasses` : vide |

Rappel implicite et précision d'au moins 50 % sont des **objectifs** : manqués, ils sont publiés et Mathias décide.

## 8. Rendre le résultat

1. Garder `resultat.json`, `ancien.json`, `comparaison.json` et leurs empreintes (`sha256sum ../*.json`).
2. Donner à Mathias le commit joué, les totaux et le verdict par critère.
3. **Critères tenus :** le scénario 73 est mis à jour depuis ces fichiers, avec l'auteur de la campagne.
4. **Un critère manqué :** verdict `FAIL`, résultat publié. Le défaut est corrigé ensuite, et il faut un **nouveau** jeu : celui-ci est devenu connu.

## Répétition avec un faux jeu

Le 29 décembre 2026, chaque commande a été jouée dans un clone neuf et un environnement Python 3.13 neuf, avec un **faux** jeu de douze cas fabriqué par les tests. La campagne s'est terminée ; une mauvaise empreinte a été refusée avant l'ouverture. Cela prouve la procédure, **rien** sur le vrai jeu réservé.

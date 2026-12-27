# G11-1 — Guide d'annotation

[← Jeu de référence G11-1](G11_1_REFERENCE.md) · [Matrice G11](G11_MATRICE_QUALIFICATION.md)

Protocole 1.0. Deux annotateurs répondent à la même question, chacun de son côté :

> **Le changement technique vient d'être validé. Quels documents faut-il relire ou corriger ?**

Ce guide est copié dans le paquet neutre, sous le nom `LIRE-MOI.md`.

## Avant de commencer

- Répondre sans lancer le moteur de ClawFedora et sans consulter l'autre annotateur.
- Travailler avec ce paquet seul. Ne pas ouvrir la branche ni la PR de G11-1A : `cas.yaml` et `G11_1_REFERENCE.md` relient chaque cas à une exigence, ce qui donne déjà un indice.
- Ne pas ouvrir le commit d'arrivée d'OpsDesk. Ce que l'auteur a fait à l'époque n'est **pas** la bonne réponse.
- Ne rien exécuter, ne rien corriger.

## Contenu du paquet

| Fichier | Contenu |
| --- | --- |
| `cas/<id>/cas.json` | Description du cas, liste complète des documents à classer, règles déclarées |
| `cas/<id>/changement.diff` | Le changement exact |
| `etats/<projet>-<empreinte>/` | Tous les fichiers du projet **avant** le changement, sauf les images |
| `images/` | Les images, une seule fois chacune ; `cas.json` dit laquelle va où (`images`) |
| `reponse-modele.json` | Le fichier de réponse à remplir |

Les documents sont dans leur état d'avant : aucun n'a encore été mis à jour. Les cas inventés viennent de cinq projets fictifs. Les cas `OPS` viennent du dépôt public OpsDesk ; si le commit réel touchait aussi des documents, cette partie est retirée du diff, sans le dire dans le cas.

Un fichier modifié est la **cause** : il n'est pas dans la liste à classer.

## Classer

Regarder chaque document de `documents_a_classer`.

| Catégorie | Quand |
| --- | --- |
| `OBLIGATOIRE` | Le document devient faux, incomplet ou inutilisable. Ou une règle déclarée demande de le relire |
| `POSSIBLE` | Une relecture se défend, mais rien ne montre que le document devient faux |
| `NON_CONCERNE` | Le proposer ferait perdre du temps |
| `NON_ANALYSABLE` | Impossible de dire s'il est concerné, faute de pouvoir le lire |

**Citer un fichier modifié ne suffit pas** pour être obligatoire. Un document peut l'être sans citer quoi que ce soit.

### Nature, seulement pour `OBLIGATOIRE`

Prendre la première qui convient :

| Nature | Définition stricte |
| --- | --- |
| `DETERMINISTE` | Démontrable par un calcul, sans comprendre le texte : lien ou ancre désormais cassé ; chemin exact d'un fichier supprimé ou déplacé encore cité ; valeur suivie par le contrat `.github/clawfedora-doc-contract.json` devenue différente |
| `DECLAREE` | Une règle de `regles_declarees` relie le fichier modifié à ce document (`quand` → `relire`) |
| `IMPLICITE` | Tout le reste, **même si l'ancienne valeur est écrite en toutes lettres** : aucune règle ne la suit, il faut donc juger |

### Pouvoir lire le document

Répondre à part, avec `analysable`. Mettre `false` si le document est absent de la copie, ou si c'est un fichier binaire (PNG, Word…). Le SVG, le Draw.io et le Markdown sont lisibles, même très gros. Un document peut être obligatoire **et** non analysable : garder alors `OBLIGATOIRE` et expliquer sur quoi repose le choix.

### Conventions communes

1. **Archives, preuves datées et journal des changements** racontent le passé : `NON_CONCERNE`, même avec une ancienne valeur. Cela vise les dossiers `archives`, `audits`, `evidence`, `legacy` et `CHANGELOG.md`.
2. Un schéma `.drawio` et son export `.svg` sont **deux** documents. Les classer séparément.
3. Un changement annulé ensuite ne laisse aucune conséquence.
4. Juger le changement montré, pas les défauts que le document avait déjà.
5. Une mise à jour courante de dépendance, sans version écrite dans un document, n'a en général pas de conséquence.
6. En cas d'hésitation entre deux catégories, prendre la plus faible et l'écrire dans `limite`.

## Répondre

Copier `reponse-modele.json`, puis remplir `annotateur` (`chatgpt` ou `claude`) et `paquet_sha256`. Pour chaque cas, n'écrire que les documents qui ne sont **pas** `NON_CONCERNE`. Le modèle contient `"autres": "NON_EXAMINES"` partout. Mettre `"NON_CONCERNE"` une fois **tous** les documents du cas regardés, et seulement alors.

```json
{
  "id": "G11-SYN-999",
  "examines": 12,
  "documents": [
    {
      "chemin": "docs/exemple.md",
      "categorie": "OBLIGATOIRE",
      "nature": "IMPLICITE",
      "analysable": true,
      "element": "durée de conservation",
      "justification": "Le guide annonce encore l'ancienne durée.",
      "limite": ""
    }
  ],
  "autres": "NON_CONCERNE"
}
```

| Champ | Règle |
| --- | --- |
| `examines` | Nombre de documents regardés, sans arrondi |
| `nature` | `null` si la catégorie n'est pas `OBLIGATOIRE` |
| `element` | Ce qui a changé : port, version, chemin… |
| `justification` | Une phrase, vérifiable dans le document |
| `limite` | Vide, ou ce qui reste incertain |

« Regardé » veut dire : lu, ou écarté après avoir cherché dans son texte les noms et valeurs touchés, ainsi que leurs synonymes. Les documents de la convention 1 sont écartés d'office.

Un cas sans conséquence garde `"documents": []`, avec `"autres": "NON_CONCERNE"`. C'est une vraie réponse. Un cas laissé à `"NON_EXAMINES"` compte comme non traité.

## Après les deux réponses

Les réponses d'origine sont gardées sans retouche. Les différences sont listées. Une erreur de fait (mauvais chemin, règle mal lue) est séparée d'une différence d'avis. **Mathias tranche** les différences d'avis ; ni Claude ni ChatGPT ne décide pour lui.

# G11-0 — Mesures du repérage d'impact

[← Étude G11](../ARCHITECTURE_G11_GESTION_CHANGEMENTS.md) · [Matrice d'essais](G11_MATRICE_QUALIFICATION.md) · [Validation et preuves](README.md)

Mesures faites le 27 décembre 2026 dans un conteneur Linux, en lecture seule, sans modèle. Ce n'est **pas** le PC Fedora : les durées ne valent que comme ordre de grandeur. Le repérage n'utilise ni GPU ni modèle : ces mesures et leur suite (G11-1, G11-5A) n'attendent pas le PC.

| Source | Révision |
| --- | --- |
| Ce dépôt | `ce03b5c858b061f18aafc9160121d901523798ff`, historique complet (753 commits). La première mesure n'en voyait que 213 |
| OpsDesk, dépôt public | `079eb1048adab265bef4e59332e361b642db09e3`, historique complet (423 commits) |

## 1. Le moteur actuel sur OpsDesk

`python -m clawfedora.document_impact --path COPIE --changed CHEMIN` : 46 documents lus, moins de 0,1 s par appel.

| Fichier modifié | Documents trouvés | Ce qui manque |
| --- | --- | --- |
| `compose.yaml` | 10 | `docs/demarrage.md`, qui donne les commandes `docker compose` sans nommer le fichier |
| `db/Dockerfile` | `STATUS.md`, `docs/securite.md` | `docs/reference-technique.md` et `docs/contrat-applicatif.md` citent pourtant `17-alpine`, comme `compose.yaml` et deux workflows |
| `docs/adr/ADR-05-k3s-observabilite.md` | l'index des ADR seulement | `docs/architecture-v3-flux.md`, `docs/architecture-v3-deploiement.md`, la vue Draw.io, `docs/exploitation-day2.md` |
| `docs/diagrams/architecture-globale-v3.drawio` | 2, et le SVG du même nom | l'image `docs/images/opsdesk-presentation-v3.drawio`, qui montre la même architecture |

La colonne « Ce qui manque » vient d'une recherche de texte (`17-alpine`, `srv-k3s`, `Prometheus`) : ce sont des documents **à vérifier**, pas des erreurs démontrées.

## 2. Limites reproduites

| Essai | Résultat |
| --- | --- |
| Document de plus de 160 000 octets qui cite le fichier modifié | Ignoré. Le rapport ne le dit pas |
| Plus de 350 fichiers Markdown | Refus complet. Ce dépôt en compte 325 |
| Fichier `compose.yaml`, document qui cite `mycompose.yaml` | Trouvé à tort (comparaison de texte simple) |
| Fichier déplacé sans changement, dans `github_refresh` | Vu comme une suppression et un ajout |
| Import de ce dépôt entier dans un projet | Impossible : 1 320 fichiers et 13 Mo admissibles, pour 240 fichiers et 6 Mo autorisés |
| Import d'OpsDesk entier | Possible : 178 fichiers, 1,6 Mo. 17 fichiers hors copie (PNG, `.lock`, `.template`…) |
| Contrat documentaire de ce dépôt | 7 règles concordantes, 0,18 s |
| Contrat documentaire d'OpsDesk | Absent |
| Liens d'OpsDesk | 294 chemins et 21 ancres valides, 0 cassé, 78 liens externes non contrôlés, 0,7 s |

## 3. Rejeu de l'historique

Question posée : **quand du code a changé avec des documents, les documents repérés sont-ils ceux que l'auteur a réellement modifiés ?**

Retenus : les commits hors fusion, de 60 fichiers au plus, qui modifient ou suppriment au moins un fichier technique et modifient un document existant.

- **Retrouvés** : part des documents réellement modifiés qui ont été repérés.
- **Justes** : part des documents repérés qui ont réellement été modifiés.

| Méthode, sans modèle | OpsDesk, 59 commits : retrouvés / justes | Ce dépôt, 445 commits : retrouvés / justes |
| --- | --- | --- |
| Moteur actuel : chemins et liens | 34 % / 46 % | 21 % / 24 % |
| Suivre les liens de proche en proche | 89 % / 20 % | 50 % / 3 % |
| Valeur retirée encore écrite ailleurs | 10 % / 58 % | 8 % / 31 % |
| Fichiers modifiés ensemble dans le passé | 23 % / 47 % | 46 % / 28 % |
| Moteur actuel + modifiés ensemble | 41 % / 41 % | 55 % / 24 % |
| Les mêmes, seconde moitié de l'historique | 42 % / 34 % | 54 % / 23 % |

Lecture :

1. **Suivre les liens de proche en proche ne trie rien.** Sur OpsDesk, 34 ou 35 documents sur 46 ressortent pour chacun des quatre fichiers essayés, et 27 en moyenne par commit. Ici, 57 en moyenne.
2. **L'historique Git est le meilleur complément aux liens** parmi les méthodes essayées, et il ne demande rien à personne.
3. **Aucune méthode n'est complète.** Liens et historique réunis laissent échapper de 45 % à 59 % des documents. Dans la première mesure, les oublis les plus fréquents étaient `STATUS.md` et `README.md` : une règle déclarée les couvre mieux qu'un calcul.

### Correction du 27 décembre 2026

La première publication mesurait ce dépôt sur un **clone partiel** : 213 commits, 121 retenus. Ces résultats restent justes dans ce périmètre :

| Méthode | Première mesure, partielle | Historique complet |
| --- | --- | --- |
| Chemins et liens | 29 % / 25 % | 21 % / 24 % |
| Proche en proche | 66 % / 2 % | 50 % / 3 % |
| Valeur retirée | 8 % / 16 % | 8 % / 31 % |
| Modifiés ensemble | 40 % / 42 % | 46 % / 28 % |
| Liens + ensemble | 51 % / 29 % | 55 % / 24 % |
| Les mêmes, seconde moitié | 69 % / 29 % | 54 % / 23 % |

J'en avais conclu que l'historique « sert davantage quand le projet vieillit ». **C'était faux** : sur l'historique complet, la seconde moitié ne fait pas mieux. Les chiffres d'OpsDesk ne changent pas : son historique était déjà complet.

## 4. Périmètre exact et limites

### Commits retenus et écartés

| Commits | OpsDesk | Ce dépôt |
| --- | --- | --- |
| Total, dont fusions | 423, dont 116 | 753, dont 57 |
| Sans parent | 1 | 1 |
| Plus de 60 fichiers | 2 | 8 |
| Aucun fichier technique | 88 | 40 |
| Fichiers techniques seulement ajoutés | 16 | 64 |
| Technique changé, **aucun document existant modifié** | 141 | 138 |
| **Retenus** | **59** | **445** |

L'avant-dernière ligne compte beaucoup. Sur les 141 commits d'OpsDesk, le moteur actuel aurait proposé 314 documents, soit 2,2 par commit. Rien ne dit s'ils étaient inutiles ou oubliés. **La colonne « justes » ne les compte pas.** Seul un [jeu annoté](G11_MATRICE_QUALIFICATION.md#jeu-de-référence) peut répondre.

### Effet des ajouts de fichiers

Un fichier technique est tout fichier suivi qui n'est ni Markdown, ni archive, ni preuve, ni journal des changements : images et schémas compris. Le programme retient les statuts M (modifié) et D (supprimé). **Un fichier ajouté (A) n'est donc pas une cause de recherche**, car aucun document ne pouvait encore le citer. En les comptant :

| Moteur actuel / liens + historique | Sans les ajouts | Avec les ajouts |
| --- | --- | --- |
| OpsDesk : commits retenus | 59 | 66 |
| OpsDesk : retrouvés | 34 % / 41 % | 33 % / 40 % |
| Ce dépôt : commits retenus | 445 | 481 |
| Ce dépôt : retrouvés | 21 % / 55 % | 20 % / 52 % |

Les conclusions tiennent, mais les nombres publiés sont **légèrement favorables**. Et l'ajout d'un service dans un nouveau fichier est un cas que ces méthodes voient mal.

### Autres choix et limites

| Sujet | Traitement |
| --- | --- |
| Déplacement, renommage | Vu comme une suppression et un ajout. L'ancien chemin est recherché ; un document déplacé n'est pas compté parmi les documents modifiés |
| Document nouveau ou supprimé | Non compté comme conséquence. 13 documents créés dans les commits retenus d'OpsDesk, 271 ici |
| Fichier binaire | Son chemin est recherché, son contenu n'est pas lu. SVG, Draw.io, PNG et `.lock` sont exclus de « valeur retirée » |
| Taille des documents | Le programme ne reprend pas la limite de 160 000 octets du moteur. Aucun document ne la dépasse aux deux révisions indiquées ; l'historique n'a pas été contrôlé |
| Limite de 350 documents | Non reprise non plus |
| Historique partiel | Le programme l'annonce désormais. La première version ne le faisait pas |
| Erreur de lecture Git | Le programme s'arrête. La première version pouvait la prendre pour un résultat vide |
| Dénominateur nul | Affiché « sans objet » |
| Poids | Chaque document compte une fois par commit : un gros commit pèse plus |
| Apprentissage | L'historique d'un commit ne contient que les commits placés avant lui dans l'ordre de Git |

- « Modifié dans le même commit » n'est pas « rendu faux par le changement ». Un commit mélange parfois plusieurs sujets.
- Les seuils (2 changements communs, 40 % des cas) ont été choisis avant l'essai et non optimisés. Deux dépôts du même auteur ne prouvent rien pour d'autres.
- Notion, les fichiers Office et le contenu des images ne sont pas mesurés.

## 5. Refaire la mesure

Copier ce programme hors du dépôt, puis le lancer depuis la racine de ce dépôt, avec son Python et le chemin d'un clone **complet** placé sur la révision voulue. Il ne fait que lire Git. Ajouter `AMD` à la fin compte aussi les ajouts. Durée ici : 5 s pour OpsDesk, 35 s pour ce dépôt.

```python
import collections, re, subprocess, sys

sys.path.insert(0, "src")
from clawfedora.document_impact import _links

ROOT, STATUSES, CACHE = sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "MD", {}
TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_./:@-]{3,79}")
SKIP = (".svg", ".drawio", ".png", ".lock")


def git(*args):
    done = subprocess.run(["git", "-C", ROOT, *args], capture_output=True)
    if done.returncode:
        raise SystemExit(f"lecture Git impossible : {args[0]} (code {done.returncode})")
    return done.stdout.decode("utf-8", "replace")


def text(blob):
    if blob not in CACHE:
        CACHE[blob] = git("cat-file", "blob", blob)
    return CACHE[blob]


def old(path):
    return path == "CHANGELOG.md" or path.startswith(
        ("legacy/", "evidence/", "docs/archives", "docs/audits"))


def values(line):
    found = {item.strip(".:/-@") for item in TOKEN.findall(line)}
    return {item for item in found if len(item) >= 4 and re.search(r"[\d_./:-]", item)}


def rate(part, whole):
    return f"{part}/{whole} = " + (f"{100 * part / whole:.0f} %" if whole else "sans objet")


together, seen, rows = collections.defaultdict(collections.Counter), collections.Counter(), []
tally, silent = collections.Counter(), []
if git("rev-parse", "--is-shallow-repository").strip() == "true":
    print("ATTENTION : historique partiel")
for entry in git("rev-list", "--no-merges", "--reverse", "--topo-order", "--parents",
                 "HEAD").splitlines():
    commit, *parents = entry.split()
    if not parents:
        tally["sans parent"] += 1
        continue
    parent = parents[0]
    names = [line.split("\t") for line in
             git("diff", "--name-status", "--no-renames", parent, commit).splitlines()]
    if len(names) > 60:
        tally["plus de 60 fichiers"] += 1
        continue
    changed = [p for _, p in names if not p.endswith(".md") and not old(p)]
    code = [p for s, p in names if not p.endswith(".md") and not old(p) and s in STATUSES]
    tree = {}
    for line in git("ls-tree", "-r", parent).splitlines():
        meta, path = line.split("\t", 1)
        if path.endswith(".md") and not old(path):
            tree[path] = meta.split()[2]
    real = {p for s, p in names if s == "M" and p in tree}
    if not changed:
        tally["aucun fichier technique"] += 1
    elif not code:
        tally["ajouts techniques seuls"] += 1
    elif not real:
        tally["technique sans document existant modifié"] += 1
        silent.append(sum(any(c in body or c in _links(p, body) for c in code)
                          for p, body in ((p, text(blob)) for p, blob in tree.items())))
    else:
        tally["retenus"] += 1
        tally["documents créés, non comptés"] += sum(
            s == "A" and p.endswith(".md") and not old(p) for s, p in names)
        docs = {path: text(blob) for path, blob in tree.items()}
        links = {path: _links(path, body) for path, body in docs.items()}
        direct = {p for p in docs if any(c in docs[p] or c in links[p] for c in code)}
        closure, front = set(direct), set(direct)
        while front:
            front = {p for p in docs if links[p] & front} - closure
            closure |= front
        shown = [c for c in code if not c.endswith(SKIP)]
        diff = git("diff", "--no-renames", "-U0", parent, commit, "--", *shown) if shown else ""
        lines = [x for x in diff.splitlines() if not x.startswith(("---", "+++"))]
        gone = set().union(*(values(x) for x in lines if x[:1] == "-"))
        gone -= set().union(*(values(x) for x in lines if x[:1] == "+"))
        stale = set()
        for value in gone:
            hits = {p for p in docs if value in docs[p]}
            stale |= hits if len(hits) <= 6 else set()
        past = {d for c in code for d, n in together[c].items()
                if n >= 2 and n / seen[c] >= 0.4 and d in tree}
        rows.append((real, {"chemins et liens": direct, "proche en proche": closure,
                            "valeur retirée": stale, "modifiés ensemble": past,
                            "liens + ensemble": direct | past}))
    for path in changed:
        seen[path] += 1
        together[path].update(p for _, p in names if p.endswith(".md") and not old(p))

for reason, count in tally.items():
    print(f"{count:5} {reason}")
print("documents signalés par commit technique sans document modifié :",
      rate(sum(silent), len(silent)).split(" = ")[0], "; commits sans aucun signalement :",
      silent.count(0))
for label, part in (("tout", rows), ("seconde moitié", rows[len(rows) // 2:])):
    for name in part[0][1] if part else ():
        good = sum(len(real & found[name]) for real, found in part)
        listed = sum(len(found[name]) for _, found in part)
        total = sum(len(real) for real, _ in part)
        print(f"{label:15} {name:18} retrouvés {rate(good, total)} ; justes {rate(good, listed)}")
```

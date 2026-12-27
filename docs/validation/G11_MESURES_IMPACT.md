# G11-0 — Mesures du repérage d'impact

[← Étude G11](../ARCHITECTURE_G11_GESTION_CHANGEMENTS.md) · [Matrice d'essais](G11_MATRICE_QUALIFICATION.md) · [Validation et preuves](README.md)

Mesures faites le 27 décembre 2026 dans un conteneur Linux, en lecture seule, sans modèle. Ce n'est **pas** le PC Fedora : les durées ne valent que comme ordre de grandeur.

| Source | Révision |
| --- | --- |
| Ce dépôt | `ce03b5c858b061f18aafc9160121d901523798ff`, historique partiel (213 commits) |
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

Retenus : les commits hors fusion, de 60 fichiers au plus, qui modifient au moins un fichier technique et un document existant. Archives, preuves et journal des changements sont exclus. Soit 59 commits pour OpsDesk et 121 ici.

- **Retrouvés** : part des documents réellement modifiés qui ont été repérés.
- **Justes** : part des documents repérés qui ont réellement été modifiés.

| Méthode, sans modèle | OpsDesk : retrouvés / justes | Ce dépôt : retrouvés / justes |
| --- | --- | --- |
| Moteur actuel : chemins et liens | 34 % / 46 % | 29 % / 25 % |
| Suivre les liens de proche en proche | 89 % / 20 % | 66 % / 2 % |
| Valeur retirée encore écrite ailleurs | 10 % / 58 % | 8 % / 16 % |
| Fichiers modifiés ensemble dans le passé | 23 % / 47 % | 40 % / 42 % |
| Moteur actuel + modifiés ensemble | 41 % / 41 % | 51 % / 29 % |
| Les mêmes, seconde moitié de l'historique | 42 % / 34 % | 69 % / 29 % |

Lecture :

1. **Suivre les liens de proche en proche ne trie rien.** Sur OpsDesk, 34 ou 35 documents sur 46 ressortent pour chacun des quatre fichiers essayés. Ici, la médiane est de 134 documents par commit.
2. **L'historique Git est le meilleur complément aux liens.** Il ne demande rien à personne et sert davantage quand le projet vieillit.
3. **Aucune méthode n'est complète.** Liens et historique réunis laissent échapper de 31 % à 59 % des documents, selon le dépôt et la période. Les oublis les plus fréquents sont `STATUS.md` et `README.md` : une règle déclarée les couvre mieux qu'un calcul.

## 4. Limites de ces mesures

- « Modifié dans le même commit » n'est pas « rendu faux par le changement ». Un commit mélange parfois plusieurs sujets, et un document oublié à l'époque compte comme une erreur du repérage.
- Les seuils (2 changements communs, 40 % des cas) ont été choisis avant l'essai et non optimisés. Deux dépôts du même auteur ne prouvent rien pour d'autres.
- Notion, les fichiers Office et le contenu des images ne sont pas mesurés.
- La méthode « valeur retirée » ignore les fichiers SVG, Draw.io et `.lock`.

## 5. Refaire la mesure

Copier ce programme hors du dépôt, puis le lancer avec le Python du dépôt et le chemin d'un clone complet. Il ne fait que lire Git.

```python
import collections, re, subprocess, sys

sys.path.insert(0, "src")
from clawfedora.document_impact import _links

ROOT, CACHE = sys.argv[1], {}
TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_./:@-]{3,79}")
SKIP = (".svg", ".drawio", ".png", ".lock")


def git(*args):
    done = subprocess.run(["git", "-C", ROOT, *args], capture_output=True)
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


together, seen, rows = collections.defaultdict(collections.Counter), collections.Counter(), []
for commit in git("rev-list", "--no-merges", "--reverse", "--topo-order", "HEAD").split():
    parent = git("rev-parse", "--verify", "-q", commit + "^").strip()
    if not parent:
        continue
    names = [line.split("\t") for line in
             git("diff", "--name-status", "--no-renames", parent, commit).splitlines()]
    if len(names) > 60:
        continue
    code = [p for s, p in names if not p.endswith(".md") and not old(p) and s in "MD"]
    tree = {}
    for line in git("ls-tree", "-r", parent).splitlines():
        meta, path = line.split("\t", 1)
        if path.endswith(".md") and not old(path):
            tree[path] = meta.split()[2]
    real = {p for s, p in names if s == "M" and p in tree}
    if code and real:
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
    changed = [p for _, p in names if not p.endswith(".md") and not old(p)]
    for path in changed:
        seen[path] += 1
        together[path].update(p for _, p in names if p.endswith(".md") and not old(p))

for label, part in (("tout", rows), ("seconde moitié", rows[len(rows) // 2:])):
    for name in rows[0][1]:
        good = sum(len(real & found[name]) for real, found in part)
        listed = sum(len(found[name]) for _, found in part)
        total = sum(len(real) for real, _ in part)
        print(f"{label:15} {name:18} retrouvés {good}/{total} justes {good}/{listed}")
```

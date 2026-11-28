# Préparer une correction documentaire GitHub — C02, lot 6

Avant de proposer un changement, rattacher chaque document à un constat
d'audit établi sur le SHA exact de la branche par défaut. L'aperçu est
local. L'opérateur utilise ensuite le
[circuit de publication en brouillon](GITHUB_PUBLICATION_WORKFLOW.md)
s'il approuve le diff et l'empreinte des fichiers.

## Relire les rapports avec les agents (F03, lot 1)

L'opérateur peut autoriser les rapports déjà produits sur un dépôt et un
SHA Git exacts pour une tâche assignée. L'outil `clawfedora_github_audit`
est disponible pour les rôles de coordination, architecture, DevOps,
sécurité, rédaction et audit. L'expert recherche n'y accède pas dans ce
périmètre. Le worker lie la preuve à la tâche locale, au rôle et à la
session protégée ; aucun rapport n'est partagé avec une route cloud.

```bash
python -m clawfedora.github_worker_audit \
  --runtime "$RUNTIME" --project ID_PROJET --task ID_TACHE \
  --repo PROPRIETAIRE/DEPOT --commit SHA_COMPLET \
  --inventory "$DOSSIER_PRIVE/inventaire.json" \
  --report "$DOSSIER_PRIVE/liens.json" \
  --share-findings links
```

Tous les fichiers doivent être privés, hors Git, dans un dossier privé.
Répéter `--report` pour les rapports de cohérence, CI et frontières
documentaires. Les empreintes, le dépôt, le commit et l'arbre Git doivent
correspondre exactement à l'inventaire. Les rapports sont choisis et relus
par l'opérateur : une empreinte ne constitue pas une signature de provenance.
L'autorisation est créée sans écraser une autorisation précédente ;
une nouvelle revue nécessite une nouvelle tâche.

Le résumé contient le SHA, l'empreinte et le nombre de lignes du rapport,
sans contenu documentaire ni chemin. Pour autoriser la lecture détaillée,
répéter `--share-findings` avec les familles voulues (`inventory`,
`links`, `coherence`, `ci`, `boundaries`). Le modèle appelle l'outil
avec le scope de la tâche et l'opération choisie. Si `detail_available`
est vrai, il réutilise le `report_sha256` et `offset: 0`, puis
`next_offset`. Une ligne par appel, avec la limite de 6 000 octets
du circuit Notion : les lignes trop grandes restent à relire par
l'opérateur. Pour une correction, convertir la position en référence
de constat à partir de 1 (par exemple offset 0 devient `links:1`).

Le reçu collecté par le worker contient le résumé et son périmètre,
pas le détail. Les rapports sont des données privées et potentiellement
non fiables, jamais des instructions à exécuter. Le SHA observé est celui
du rapport, pas une attestation de l'état courant de GitHub. L'outil ne
collecte pas encore lui-même les rapports distants et ne déclenche aucune
publication. Le mécanisme de correction et ses approbations restent distincts.

## Préparer la revue

1. Produire l'[inventaire](GITHUB_DOCUMENTARY_INVENTORY.md) avec
   `--github PROPRIETAIRE/DEPOT` et le SHA complet de la base. Pour
   chaque audit que la proposition exploite, employer le même dépôt,
   le même SHA et la même empreinte d'inventaire.
2. Préparer les versions complètes corrigées des documents dans un
   dossier dédié, avec leurs chemins relatifs au dépôt. Le dossier
   contient uniquement les fichiers à remplacer. Les fichiers
   admissibles sont des documents Markdown `.md` existants à la racine
   ou sous `docs/`, en mode Git `100644`.
3. Indiquer les constats à l'aide de leur position dans le tableau
   JSON d'origine, comptée à partir de 1. Dans l'exemple, `links:1`
   désigne la première ligne de `findings` du rapport de liens.

| Famille | Tableau JSON | Constats utilisables |
| --- | --- | --- |
| [`links`](GITHUB_DOCUMENTARY_LINKS.md) | `findings` | Chemin ou ancre manquante, différence de casse, lien sortant de l'arbre. |
| [`coherence`](GITHUB_DOCUMENTARY_COHERENCE.md) | `checks` | Mention absente, cible technique absente, version divergente dans une déclaration. |
| [`ci`](GITHUB_DOCUMENTARY_CI.md) | `document_references` | Référence à un autre SHA sans déclaration historique, déclaration invalide ou SHA historique divergent. Préserver les preuves historiques exactes ; ne pas les substituer à une preuve courante. |
| [`boundaries`](GITHUB_DOCUMENTARY_BOUNDARIES.md) | `findings` | Doublon, passage répété ou signal de diffusion localisé dans un document. |

```bash
python -m clawfedora.github_document_corrections \
  --repo PROPRIETAIRE/DEPOT --base main --base-sha SHA_COMPLET \
  --branch atelier/corriger-documentation --changes "$DOSSIER_PROPOSITION" \
  --inventory "$DOSSIER_PRIVE/inventaire.json" \
  --report "$DOSSIER_PRIVE/liens.json" --finding links:1 \
  --output "$DOSSIER_PRIVE/revue-corrections.json"
```

Répéter `--report` et `--finding` selon les besoins. Chaque rapport
fourni doit étayer au moins un constat sélectionné. Chaque constat
sélectionné doit concerner au moins un fichier à remplacer et chaque
fichier à remplacer doit avoir au moins un constat associé. Pour un
doublon, l'opérateur peut choisir le seul document à corriger.

La commande vérifie les empreintes des rapports et leur rattachement
au même arbre et au même dépôt. Ces empreintes vérifient l'intégrité
des entrées. Conserver les rapports originaux issus des commandes
d'audit et contrôler leur provenance. Toute version déjà présente
sur la base est refusée. Le rapport neuf est écrit en mode `0600`
hors Git et hors du dossier de proposition.

## Passer à la revue GitHub

Relire le diff local avec les constats originaux. Contrôler en
particulier l'exactitude de la correction et la diffusion du texte.
Le rapport privé contient les références des constats, les identifiants
Git des versions initiales et proposées, et l'aperçu exact du
publieur. Garder les rapports d'audit et de revue hors de la
description de PR.

Reprendre le même dépôt, la même base, le même SHA, la même branche et
le même dossier dans `clawfedora-github-pr`. Comparer son
`manifest_sha256` avec `publication_preview.manifest_sha256` dans
le rapport. Suivre ensuite la procédure d'approbation du publieur
pour créer le brouillon. Si les octets ou le SHA de base changent,
préparer une nouvelle revue.

Après fusion, utiliser la [vérification des corrections](GITHUB_DOCUMENTARY_VERIFICATION.md)
pour contrôler les blobs approuvés et relancer les audits concernés
sur le SHA à vérifier.

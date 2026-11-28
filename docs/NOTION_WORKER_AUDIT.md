# Audits Notion dans le worker — lot 8

Le worker peut faire examiner un inventaire Notion déjà capturé, comparer
deux états et produire les preuves des doublons, références et sources de
vérité. Les rôles de préparation peuvent également générer un
[plan de rationalisation](NOTION_RATIONALIZATION.md).

| Rôle | Opérations dans une tâche locale approuvée |
| --- | --- |
| Chef des opérations, architecte solutions, rédacteur pédagogique | `inventory`, `compare`, `duplicates`, `references`, `sources`, `plan` |
| Auditeur qualité | `inventory`, `compare`, `duplicates`, `references`, `sources` |

Les calculs reposent sur les fichiers fournis par l'opérateur. Le contrôle
du worker ne contacte aucun service et le rapport porte le statut
`REVIEW_REQUIRED`.

## Autoriser une tâche

Sélectionner un projet assigné, l'identifiant réel d'une tâche et la page
racine de la capture. Utiliser les fichiers JSON privés des lots précédents.

```bash
python -m clawfedora.notion_worker_audit --runtime "$RUNTIME" approve \
  --project ID_PROJET --task ID_TACHE --page ID_WIKI \
  --inventory "$DOSSIER_PRIVE/inventaire.json" \
  --operation duplicates --operation plan
```

`--before` fournit l'état de comparaison. `--reference-capture` permet
de réutiliser son inventaire et les références. `--annotations`,
`--registry`, `--observations` et `--as-of` restent facultatifs selon
l'opération. La commande valide le périmètre des entrées et en conserve
une copie privée avec leurs empreintes et celle de la tâche. Pour
remplacer cette autorisation, fournir `--replace-sha256` avec l'empreinte
actuelle. L'opération se fait sous le verrou du worker. Si la définition de
la tâche a changé, revoir les entrées et renouveler l'autorisation.

Le worker inscrit uniquement l'empreinte, les opérations approuvées et,
le cas échéant, la liste des opérations dont les constats sont partageables
dans le snapshot de la tâche locale. L'appel utilise le rôle assigné et
le périmètre de la session active. Les fichiers de preuve complets restent
dans l'état privé du runtime. Le modèle reçoit un résumé limité à des
comptages et des empreintes. Le collecteur vérifie le rapport avant
de ranger le reçu de l'outil dans les preuves de la tâche.

## Autoriser la lecture détaillée des constats (F02, lot 1)

Par défaut, le résumé reste inchangé. Pour permettre au rôle assigné de
lire les constats d'une opération approuvée, ajouter par exemple
`--share-findings plan` à la commande `approve` (répétable). Cette option
est liée à l'empreinte de l'autorisation et ne donne aucun accès réseau
ni droit de modification. Le worker indique au modèle les opérations
concernées dans le contexte de la tâche locale.

Après le premier appel de l'outil `clawfedora_notion_audit`, reprendre
son `scope`, son `operation`, son `artifact_sha256`, une valeur de
`detail_sections` et `offset: 0`. Utiliser `next_offset` pour poursuivre.
Une seule ligne structurée du rapport est renvoyée par appel, dans une
limite de 6 000 octets sérialisés. Une ligne trop grande est signalée
`OVERSIZE_REVIEW_REQUIRED` et reste à examiner par l'opérateur ; elle
n'est pas tronquée silencieusement. La lecture est réservée à la même
tâche, au même rôle et à la même session active. L'auditeur n'obtient
pas l'opération `plan`. Le reçu collecté demeure le résumé initial.

Les constats contiennent des identifiants privés, des empreintes et des
observations structurées, pas le texte brut des pages ni les URL signées.
Ils doivent rester dans le projet privé. Ils n'autorisent aucune correction
ni publication ; les textes à modifier doivent être relus sur une source
autorisée. La recette Atlas est synthétique ; la réception Fedora reste à faire.

## Intégrer une revue sémantique (F02, lot 4)

Ajouter `--semantic-report /chemin/prive/semantique.json` à `approve` avec
`--operation plan` et les mêmes annotations et capture que la revue.
Le worker vérifie hors ligne les empreintes, les paires, les verdicts et les
protections héritées. Il ne relance pas Ollama. Les signaux d'équivalence,
contradiction et incertitude entrent dans le plan de revue ; les autres
verdicts sont comptabilisés. Le rapport ne certifie pas le jugement du modèle.
Les permissions et le partage explicite des constats restent inchangés.

## Relire le rapport

Le reçu collecté contient le périmètre `projects/ID_PROJET/ID_TACHE/SESSION`,
l'opération et `artifact_sha256`. Sur le poste local, vérifier le rapport
avec ces valeurs.

```bash
python -m clawfedora.notion_worker_audit --runtime "$RUNTIME" verify \
  --project ID_PROJET --task ID_TACHE --session SESSION \
  --operation plan --sha256 EMPREINTE_DU_RAPPORT
```

Ouvrir le fichier JSON privé indiqué par la commande et relire les preuves,
les limites de couverture et les protections. Le reçu établit le résultat
du calcul pour la tâche. La validation humaine du constat et l'approbation
d'une éventuelle édition passent par le
[workflow Notion contrôlé](NOTION_CONTROLLED_WRITES.md). Les préconditions
de ce workflow s'appliquent à toute écriture. Les tests du worker utilisent
des captures synthétiques. La recette Atlas synthétique est intégrée à la CI depuis la PR #307.
Les essais natifs sur Fedora restent à effectuer.

[Contrôler l’état relu après une édition autorisée](NOTION_NON_REGRESSION.md).

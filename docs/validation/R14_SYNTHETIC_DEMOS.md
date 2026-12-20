# Démonstrations comparatives synthétiques R14 — G03-5

[← Index de validation](README.md) · [Qualification comparative R14](../EXCELLENCE_REDACTIONNELLE.md#r14--qualification-comparative)

## Objectif

Cette recette exerce le vrai comparateur R14 avec des textes fictifs versionnés dans
[la source de démonstration](../editorial-demo/r14-synthetic.json). Elle couvre les six
briefs publics et les trois sections du dossier long, soit **huit paires
baseline/candidate**. Les textes sont écrits pour la démonstration : ils ne sont pas des
productions de modèles et ne mesurent ni une amélioration causale ni une qualité humaine.

## Exécuter

Depuis le dépôt, après `make install`, choisir un chemin absent et hors de tout dépôt Git :

~~~bash
.venv/bin/python scripts/validation/demo_editorial_comparison.py \
  --output /tmp/clawfedora-r14-synthetic
.venv/bin/pytest -q tests/test_editorial_comparison_demo.py tests/test_editorial_comparison.py
~~~

Le script refuse une sortie dans le dépôt, une sortie déjà existante, un chemin lié ou une
source qui ne couvre pas exactement les briefs et sections attendus. La validation des chemins,
des conditions, des briefs et de toutes les sections précède toute création. La génération est
préparée dans un répertoire privé, copiée par descripteurs dans un staging privé du dossier
destination, puis publiée par renommage sans écrasement : une erreur ne publie pas de livraison
partielle. L'inventaire exact, les hashes et les octets de `report.json` sont comparés au rapport
calculé en mémoire avant le renommage puis sur la destination ; toute divergence refuse la
publication et le nettoyage retire les fichiers reconnus. Le dossier de sortie et ses
sous-dossiers sont en `0700`, les fichiers en `0600`. Choisir un nouveau chemin pour une nouvelle
exécution.

## Rapports produits

`report.json` porte le verdict `SYNTHETIC_R14_DEMONSTRATIONS_NOT_QUALIFIED` et référence
les empreintes des 56 fichiers produits dans les huit dossiers de paires. Chaque dossier
contient les entrées privées `conditions.json`, `baseline.md`, `candidate.md` et `pair.json`,
ainsi que :

- `prepared.json` : résultat de `prepare`, avec
  `PAIRED_COMPARISON_PREPARED_NOT_QUALIFIED` ;
- `review.json` : formulaire volontairement `NOT_EVALUATED` ;
- `evaluation.json` : résultat de `evaluate`, avec
  `DECLARED_REVIEW_INCOMPLETE`.

Les identifiants de révision `a` et `b` sont des fixtures synthétiques, pas des commits à
attester. Le rapport racine indique `actual_agent_outputs: false`,
`synthetic_commit_identifiers: true`, `conditions_attested: false`, `human_review: NOT_RUN`,
`native_review: NOT_RUN`, `editorial_score: null` et `publication_approved: false`.

## Limites

Cette démonstration ne lance aucun modèle, aucune recherche réseau et aucune publication.
Elle ne remplace ni les briefs inédits, ni les productions réelles avant/après, ni la revue
indépendante en aveugle, ni les lecteurs volontaires, ni la réception native R13. Les signaux
de révision ne jugent ni les faits ni la sémantique. H2e/H2f et les autres gates documentaires
restent distincts. Ne pas publier le dossier privé comme preuve de qualification R14.

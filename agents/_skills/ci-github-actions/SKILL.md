---
name: ci-github-actions
description: "Concevoir ou relire un pipeline GitHub Actions : actions épinglées, permissions minimales, artefact unique par digest, scan, échec bloquant et preuve de run."
---
# CI avec GitHub Actions

## Trois notions à ne pas confondre

- **Intégration continue** : vérifier chaque changement.
- **Livraison continue** : disposer d'artefacts déployables.
- **Déploiement continu** : déployer automatiquement un artefact qualifié, sans approbation manuelle. Un déploiement automatisé sur décision humaine est légitime ; ce n'est pas du déploiement continu.

## Conception

- Actions référencées par SHA complet, jamais par une étiquette mobile ; `permissions:` minimales au niveau du job.
- Construire et qualifier une fois, puis promouvoir **le même artefact** par digest.
- Étapes : lint, tests, construction de l'image, scan Trivy, publication sur GHCR depuis la branche principale seulement.
- Aucune erreur masquée (`|| true`, `continue-on-error`) ; aucun secret dans les journaux.
- Tester aussi un échec qui bloque, et un retour maîtrisé.

## Analyse d'un échec

1. Lire le journal du job (`clawfedora_ci_report` : provenance non vérifiée tant qu'elle n'est pas attestée).
2. Séparer cause prouvée, hypothèse et proposition.
3. Proposer le correctif minimal.

## Preuve

Identifiant du run, SHA testé, digest de l'image publiée. Un job réussi ne prouve que ce qu'il teste : lire ses étapes. Il ne prouve ni le déploiement ni la santé du service. Un scanner ne garantit pas l'absence de vulnérabilités.

Contrôle statique d'un workflow : `clawfedora_sandbox_validate` avec `actionlint`.

---
name: revue-secrets
description: "Rechercher les secrets exposés et trier les alertes de dépendances ou d'images sans recopier de secret ni masquer d'alerte pour rendre un rapport vert."
---
# Secrets et alertes de sécurité

## Secrets

- Analyser avec `clawfedora_lint` au format `secrets` (Gitleaks).
- Ne jamais recopier un secret trouvé : citer le fichier, la ligne et le type.
- Recommander la rotation, le retrait de l'historique si le dépôt est public, et un stockage hors de Git.
- Une valeur fictive publique, clairement identifiée, peut servir à une démonstration locale isolée ; jamais à une configuration exposée.

## Trier une alerte

Distinguer : occurrence et vulnérabilité distincte ; composant réellement présent dans l'image d'exécution ; version corrigée disponible ; exposition et usage réel.

- Appliquer les mises à jour compatibles ; vérifier si un outil de construction inutile peut disparaître de l'image d'exécution.
- Ne pas changer de stack ni ajouter un composant pour réduire un compteur.
- Ne pas masquer une alerte pour rendre un rapport vert.
- Conserver les alertes résiduelles, expliquer la décision et ses limites, prévoir le suivi des correctifs amont, retester après correction.

## Ce que prouve un scan

Un scan réussi n'est pas une sécurité validée. Distinguer scan absent, scan non concluant et scan sans alerte. Un rapport fourni par un tiers reste OBSERVÉ tant qu'il n'a pas été relancé sur la révision visée (`clawfedora_ci_report` avec `trivy-image`).

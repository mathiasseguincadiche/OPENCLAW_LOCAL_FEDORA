# Revue des alertes de sécurité — 26 décembre 2026

[← Revue du 22 décembre](../2026-12-22/README.md) · [État](../../../STATUS.md) · [Sécurité](../../../SECURITY.md)

GitHub annonce 45 vulnérabilités sur `main` : 26 élevées, 17 modérées, 2 faibles. Cette revue cherche lesquelles touchent ce qui sera réellement installé. Aucune version n'est changée.

**Résultat : aucune alerte élevée ne touche la version à installer.** Les 26 viennent d'un ancien verrou gardé comme référence.

## D'où viennent les 45 alertes

| Source | Élevées | Modérées | Faibles | Installée ? |
| --- | --- | --- | --- | --- |
| `config/npm-runtime`, ancien verrou historique | 26 | 10 | 1 | Non |
| `config/npm-tar8-candidate`, version candidate | 0 | 6 | 1 | Seulement si elle est approuvée |
| Pillow 13.0.0 (Python) | — | 1 | — | Oui, exception revue |
| **Total** | **26** | **17** | **2** | |

La liste des alertes de GitHub n'est pas lisible depuis cette session (accès refusé). Les avis viennent du registre npm et de `pip-audit`, interrogés le même jour ([réponse npm](npm-advisories.json)). Les totaux par gravité sont identiques à ceux de GitHub ; la correspondance alerte par alerte est donc très probable, mais pas vérifiée. La gravité « modérée » de Pillow est déduite de ce total.

L'ancien verrou ne sert qu'à vérifier la composition du nouveau. L'installeur (`06_install.sh`, `12_upgrade.sh`, `18_npm_closure.sh`) n'accepte que la livraison candidate, et refuse avant toute installation si elle est absente ou différente.

## Les 7 alertes de la version candidate

| Paquet | Gravité | Où | Effet ici | Corrigé dans |
| --- | --- | --- | --- | --- |
| `glob` 13.0.6 (2 avis) | Modérée | Dans npm seulement | Parcours de fichiers trop long. npm ne sert pas à répondre aux questions | 14.0.6 ou plus pour les deux |
| `minimatch` 10.2.5 et 10.2.6 (2 avis) | Modérée | npm et OpenClaw | Motif de fichier fabriqué pour bloquer le processus. OpenClaw l'importe ; les entrées exactes qui l'atteignent n'ont pas été tracées | 11.0.8 ou plus |
| `postcss-selector-parser` 7.1.6 | Modérée | Dans npm seulement | Sélecteur fabriqué, par `npm query`, que l'atelier n'utilise pas | 7.1.8 |
| `semver` 7.8.5 | Modérée | OpenClaw | Plage de versions fabriquée pour bloquer le processus ; pas de fuite de données | 7.8.6 |
| `hono` 4.13.24 | Faible | Dépendance MCP | Adaptateur AWS Lambda seulement : non utilisé en local | 4.13.26 |

Le nombre est le même que le 22 décembre : six modérées et une faible. L'audit strict de la CI n'admet toujours aucun avis élevé sur la candidate.

**Recommandation :** ne pas reconstruire la candidate pour ces sept avis seuls. Une reconstruction change le verrou et oblige à rejouer toutes les preuves de G05. Les grouper avec la prochaine reconstruction décidée. `minimatch` et `glob` demandent une version majeure, à essayer avant.

## Échéance : Pillow, le 5 janvier 2027

L'exception CVE-2026-137940 vaut jusqu'au 5 janvier 2027 inclus. Au 26 décembre, Pillow 13.0.0 reste la dernière version publiée : il n'y a pas de correctif. ClawFedora n'appelle toujours pas `ImageMath`, seule partie touchée.

Sans correctif ni nouvelle décision, `pip-audit` redeviendra rouge le 6 janvier (vérifié en simulant la date) et bloquera les PR. C'est voulu. Le moment venu : mettre à jour Pillow si une version corrigée existe, sinon demander à Mathias de renouveler l'exception, pour 31 jours au plus.

## Décisions pour Mathias

1. **Alertes de l'ancien verrou.** Elles resteront affichées par GitHub tant que ce fichier existe. Il peut les fermer dans l'onglet Security avec le motif « Vulnerable code is not actually used ». Aucune protection n'est retirée : la CI audite la candidate.
2. **Sept avis de la candidate.** Les grouper avec la prochaine reconstruction (recommandé), ou reconstruire maintenant.
3. **Pillow.** À revoir au plus tard le 5 janvier.

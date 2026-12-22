# Revue des avis de sécurité — 22 décembre 2026

[← Revue du 2 novembre](../2026-11-02/README.md) · [État](../../../STATUS.md) · [Sécurité](../../../SECURITY.md)

Des avis publics publiés après le dernier audit vert de `main` (21 décembre, `b51a4738`) font échouer les audits verrouillés. Rien n'a changé dans les verrous : les mêmes audits, rejoués sur l'arbre de `main`, échouent à l'identique. Résultats bruts : [pip-audit.json](pip-audit.json), [npm-candidate-bulk-response.json](npm-candidate-bulk-response.json).

## Python : pillow 13.0.0, CVE-2026-137940 — exception revue

| Élément | Constat |
| --- | --- |
| Avis | CVE-2026-137940 (GHSA-rr9w-vmjp-9cg9), non noté |
| Défaut | `PIL.ImageMath` : division et modulo entiers sans garde contre `INT32_MIN / -1`, qui déclenche une exception matérielle. Exploitable seulement par une application qui évalue une division ou un modulo `ImageMath` sur une image en mode `I` contrôlée (TIFF forgé) |
| Correctif amont | Aucun : 13.0.0 est la dernière version publiée sur PyPI |
| Usage dans ClawFedora | Aucun appel à `ImageMath` dans `src`, `scripts`, `tests` et `plugins` (recherche du 22 décembre). Pillow sert à ouvrir, convertir et redimensionner des images |
| Décision | Exception revue autorisée par Mathias, échéance **5 janvier 2027**, à retirer dès qu'une version corrigée est publiée ; une exception échue refait échouer l'audit. Active dans `config/dependency_audit_exceptions.json`. Les tests (`tests/test_dependency_audit.py`) n'admettent que cette exception Python, documentée et d'au plus 31 jours ; toute exception npm reste refusée (garde de quarantaine inchangé) |

## npm : candidat épinglé — non résolu, décision requise

L'audit strict du candidat (`ab3897bc…`) n'admet **aucune exception et aucun avis élevé** (politique en vigueur depuis #422). Les avis modérés sont signalés sans bloquer.

| Paquet | Gravité | Provenance | Correctif amont |
| --- | --- | --- | --- |
| `parse5` 8.0.1 | élevée (déni de service) | dépendance d'`openclaw` | 8.1.1 |
| `promzard` 4.0.0 | élevée (injection de code par les noms de propriétés) | embarqué dans npm 12.2.3, utilisé seulement par `npm init` (`init-package-json`) | aucun ; npm 12.2.3 est la dernière version |
| `glob` 13.0.6, `minimatch` 10.2.5/10.2.6, `semver` 7.8.5 | modérées | npm embarqué et `openclaw` | en partie |

Les jobs `npm-audit`, `npm-candidate-strict-audit`, `distribution-rebuild` et `native-openclaw` restent bloqués tant que l'une de ces voies n'est pas décidée :
- reconstruire le candidat : override `parse5` 8.1.1, et npm dérivé sans `promzard`. Nouveau verrou, puis requalification de toutes les preuves G05 ;
- admettre une exception datée sur `promzard`, ce qui change la politique « zéro exception » ;
- attendre une version de npm qui corrige ou retire `promzard`, et une version d'OpenClaw avec `parse5` corrigé.

Aucune de ces voies n'est engagée ici.

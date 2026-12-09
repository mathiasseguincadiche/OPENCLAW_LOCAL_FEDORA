# Historique de l'état du projet — 2026

> **Archive de conception 2026.** Ces références datées ont quitté [STATUS](../../../STATUS.md) le 9 décembre 2026 pour que l'état courant reste court. Elles décrivent des révisions passées : leurs chiffres ne qualifient ni les révisions suivantes ni le PC cible.

## Lignes retirées du tableau d'état

| Dimension | Statut | Preuve ou limite |
| --- | --- | --- |
| **Référence historique de CI après fusion de la PR #165** | Succès | [Commit `2cab2b3`](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/commit/2cab2b3860d08b31a6f95217c5fc2116829505e4), vérifié le 3 novembre : [dix jobs réussis](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/41573194535), 1 205 tests dans le job quality, couverture 86 %. Instantané daté, antérieur à la release 0.2.0 : consulter la CI du dernier commit avant de s’y fier. |
| **Contrôle local du 9 novembre 2026** | Vérifié, portée locale | `pytest -q` : 1 215 réussis, 4 ignorés ; `ruff check src tests scripts/validation plugins`, `mypy src` (78 fichiers), `shellcheck menu.sh scripts/linux/*.sh scripts/linux/lib/*.sh` et `clawfedora validate` sans erreur. Exécutés dans un conteneur Linux (Python 3.13), **pas sur Fedora 45 ni sur le PC cible**. |

## Consolidation documentaire Premium — 3 décembre 2026

Les lots A à I du [programme documentaire](../../../docs/DOCUMENTARY_CONSOLIDATION.md)
sont intégrés dans le périmètre logiciel. La
[PR #398](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/pull/398)
a passé ses 17 contrôles avant fusion. Le scénario Atlas I utilise les
moteurs et le collecteur pour sept supports, avec reçus et tests de
divergence ; son artefact CI est une preuve synthétique, non une
certification graphique. Consulter les contrôles du commit courant.

Le lot J reste NOT_RUN : la [réception Atlas](../../../docs/validation/EDITORIAL_ACCEPTANCE.md)
inclut les cas Office natifs, multiformat et revue humaine. C11/C12
restent à exécuter ; aucun déploiement réel n'est attesté.

## Référence historique du cycle InfraOps du 24 novembre 2026

Les PR #264 à #269 sont fusionnées. Le commit testé de la
[PR #269](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/pull/269)
est `93ee14c927c908662de26eb95148986a074a4bf5`, dont l'arborescence
est identique au commit de fusion `16a53309298e7da1849c8843cf0592c348d17096`.
[CI de la PR](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/45518354731) :
11 jobs réussis, 1 481 tests réussis, un ignoré, couverture 81 % ;
CodeQL et Dependency Review réussis. Aucun run du commit de fusion
n'était remonté au moment de cette revue. Ces chiffres décrivent cette
référence datée, pas les futures révisions.

Alignement OpsDesk V2, pédagogie, sandbox multi-validateurs, recette de
construction OCI, parcours natif et qualité documentaire sont intégrés.
La préparation des artefacts OCI, la construction réelle, les essais
matériels, la réception visuelle et le parcours OpsDesk restent à exécuter.
Suivre la [recette globale native](../../../docs/RECETTE_GLOBALE.md), sans imposer
Open WebUI ni modèle cloud. Le statut reste `NOT_END_TO_END_QUALIFIED`.

## Référence historique de CI du 23 novembre 2026

PR [#262](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/pull/262),
commit testé `f5b9fd4d6f368d95a85fd97b86a3912482e289a3`, fusion dans
`main` à `8eda2a1001d8e97ba16b5a80273f8db803dcfba5` :
15 contrôles réussis, 1 453 tests réussis, un ignoré, couverture 81 %
(job quality ; les chiffres ne concernent que cette référence).
Aucun résultat matériel réel. Les optimisations #250–#262, les discussions
natives, la maintenance et la recette consolidée sont intégrées. Voir
[RECETTE_GLOBALE](../../../docs/RECETTE_GLOBALE.md).

## Cycle FinOps historique

| Lot | PR | Résultat intégré |
| --- | --- | --- |
| 1 | [#196](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/pull/196) | Mesure des tokens et du cache |
| 2 | [#197](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/pull/197) | Deux modèles cloud et plafond global |
| 3 | [#198](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/pull/198) | Routage et enveloppes par modèle |
| 4 | [#199](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/pull/199) | Contexte compact et provenance |
| 5 | [#200](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/pull/200) | Prompts et guide d'outils dédupliqués |
| 6 | [#201](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/pull/201) | Prévalidation des audits et intégrité |

La [recette FinOps historique](../../../docs/validation/FINOPS.md) conserve les vérifications du profil cloud de l’époque. La migration [#240](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/pull/240) a retiré OpenRouter et introduit le duo local Qwen–Ornith. L’adoption de Gemma a suivi dans la [#297](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/pull/297). Les [guides de compatibilité WebUI](../../../docs/OPENWEBUI_NATIVE_PROJECT_FOLDERS.md) et les [anciennes listes de contrôle](../../../docs/RECEPTION_ETAPE3.md) restent consultables.

[← État actuel](../../../STATUS.md) · [Archives 2026](README.md)

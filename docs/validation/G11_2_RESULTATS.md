
[← Matrice G11](G11_MATRICE_QUALIFICATION.md) · [Guide du dossier de changement](../G11_CHANGEMENT.md) · [Résultats G11-1B](G11_1B_RESULTATS.md) · [Index des validations](README.md)

# G11-2 — Dossier de changement : résultats et limites

**Date :** 27 décembre 2026  
**Base :** `4fa4abf15257ad9ffca3aa0bb9e14452a03d89a2` (PR #603 fusionnée)  
**Branche :** `vibe/g11-2-dossier-changement-08ecb8`  
**Environnement :** conteneur Linux, Python 3.12.14, données temporaires synthétiques et clone OpsDesk en lecture seule  
**Verdict recommandé :** `GO_CHANGE_DOSSIER_WITH_RESERVATIONS`, soumis au contre-audit de ChatGPT et à la décision exclusive de Mathias.

Ce verdict ne déclare ni fusion, ni réception Fedora, ni trajet OpenClaw réel réussi. Les réserves et cases ouvertes restent ci-dessous. Le SHA exact de la tête et les checks GitHub sont ceux affichés par la PR ; ils ne sont pas recopiés dans ce fichier pour éviter une auto-référence de commit et ne doivent jamais être déduits d'un ancien run.

## 1. Objectifs et réalisation

G11-2 ajoute le dossier local qui conserve les conséquences du moteur G11-1B, les décisions humaines et leur contexte, la reprise et la clôture. Sont implémentés :

- le schéma officiel de la section 10, dans `src/clawfedora/change_dossier.py` ;
- les fichiers privés `context/changes/`, la carte `context/documentary-map.json`, l'état `context/change-state.json` et les instantanés de livraison ;
- les écritures atomiques synchronisées, le verrou local, la migration avec original conservé et le refus d'un schéma plus récent ;
- les états et transitions officiels, les reports, les réserves, les clôtures normale/avec réserves/exceptionnelle limitée et l'abandon ;
- la comparaison du contexte de chaque décision, sans utiliser le SHA global comme raccourci ;
- l'analyse après `COMPLETE`, après `github_refresh` approuvé, et le rattrapage par `/projet`, `/reprise` et `/changement` ;
- la déduplication, la complétion livraison puis commit identique, et le commit de dépôt connu porté par une livraison ;
- la commande native unique `/changement`, la pagination, le détail et la lecture Mentor sans pouvoir de décision ;
- l'invalidation par destination lorsqu'une information est fournie, sans annuler les autres destinations ;
- l'export privé vérifié, l'import limité au même dépôt, le recalcul des dossiers ouverts et la conservation en lecture seule des dossiers clos importés ;
- le marquage `NOT_CHECKED_AFTER_RESTORE` et le recalcul après restauration, sans publication distante.

G11-3 et G11-4 ne sont pas commencés. Aucune mission de mise à jour, publication automatique, approbation groupée, base de données, dépendance, surveillance ou nouveau service n'a été ajouté.

## 2. Matrice des scénarios

`PASS` ci-dessous signifie uniquement la partie logicielle `S` démontrée par le test nommé. `C` est le trajet dans OpenClaw 2026.12.21 isolé ; le harnais Node du plugin ne suffit pas à le déclarer réussi. `P` est la réception physique. « — » signifie que la matrice ne demande pas cette partie.

| N° | Preuve logicielle principale | S | C | P / réserve |
| --- | --- | --- | --- | --- |
| 20 | `test_s20_restart_is_read_only_and_s22_abandon_keeps_history` | PASS | — | P `NOT_RUN` : coupure réelle |
| 22 | même test, abandon motivé et lecture seule | PASS | — | — |
| 27 | `test_s27_project_without_map_uses_observed_links_and_shows_coverage` | PASS | — | — |
| 31 | `test_official_schema_round_trip_and_project_isolation`, `test_two_projects_two_roles_never_mix` | PASS | `NOT_RUN` | Isolation logicielle démontrée |
| 34 | `test_s34_s55_difference_voulue_survives_independent_change_but_not_contradiction` | PASS | — | — |
| 35 | `test_read_error_is_named_and_blocks_closure` | PASS | — | `READ_ERROR` simulé, pas un disque réel |
| 36 | `test_closure_refuses_open_lines_and_distinguishes_reserves` | PASS | — | — |
| 38 | `test_s38_status_shows_next_action_and_last_known_remote_date` | **PARTIAL** | — | État/date PASS ; expiration des approbations de publication à requalifier en G11-4 |
| 39 | `test_backup_restore_preserves_dossier_but_marks_destinations_and_context_to_recheck` | PASS | — | Historique et octets du dossier conservés |
| 44 | `test_postgresql_17_to_18_reopens_only_the_dependent_decision`, `test_destination_change_is_isolated_and_blocks_closure` | **PARTIAL** | — | Contexte PASS ; codes d'approbation G11-4 non implémentés |
| 49 | `test_postgresql_17_to_18_reopens_only_the_dependent_decision` | PASS | — | « 17 → 18 » conservé |
| 50 | `test_s50_document_change_alone_reopens_verification` | PASS | — | — |
| 51 | `test_s51_source_and_document_together_keep_one_contradiction_first` | PASS | — | Une ligne, contradiction puis motif de document |
| 52 | `test_s52_ten_independent_decisions_survive_an_unrelated_commit` | PASS | — | Dix décisions identiques |
| 53 | `test_s53_two_declared_rules_are_invalidated_independently`, `test_s53_value_context_ignores_file_hash` | PASS | — | Deux règles et valeur inchangée |
| 54 | `test_s54_rule_digest_change_reopens_only_its_line` | PASS | — | Autre règle préservée |
| 55 | `test_s34_s55_difference_voulue_survives_independent_change_but_not_contradiction` | PASS | — | Ancien accord conservé |
| 56 | `test_s56_source_return_reopens_accepted_reserve_and_manual_return_is_refused` | PASS | `NOT_RUN` | Faux retour de source, pas Notion réel |
| 57 | `test_s57_new_reference_after_closure_preserves_closed_bytes_and_carries_context` | PASS | — | Dossier clos identique à l'octet |
| 59 | `test_return_from_17_to_16_compares_with_the_last_decision` | PASS | — | Comparaison à la dernière décision |
| 60 | `test_s60_dependency_removed_and_added_are_explained` | PASS | — | Motifs ajoutés dans le dossier, moteur mesuré inchangé |
| 61 | `test_scenario_a_validated_delivery_closes_and_reloads_after_restart` | PASS | `NOT_RUN` | Transition et packaging simulés autour des vrais hooks d'analyse |
| 62 | `test_delivery_with_identical_technical_content_records_reference_without_dossier` | PASS | — | Zéro dossier |
| 63 | `test_analysis_failure_keeps_delivery_complete_and_reprise_recovers_once`, `test_analysis_lock_failure_is_visible_and_recoverable` | PASS | — | P `NOT_RUN` : coupure réelle |
| 64 | `test_delivery_then_identical_commit_completes_one_reference` | PASS | — | Un seul dossier |
| 65 | `test_unvalidated_delivery_is_never_analysed` | PASS | — | Aucune analyse avant `COMPLETE` |
| 67 | `test_uncommitted_changes_are_explicitly_out_of_scope` | PASS | — | Nombre affiché, fichiers exclus |
| 68 | `test_closure_refuses_open_lines_and_distinguishes_reserves`, `test_strict_rule_and_incomplete_analysis_block_closure` | PASS | — | Réserve distincte de vérification |
| 69 | `test_open_import_recalculates_context_and_preserves_the_old_decision`, `test_backup_restore_preserves_dossier_but_marks_destinations_and_context_to_recheck` | PASS | — | P `NOT_RUN` : autre disque |
| 70 | `test_legacy_migration_preserves_the_original`, `test_newer_schema_is_refused_without_touching_the_file`, `test_incompatible_newer_tampered_and_non_portable_exports_are_refused` | PASS | — | Original conservé |
| 74 | `test_s74_command_paginates_and_explains_without_a_model`, `test_change_command_separates_reading_mentor_and_human_writes` | PASS | `NOT_RUN` | Clarté humaine à juger |

Les scénarios 38 et 44 restent donc partiellement ouverts pour leurs approbations de publication, qui appartiennent à G11-4. Aucun faux mécanisme de code d'approbation n'a été ajouté pour les cocher.

## 3. Scénarios de bout en bout

| Scénario | Étapes démontrées | Preuves |
| --- | --- | --- |
| **A — Modification technique normale** | Projet temporaire, configuration et documentation, valeur 16 → 17, livraison `COMPLETE`, dossier et conséquence, décisions, clôture, relecture après redémarrage simulé | `test_scenario_a_validated_delivery_closes_and_reloads_after_restart` |
| **B — Décision périmée** | Vérification pour 17, source 18, document inchangé, réouverture, ancienne décision conservée, conséquence indépendante valide | `test_postgresql_17_to_18_reopens_only_the_dependent_decision` |
| **C — Interruption** | Livraison validée, fichier rendu absent pendant l'analyse, analyse due, reprise, rattrapage, absence de doublon | `test_analysis_failure_keeps_delivery_complete_and_reprise_recovers_once` |
| **D — Source indisponible** | `NON_VERIFIABLE`, refus de clôture, réserve autorisée, retour de source et réexamen | `test_s56_source_return_reopens_accepted_reserve_and_manual_return_is_refused`, `test_closure_refuses_open_lines_and_distinguishes_reserves`, `test_exceptional_closure_never_hides_a_report_but_can_record_a_reserve` |
| **E — Sauvegarde et restauration** | Décisions et historique, vraie archive puis restauration dans un autre emplacement, import/export, isolation et fraîcheur distante | `test_backup_restore_preserves_dossier_but_marks_destinations_and_context_to_recheck`, `test_private_export_import_preserves_closed_history_and_refuses_another_repository`, `test_open_import_recalculates_context_and_preserves_the_old_decision` |

## 4. Contrôles et preuves

| Contrôle | Environnement | Résultat | Preuve | SHA |
| --- | --- | --- | --- | --- |
| Tests dédiés G11-2 | Python 3.12.14 local | **66 passed** | six fichiers `tests/test_change_*.py` | base `4fa4abf…` + diff G11-2 |
| Campagne ciblée de non-régression | Python 3.12.14 local | **523 passed** | document impact, G11, missions, projets, livraison, sauvegarde, plugin et nouveaux tests | idem |
| `make validate` | Local | **PASS**, `CONTRACT_RESULT=PASS` | sortie de commande | idem |
| `make lint` | Local | **PASS** | Ruff ; mypy : 248 fichiers | idem |
| `make docs` | Local | **39 passed** | liens, exactitude, contrat et navigation | idem |
| `make test` | Local | **interrompu par la limite de 570 s à environ 60 %** | couverture consolidée non obtenue ; un échec documentaire identifié puis corrigé | idem |
| Suite Python complète par groupes | Local, six groupes alphabétiques | **5242 passed, 21 skipped, 0 failed** | A–B 270/11 ; C–D 1266/1 ; E–H 923/4 ; I–L 380/1 ; M–P 1700/2 ; Q–Z 703/2 (réussites/skips) | idem |
| `make shellcheck` | Local | **partiellement exécuté** | `bash -n` PASS ; `shellcheck: not found`, code 127 | idem |
| `make native-schema` | Local | **NOT_RUN** | CLI OpenClaw absent | idem |
| `make native-tools` | Local | **NOT_RUN** | CLI OpenClaw épinglé absent | idem |
| `make native-prompt` | Local | **NOT_RUN** | CLI OpenClaw absent | idem |
| Mesure G11-1B | Clone OpsDesk en lecture seule | **résultats fonctionnels identiques** | commande de mesure ci-dessous | idem |

La suite complète a été exécutée par groupes après l'interruption de `make test` : 5242 réussites, 21 tests ignorés et aucun échec. Les skips sont les dépendances facultatives absentes, navigateurs réservés à la CI, systemd ou privilèges root ; ils ne sont pas transformés en réussites. La couverture consolidée reste à obtenir en CI sur le SHA final. Une interruption de commande n'est pas comptée comme une réussite.

### Commande de mesure G11-1B rejouée

```bash
CLONE_OPSDESK=/chemin/vers/le/clone/OpsDesk
PYTHONPATH=src .venv/bin/python scripts/validation/g11_mesure.py mesurer \
  --reference tests/fixtures/g11-1/reference.json --controles \
  --opsdesk "$CLONE_OPSDESK" > /tmp/g11-2-g11-1b.json
```

Le jeu figé conserve le SHA-256 `4894801b3ac0e8dd844d5071bda94c4bd948190b7b9715984ac1d3c6b2e7aa52`. Le jeu réservé n'a pas été ouvert.

| Indicateur | Publié G11-1B | Rejoué G11-2 |
| --- | --- | --- |
| Cas exécutés | 54 | 54 |
| Documents du corpus | 2 077 | 2 075 disponibles + 2 indisponibles |
| Documents lus | 1 930 | 1 930 |
| Conséquences obligatoires principales | 101/138, 73,2 % | 101/138, 73,19 % |
| Précision principale | 110/136, 80,9 % | 110/136, 80,88 % |
| Contradictions déterministes | 10/10 | 10/10 |
| Relations déclarées | 18/18 | 18/18 |
| Documents ignorés silencieusement | 0 | 0 |
| Rappel OpsDesk | 12/35 | 12/35, 34,29 % |
| Précision OpsDesk | 14/31, 45,2 % | 14/31, 45,16 % |
| Liste secondaire | 28 suggestions, dont 2 obligatoires | 24 non concernées + 2 obligatoires + 2 possibles |
| Listes réunies | 114/164, environ 69,5 % | 114/164, 69,51 % |

Les différences binaires avec `campagne-g11-1b.json` sont limitées aux durées, à la commande, à la date, à l'environnement et aux empreintes de moteur. Python local est 3.12.14 contre 3.13.18 pour la publication ; la durée locale de 7,673 s contre 2,415 s ne doit donc pas être attribuée au seul changement de code. `document_impact.py`, `document_signals.py` et `document_states.py` ont conservé leurs empreintes publiées. `github_document_coherence.py` change uniquement pour accepter le champ additif `depends_on: "value"` ; les mesures fonctionnelles sont inchangées.

## 5. Anomalies rencontrées et corrections

| ID | Priorité | Problème | Preuve | Correction | Test | État |
| --- | --- | --- | --- | --- | --- | --- |
| G11-2-01 | P1 | Une préparation de livraison en échec n'était pas réessayée par `/reprise` | Manifeste absent puis ajouté | Réessai conditionné à `COMPLETE`, erreur effacée seulement après succès | `test_missing_manifest_is_visible_and_retried_by_reprise` | Corrigé |
| G11-2-02 | P1 | Le commit initial pouvait être rejoué comme plus récent après une livraison | Reprise après livraison | Métadonnée `repository_commit` et comparaison à la référence connue | tests livraison/reprise et déduplication | Corrigé |
| G11-2-03 | P1 | `ACCEPTE_NON_VERIFIE` ne conservait pas sa disponibilité non vérifiable | Retour de source | Disponibilité conservée et invalidation au retour | `test_s56_source_return_reopens_accepted_reserve_and_manual_return_is_refused` | Corrigé |
| G11-2-04 | P1 | Report rouvert trop tôt et `PROPOSE` validé par un booléen | Revue des transitions | Échéance obligatoire ; `PROPOSE` refusé en G11-2 | `test_transitions_justifications_reports_and_closed_read_only` | Corrigé |
| G11-2-05 | P1 | La clôture exceptionnelle pouvait masquer un report ou une décision périmée | Revue de clôture | Exception limitée aux `NON_VERIFIABLE`, avec preuve et réserves | `test_exceptional_closure_never_hides_a_report_but_can_record_a_reserve` | Corrigé |
| G11-2-06 | P1 | Import/restauration sans recalcul ou avec fraîcheur distante trompeuse | Tests de portabilité | `context_stale`, recalcul et `NOT_CHECKED_AFTER_*` | quatre tests `test_change_portability.py` | Corrigé |
| G11-2-07 | P1 | Écriture JSON sans `fsync` et mode appliqué après remplacement | Revue de persistance | Mode sur le temporaire, `fsync` fichier puis répertoire | `test_mode_failure_happens_before_replacing_the_previous_file` | Corrigé |
| G11-2-08 | P2 | Destination modifiée non distinguée des autres | Scénario de destination | Invalidation par destination et blocage de clôture | `test_destination_change_is_isolated_and_blocks_closure` | Corrigé |
| G11-2-09 | P2 | Motifs de document modifié et dépendances ajoutées/retirées absents du dossier | Scénarios 51 et 60 | Suppléments dans `change_dossier`, sans modifier le moteur mesuré | tests 51 et 60 + mesure G11-1B | Corrigé |
| G11-2-10 | P2 | `/changement` absent du guide des commandes | `test_every_native_command_is_in_the_guide` | Guide dédié et fiche mise à jour | test de consolidation et `make docs` | Corrigé |
| G11-2-11 | P2 | Le contrôle des droits attendait encore 32 commandes | `test_every_command_asks_for_a_right_that_the_daily_identity_holds` | Compte porté à 33, scopes inchangés | groupe M–P rejoué : 1700 passed, 2 skipped | Corrigé |
| G11-2-12 | P1 | Une majuscule pouvait contourner le gate d'écriture de `/changement` | Revue du plugin | Expression insensible à la casse | `test_change_command_separates_reading_mentor_and_human_writes` | Corrigé |
| G11-2-13 | P1 | La dernière décision close était choisie par nom de fichier | Revue de reprise après plusieurs clôtures | Tri par date de clôture puis identifiant | `test_latest_closed_decision_uses_closure_date_not_filename` | Corrigé |
| G11-2-14 | P1 | L'agrégat du manifeste et les liens d'import n'étaient pas assez vérifiés | Revue d'intégrité | Recalcul de l'agrégat, taille des fichiers et liens d'import validés | tests manifeste, taille et `test_import_rejects_an_analysis_linked_to_a_missing_dossier` | Corrigé |

## 6. Cases d'acceptation

- [x] Schéma officiel, persistance atomique, décisions conservées et isolation démontrée.
- [x] Livraisons `COMPLETE`, actualisations approuvées, analyse due et interruption récupérable.
- [x] Doublons évités, changements successifs et référence livraison/commit gérés.
- [x] Décisions périmées rouvertes ; décisions indépendantes préservées.
- [x] Reports visibles, réserves distinguées, clôture injustifiée refusée et dossiers clos préservés.
- [x] Sauvegarde/restauration logicielle, export/import et recalcul testés.
- [x] `/changement` utilisable dans le harnais natif ; fonctionnement déterministe sans modèle.
- [x] Résultats G11-1B préservés ; aucune publication distante automatique ni nouveau droit ajoutée.
- [ ] **Parties OpenClaw réel `C`** : CLI épinglé absent localement ; harnais Node seulement.
- [ ] **Scénarios 38 et 44, approbations de publication** : appartiennent à G11-4.
- [x] **Contrôles documentaires finaux** : 39 tests réussis.
- [x] **Suite Python complète locale** : 5242 réussites, 21 skips, aucun échec par groupes.
- [ ] **Checks GitHub du dernier SHA** : à relever sur la PR, jamais déduits d'un ancien commit.
- [ ] **Réception physique `P`** : Fedora, B580, coupure réelle, autre disque et vrais comptes `NOT_RUN`.

## 7. Limites et suite

Le moteur conserve ses limites publiées : le progrès vient principalement des cas synthétiques et la généralisation sur OpsDesk reste insuffisante (`12/35`, précision `45,2 %`). Une suggestion reste une suggestion, un document non lu n'est pas conforme et l'absence de suggestion ne prouve rien.

L'export n'est pas une copie complète du dépôt : le projet cible doit avoir les références locales compatibles. Une référence manquante reste une erreur visible. Les destinations distantes ne sont jamais reconfirmées par une copie locale.

G11-3 pourra traiter les missions de mise à jour après validation et fusion de G11-2. G11-4 traitera les divergences, publications et approbations. G11-5A rejouera toute la qualification logicielle, y compris le jeu réservé qui est resté fermé ici. G11-5B et les essais N01 à N16 resteront pour la fin, avec Mathias.


[← Matrice G11](G11_MATRICE_QUALIFICATION.md) · [Guide du dossier de changement](../G11_CHANGEMENT.md) · [Résultats G11-1B](G11_1B_RESULTATS.md) · [Index des validations](README.md)

# G11-2 — Dossier de changement : résultats et limites

- **Date :** 27 décembre 2026, second audit le 28 décembre 2026
- **Base :** `4fa4abf15257ad9ffca3aa0bb9e14452a03d89a2` (PR #603 fusionnée)
- **Branche :** `vibe/g11-2-dossier-changement-08ecb8`
- **Environnement :** conteneur Linux, Python 3.12.14, données temporaires synthétiques et clone OpsDesk en lecture seule

**Verdict recommandé :** `GO_CHANGE_DOSSIER_WITH_RESERVATIONS`, soumis au contre-audit de ChatGPT et à la décision exclusive de Mathias.

Les sections 1 à 8 décrivent le travail du 27 décembre, jusqu'à `0dc939c8`. Elles sont conservées. La [section 9](#9-second-audit-du-28-décembre-2026) décrit le second audit, ses corrections et ce qui reste ouvert : en cas de différence, elle l'emporte.

Ce verdict ne déclare ni fusion, ni réception Fedora. Les contrôles OpenClaw réels sont distingués du harnais Node et ne sont attribués qu'au workflow du SHA exact considéré. Les réserves et cases ouvertes restent ci-dessous. Les jalons de code sont nommés avec leurs preuves datées ; la tête documentaire finale et ses checks sont ceux affichés par la PR et ne doivent jamais être déduits d'un ancien run.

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

Le contre-audit CA-604 a ensuite ajouté les blocages de clôture liés au suivi du dépôt, la comparaison des entrées documentaires locales à commit identique, la vérification effective des preuves d’audit, la distinction clôture possible/effective, la conservation des réserves dans les vues globales et l’identification dossier/conséquence dans les listes.

G11-3 et G11-4 ne sont pas commencés. Aucune mission de mise à jour, publication automatique, approbation groupée, base de données, dépendance, surveillance ou nouveau service n'a été ajouté.

## 2. Matrice des scénarios

`PASS` ci-dessous signifie uniquement la partie logicielle `S` démontrée par le test nommé. `C` est le trajet dans OpenClaw 2026.12.21 isolé ; le harnais Node du plugin ne suffit pas à le déclarer réussi. `P` est la réception physique. « — » signifie que la matrice ne demande pas cette partie.

| N° | Preuve logicielle principale | S | C | P / réserve |
| --- | --- | --- | --- | --- |
| 20 | `test_s20_restart_is_read_only_and_s22_abandon_keeps_history` | PASS | — | P `NOT_RUN` : coupure réelle |
| 22 | même test, abandon motivé et lecture seule | PASS | — | — |
| 27 | `test_s27_project_without_map_uses_observed_links_and_shows_coverage` | PASS | — | — |
| 31 | `test_official_schema_round_trip_and_project_isolation`, `test_two_projects_two_roles_never_mix` | PASS | PASS (section 9) | Deux projets, mêmes fichiers et mêmes numéros de ligne, joués dans OpenClaw réel |
| 34 | `test_s34_s55_difference_voulue_survives_independent_change_but_not_contradiction` | PASS | — | — |
| 35 | `test_read_error_is_named_and_blocks_closure` | PASS | — | `READ_ERROR` simulé, pas un disque réel |
| 36 | `test_closure_refuses_open_lines_and_distinguishes_reserves` | PASS | — | — |
| 38 | `test_s38_status_shows_next_action_and_last_known_remote_date`, `test_ca_604_01_restore_and_lock_race_are_linearizable` | **PARTIAL** | — | État/date/reprise PASS ; expiration des approbations de publication transférée explicitement à G11-4 |
| 39 | `test_backup_restore_preserves_dossier_but_marks_destinations_and_context_to_recheck` | PASS | — | Historique et octets du dossier conservés |
| 44 | `test_postgresql_17_to_18_reopens_only_the_dependent_decision`, `test_destination_change_is_isolated_and_blocks_closure`, tests `test_ca_604_02_*` | **PARTIAL** | — | Contexte local et règles à commit identique PASS ; annulation des codes d'approbation transférée explicitement à G11-4 |
| 49 | `test_postgresql_17_to_18_reopens_only_the_dependent_decision` | PASS | — | « 17 → 18 » conservé |
| 50 | `test_s50_document_change_alone_reopens_verification` | PASS | — | — |
| 51 | `test_s51_source_and_document_together_keep_one_contradiction_first` | PASS | — | Une ligne, contradiction puis motif de document |
| 52 | `test_s52_ten_independent_decisions_survive_an_unrelated_commit` | PASS | — | Dix décisions identiques |
| 53 | `test_s53_two_declared_rules_are_invalidated_independently`, `test_s53_value_context_ignores_file_hash` | PASS | — | Deux règles et valeur inchangée |
| 54 | `test_s54_rule_digest_change_reopens_only_its_line` | PASS | — | Autre règle préservée |
| 55 | `test_s34_s55_difference_voulue_survives_independent_change_but_not_contradiction` | PASS | — | Ancien accord conservé |
| 56 | `test_s56_source_return_reopens_accepted_reserve_and_manual_return_is_refused` | PASS | PASS (section 9) | Faux retour de source, pas Notion réel |
| 57 | `test_s57_new_reference_after_closure_preserves_closed_bytes_and_carries_context` | PASS | — | Dossier clos identique à l'octet |
| 59 | `test_return_from_17_to_16_compares_with_the_last_decision` | PASS | — | Comparaison à la dernière décision |
| 60 | `test_s60_dependency_removed_and_added_are_explained` | PASS | — | Motifs ajoutés dans le dossier, moteur mesuré inchangé |
| 61 | `test_scenario_a_validated_delivery_closes_and_reloads_after_restart` | PASS | **PARTIAL** (section 9) | S : vrai paquet et vraie transition dans `test_journey_a_…`. C : l'analyse d'une livraison validée est faite par OpenClaw réel, mais `/livrer` puis `/approuver` n'y ont pas été enchaînés |
| 62 | `test_delivery_with_identical_technical_content_records_reference_without_dossier` | PASS | — | Zéro dossier |
| 63 | `test_analysis_failure_keeps_delivery_complete_and_reprise_recovers_once`, `test_analysis_lock_failure_is_visible_and_recoverable` | PASS | — | P `NOT_RUN` : coupure réelle |
| 64 | `test_delivery_then_identical_commit_completes_one_reference` | PASS | — | Un seul dossier |
| 65 | `test_unvalidated_delivery_is_never_analysed` | PASS | — | Aucune analyse avant `COMPLETE` |
| 67 | `test_uncommitted_changes_are_explicitly_out_of_scope` | PASS | — | Nombre affiché, fichiers exclus |
| 68 | `test_closure_refuses_open_lines_and_distinguishes_reserves`, `test_strict_rule_and_incomplete_analysis_block_closure` | PASS | — | Réserve distincte de vérification |
| 69 | `test_open_import_recalculates_context_and_preserves_the_old_decision`, `test_backup_restore_preserves_dossier_but_marks_destinations_and_context_to_recheck` | PASS | — | P `NOT_RUN` : autre disque |
| 70 | `test_legacy_migration_preserves_the_original`, `test_newer_schema_is_refused_without_touching_the_file`, `test_incompatible_newer_tampered_and_non_portable_exports_are_refused` | PASS | — | Original conservé |
| 74 | `test_s74_command_paginates_and_explains_without_a_model`, `test_change_command_separates_reading_mentor_and_human_writes` | PASS | **PARTIAL** | `etat`, `liste` et refus du gate d'écriture PASS dans OpenClaw réel, puis les six réponses (section 9) ; la clarté reste à juger par Mathias |

Les scénarios 38 et 44 restent donc partiellement ouverts pour leurs approbations de publication, qui appartiennent à G11-4. Aucun faux mécanisme de code d'approbation n'a été ajouté pour les cocher.

Le jalon de code `8cf88b4ae6391ed1c51927ed3e8dd73cb9548200` a fait l'objet du run natif [52129365297](https://github.com/mathiasseguincadiche/OPENCLAW_LOCAL_FEDORA/actions/runs/52129365297) avec OpenClaw 2026.12.21 et Node 24. GitHub a testé le commit de merge technique `df9a3b193394222bb4b79a78923efe1b21544ec2`, dont les parents sont la base `4fa4abf…` et ce jalon. Les preuves `NATIVE_SCHEMA=PASS`, `NATIVE_COMMAND_REGISTRATION=PASS count=33 changement=read`, `NATIVE_CHANGE_READ=PASS status=list write_gate=refused`, `NATIVE_ROLE_ISOLATION=PASS`, `PROMPT_SIZE=PASS` et `TERMINATION_CONTRACT=PASS scenarios=15` sont relevées dans ce run. Elles ne démontrent pas les trajets C complets des scénarios 31, 56 et 61, ni les six réponses du scénario 74. Le runner signale par ailleurs que Node 24.22.3 est sous le niveau de correctif de sécurité recommandé ; aucune mise à jour hors lot n'a été effectuée.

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
| Tests dédiés G11-2 après CA-604 | Python 3.12.14 local | **83 passed** | sept fichiers `tests/test_change_*.py`, dont 16 reproducteurs CA-604 et un durcissement d'identifiant CodeQL | jalon de code `8cf88b4…` |
| Campagne ciblée initiale de non-régression | Python 3.12.14 local | **523 passed** | document impact, G11, missions, projets, livraison, sauvegarde, plugin et nouveaux tests | SHA initial `2aa0468…` |
| Campagne ciblée élargie après CA-604 | Python 3.12.14 local | **422 passed** | G11-2, sessions/projets, reprise, missions, intégrations natives, cycle de vie, sauvegarde et CLI projets | jalon de code `8cf88b4…` |
| `make validate` | Local | **PASS**, `CONTRACT_RESULT=PASS` | sortie de commande | idem |
| `make lint` | Local | **PASS** | Ruff ; mypy : 248 fichiers | idem |
| `make docs` | Local | **39 passed** | liens, exactitude, contrat et navigation | idem |
| `make test` | Local | **interrompu par la limite de 570 s à environ 60 %** | couverture consolidée non obtenue ; un échec documentaire identifié puis corrigé | idem |
| Suite Python complète par groupes après CA-604 | Local, six groupes alphabétiques | **5261 passed, 21 skipped, 0 failed** | A–B 270/11 ; C–D 1283/1 ; E–H 923/4 ; I–L 380/1 ; M–P 1702/2 ; Q–Z 703/2 (réussites/skips) | jalon de code `8cf88b4…` |
| `make shellcheck` | Local puis CI du jalon | **local partiel, CI PASS** | `bash -n` PASS puis `shellcheck: not found`, code 127 localement ; job CI `shellcheck` réussi | jalon de code `8cf88b4…` |
| `make native-schema` | Local | **NOT_RUN** | CLI OpenClaw absent | idem |
| `make native-tools` | Local | **NOT_RUN** | CLI OpenClaw épinglé absent | idem |
| `make native-prompt` | Local | **NOT_RUN** | CLI OpenClaw absent ; Node local 22.24.0 inférieur au prérequis Node 24 | idem |
| Workflow natif initial | CI GitHub, archive OpenClaw 2026.12.21 et Node 24 | **PASS sur le SHA initial** | run 52088051350 : schéma, toolkit, prompt et terminaison ; 18 checks réussis et un `main only` ignoré sur l'ensemble de la PR | `2aa0468f38cb10bcd912f4200f298d30a25a40d5` |
| Contrôle natif `/changement` étendu | CI GitHub, OpenClaw 2026.12.21 et Node 24 | **PASS sur le jalon de code** | run 52129365297 sur le merge technique `df9a3b…`, parents `4fa4abf…` et `8cf88b4…` : 33 commandes, `etat`, `liste`, scopes et refus du gate d'écriture | `8cf88b4ae6391ed1c51927ed3e8dd73cb9548200` |
| Check CodeQL séparé et rollup du jalon | GitHub Advanced Security et cinq workflows | **PASS : 19 réussites, 1 skip `main only`, 0 échec** | check `161192632722` sans annotation ; runs 52129365297, 52129365396, 52129365397, 52129365301 et 52129365383 ; PR `CLEAN` | `8cf88b4ae6391ed1c51927ed3e8dd73cb9548200` |
| Archive OpenClaw approuvée | Téléchargement local pour inspection, sans installation | **SHA-512 conforme** | `config/install_artifact_integrity.json` ; paquet 2026.12.21, Node `>=24.16 <25 || >=26.1` | archive épinglée |
| Tests G11-1A/B et moteur documentaire | Python 3.12.14 local | **152 passed** | `test_g11_mesure.py`, `test_g11_reference.py`, `test_document_impact.py`, `test_github_document_coherence.py` | diff CA-604 |
| Mesure G11-1B | Clone OpsDesk en lecture seule | **résultats fonctionnels identiques** | commande de mesure ci-dessous ; 54 cas et empreinte de référence inchangée | diff CA-604 |
| Comparaison des campagnes G11-1B | Script officiel `comparer-campagnes` | **regression=false**, `perdues=[]`, `reculees=[]` | sortie JSON de la commande pendant la campagne ; rappel et précision identiques | diff CA-604 |

La suite complète a été exécutée par groupes après l'interruption initiale de `make test` puis rejouée après CA-604 et les corrections CodeQL : **5261 réussites, 21 tests ignorés et aucun échec** sur le jalon `8cf88b4`. Les skips sont les dépendances facultatives absentes, navigateurs réservés à la CI, systemd ou privilèges root ; ils ne sont pas transformés en réussites. La couverture consolidée reste à obtenir en CI sur le SHA final. Une interruption de commande n'est pas comptée comme une réussite.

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

La comparaison CA-604 avec `campagne-g11-1b.json` retourne `regression: false`, `perdues: []` et `reculees: []`. Les différences binaires sont limitées aux durées, à la commande, à la date, à l'environnement et aux empreintes de moteur. Le rejeu CA-604 a pris 372,161 s hors processus, principalement pour reconstruire l'historique Git dans ce sandbox ; le total moteur mesuré est 8,268844 s. Ces durées ne sont pas comparées comme une régression de code. `document_impact.py`, `document_signals.py` et `document_states.py` ont conservé leurs empreintes publiées. `github_document_coherence.py` change uniquement pour accepter le champ additif `depends_on: "value"` ; les mesures fonctionnelles sont inchangées.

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
| G11-2-11 | P2 | Le contrôle des droits attendait encore 32 commandes | `test_every_command_asks_for_a_right_that_the_daily_identity_holds` | Compte porté à 33, scopes inchangés | groupe M–P rejoué : 1702 passed, 2 skipped | Corrigé |
| G11-2-12 | P1 | Une majuscule pouvait contourner le gate d'écriture de `/changement` | Revue du plugin | Expression insensible à la casse | `test_change_command_separates_reading_mentor_and_human_writes` | Corrigé |
| G11-2-13 | P1 | La dernière décision close était choisie par nom de fichier | Revue de reprise après plusieurs clôtures | Tri par date de clôture puis identifiant | `test_latest_closed_decision_uses_closure_date_not_filename` | Corrigé |
| G11-2-14 | P1 | L'agrégat du manifeste et les liens d'import n'étaient pas assez vérifiés | Revue d'intégrité | Recalcul de l'agrégat, taille des fichiers et liens d'import validés | tests manifeste, taille et `test_import_rejects_an_analysis_linked_to_a_missing_dossier` | Corrigé |
| G11-2-15 | P1 | Le nouveau `fsync` de répertoire utilisait un chemin tainté ; une garde imbriquée avait aussi fait apparaître la promotion historique comme une ligne nouvelle dans le diff | Checks CodeQL séparés `161060299269`, `161178266251` et `161183701651` ; reproduction locale avec CodeQL 2.27.7 et la requête `py/path-injection` | Le fichier temporaire est normalisé, confiné positivement sous le parent visé et son parent exact est ouvert avant promotion. Les lignes historiques `replace` et `unlink` redeviennent du contexte inchangé. Aucun contrôle n'est désactivé | `test_directory_fsync_uses_the_staged_files_parent`, `test_directory_fsync_refuses_a_divergent_staged_file`, requête CodeQL locale et check final `161192632722` sans annotation | Corrigé sur `8cf88b4` ; 19 checks réussis et un skip `main only` |

## 6. Traitement du contre-audit CA-604

Les reproducteurs initiaux de CA-604-01 à CA-604-03 ont produit **4 échecs sur 4 tests** avant correction : clôture acceptée avec suivi en attente, `DUPLICATE` à règle locale modifiée, et deux familles de preuves invalides acceptées. La revue du diff a ensuite produit **2 échecs supplémentaires** sur le départ ignoré et le `NO_PENDING` du hook, corrigés avec leurs tests. Les tests ci-dessous sont dans `tests/test_change_counter_audit.py` ; les fixtures déjà existantes ont seulement été complétées avec une vraie preuve liée lorsqu'elles exerçaient une clôture exceptionnelle.

| ID | Constat et cause technique | Reproduction | Correction | Test de non-régression | Résultat et réserves |
| --- | --- | --- | --- | --- | --- |
| **CA-604-01 — P1** | **Confirmé.** `close_dossier()` calculait seulement les lignes du dossier et ignorait `pending`, `last_error`, `project_error` et `context_stale`. | Dossier traité puis référence en attente, erreur, restauration ; témoin avec dépôt indépendant | `_project_closure()` ajoute les blocages du même dépôt ; clôture, inspection et statut partagent ce calcul sous le verrou. Une exception ne peut pas masquer ces blocages | `test_ca_604_01_pending_failed_and_stale_analyses_block_only_their_repository`, `test_ca_604_01_restore_and_lock_race_are_linearizable` | **Corrigé.** Le témoin indépendant reste closable ; la course est sérialisée. Le dépôt indépendant n'est pas bloqué |
| **CA-604-02 — P1** | **Confirmé.** `analyse_project()`, `catch_up()`, `prepare_reference()` et `prepare_delivery()` pouvaient retourner `DUPLICATE` avant de comparer la carte locale. | Même commit avec règle modifiée ; suppression, ajout, retour, reprise, livraison et mapping identiques | `_documentary_inputs()` inclut règles normalisées et `delivery_paths` ; les chemins manuels, reprise et livraison préparent une analyse si cette empreinte change. Le départ est également comparé ; un pending identique n'est pas réécrit, le hook retourne le vrai `DUPLICATE` et la fraîcheur GitHub n'avance pas pour un changement local. Une erreur force une tentative, tandis qu'un `last_analysis` strictement identique permet `DUPLICATE_RECOVERED` sans réécrire le dossier | tests `test_ca_604_02_*` : doublon sans réécriture, modification/suppression/addition/retour, décision indépendante, reprise et livraison | **Corrigé.** Les décisions pertinentes rouvrent, les indépendantes restent valides. Aucune publication distante ajoutée |
| **CA-604-03 — P1** | **Confirmé.** Une chaîne de chemin satisfaisait les exigences de preuve sans lecture ni liaison. | Absence, chemin inexistant, fichier vide/sans rapport, autre projet, ancienne référence, contenu modifié, reviewer non indépendant ; témoin valide | `_verify_audit_proof()` exige le rapport d'audit existant `PASS` de `auditeur-qualite`, la liaison canonique `change_dossier`, l'inventaire scellé et les hashes. `PROPOSE → VERIFIE` reste refusé en G11-2. Une preuve ordinaire est explicitement déclarative | tests `test_ca_604_03_*`, dont preuve valide et import `PORTED_NOT_RECHECKED_AFTER_IMPORT` | **Corrigé avec limite explicite.** Tant qu'un rapport lié n'existe pas, la clôture structurante/exceptionnelle est refusée. Aucun faux auditeur G11-3 |
| **CA-604-04 — P2** | **Confirmé.** `closure_status()` retournait `CLOS` avant l'écriture de `closed`. | Dossier ouvert mais traitable, puis clôture effective | `state` reste `OUVERT` ; `closure_possible` et `closable` indiquent seulement la possibilité. `CLOS*` exige `closed`. L'exception mineure automatique est préservée | `test_ca_604_04_closable_is_not_closed_before_the_human_write` | **Corrigé.** Affichage avant/après distinct |
| **CA-604-05 — P2** | **Confirmé.** Le statut global pouvait agréger des réserves en `CLOS` et `fully_verified` ignorait la clôture effective. | Projet avec dossier vérifié, réservé, abandonné et ouvert | État global `CLOS_AVEC_RESERVES` ou `PARTIEL` selon le cas ; réserves et `fully_verified` propagés à `/changement`, `/projet`, `/reprise`, Mentor et exports | `test_ca_604_05_global_views_preserve_reserves_and_abandonment` | **Corrigé.** Une réserve ou un abandon interdit le verdict global intégralement vérifié |
| **CA-604-06 — P2** | **Confirmé.** La liste agrégeait `i-01` sans identifiant de dossier. | Deux dossiers ouverts contenant chacun `i-01`, détail et décision | Lignes triées et préfixées `ID_DOSSIER / i-01`, pagination stable, détail et décision conservant le dossier | `test_ca_604_06_list_detail_and_decision_keep_dossier_identity` | **Corrigé.** Aucune nouvelle commande |
| **CA-604-07 — maintenabilité** | **Confirmé comme risque de maintenance, pas comme défaut fonctionnel.** Le module dépasse 2 600 lignes et 100 fonctions ; `analyse_states()` et `import_project()` sont les plus complexes. | Revue AST des responsabilités et des 20 fonctions les plus longues, dépendances et tests | Pas de découpage artificiel dans cette PR : interface publique stable, correctifs locaux et caractérisation existante. Extraction future à évaluer séparément entre schéma/persistance, analyse/réconciliation, présentation/commandes et portabilité, avec tests de comportement | Campagne G11-2 et non-régression complète | **Recommandation documentée, pas de refonte non autorisée.** Ce point reste à reconsidérer après G11-4 |

## 7. Cases d'acceptation

- [x] Schéma officiel, persistance atomique, décisions conservées et isolation démontrée.
- [x] Livraisons `COMPLETE`, actualisations approuvées, analyse due et interruption récupérable.
- [x] Doublons évités, changements successifs et référence livraison/commit gérés.
- [x] Décisions périmées rouvertes ; décisions indépendantes préservées.
- [x] Reports visibles, réserves distinguées, clôture injustifiée refusée et dossiers clos préservés.
- [x] Sauvegarde/restauration logicielle, export/import et recalcul testés.
- [x] `/changement` utilisable dans le harnais natif ; fonctionnement déterministe sans modèle.
- [x] Résultats G11-1B préservés ; aucune publication distante automatique ni nouveau droit ajoutée.
- [x] **Contrôles OpenClaw réels du jalon de code** : run 52129365297 PASS sur le merge technique `df9a3b…` de `8cf88b4…` ; exécution directe locale toujours `NOT_RUN` (CLI absent et Node 22). Les trajets C non couverts restent ouverts dans la matrice.
- [ ] **Scénarios 38 et 44, approbations de publication** : appartiennent à G11-4 ; le scénario 74 reste aussi `C PARTIAL` pour ses six réponses et sa clarté humaine.
- [x] **Contrôles documentaires du jalon** : 39 tests réussis.
- [x] **Suite Python complète locale après CA-604 et corrections CodeQL** : 5261 réussites, 21 skips, aucun échec par groupes sur `8cf88b4`.
- [x] **Checks GitHub du jalon de code `8cf88b4`** : 19 réussites, un skip `main only`, aucun échec, check CodeQL séparé compris. Tout head documentaire ultérieur doit être vérifié séparément dans la PR, sans héritage automatique.
- [ ] **Réception physique `P`** : Fedora, B580, coupure réelle, autre disque et vrais comptes `NOT_RUN`.

## 8. Limites et suite

Le moteur conserve ses limites publiées : le progrès vient principalement des cas synthétiques et la généralisation sur OpsDesk reste insuffisante (`12/35`, précision `45,2 %`). Une suggestion reste une suggestion, un document non lu n'est pas conforme et l'absence de suggestion ne prouve rien.

L'export n'est pas une copie complète du dépôt : le projet cible doit avoir les références locales compatibles. Une référence manquante reste une erreur visible. Les destinations distantes ne sont jamais reconfirmées par une copie locale.

G11-3 pourra traiter les missions de mise à jour après validation et fusion de G11-2. G11-4 traitera les divergences, publications et approbations. G11-5A rejouera toute la qualification logicielle, y compris le jeu réservé qui est resté fermé ici. G11-5B et les essais N01 à N16 resteront pour la fin, avec Mathias.

## 9. Second audit du 28 décembre 2026

**Nature.** Audit indépendant du travail du 27 décembre. Les corrections qui en sortent n'ont, elles, pas encore été contre-auditées : leur auteur est aussi celui de l'audit.

**Méthode.** Chaque soupçon a d'abord été reproduit sur le code `0dc939c8`, sans rien modifier. Les 59 nouveaux tests, joués sur ce code, donnent **54 échecs et 5 réussites** ; sur le code corrigé, 59 réussites. Quelques échecs viennent seulement d'un nouveau texte ou d'un nouveau champ attendu ; les défauts eux-mêmes sont décrits ci-dessous.

### Verdict sur les constats CA-604

| ID | Avant ce second audit | Jugement |
| --- | --- | --- |
| CA-604-01 | Analyse en attente, en erreur ou à recalculer : clôture refusée | Correction confirmée, mais incomplète : voir CA-604-08 |
| CA-604-02 | Règles locales comparées à commit identique | Confirmée. Trois trous restaient : 02, 04 et 05 ci-dessous |
| CA-604-03 | Preuve d'audit liée et relue | Confirmée. Aucun mécanisme G11-3 fictif trouvé |
| CA-604-04 | Clôture possible distinguée de la clôture faite | Confirmée |
| CA-604-05 | Réserves visibles partout | Confirmée, sauf une réserve levée qui restait comptée : 08 |
| CA-604-06 | Ligne préfixée par son dossier | Confirmée dans la liste, pas dans les réserves du projet (`i-01` seul). Corrigé |
| CA-604-07 | Module long, pas de découpage | D'accord : voir « Maintenabilité » |
| CA-604-08 — P1 | Clôture acceptée après modification de la carte | **Confirmé et corrigé** |
| CA-604-09 — P2 | `can_close` vrai pour un dossier déjà clos | **Confirmé et corrigé** : `can_close` et `closable` ont le même sens |

**CA-604-08.** Avant de clore, ClawFedora compare maintenant la carte actuelle à celle de la dernière analyse, et le dernier commit connu à celui qui a été analysé. Le contrôle est refait juste avant l'écriture. Il est local, sans réseau ni modèle. `etat`, `cloture`, la vue Mentor et `/reprise` donnent la même réponse, avec la raison et la commande à lancer. Un dossier déjà clos ne change pas.

Le compte annoncé de 16 tests de contre-audit est exact ; un dix-septième concerne CodeQL.

### Défauts supplémentaires

| ID | Priorité | Problème reproduit | Correction | Test |
| --- | --- | --- | --- | --- |
| CLAUDE-604-01 | P1 | Après une analyse en échec, le commit suivant repartait trop loin : les changements du premier étaient perdus sans trace | L'analyse repart toujours de la dernière référence vraiment analysée | `test_claude_604_01_*` |
| CLAUDE-604-02 | P1 | Restauration ou règle modifiée après une livraison : le contenu livré était oublié, des décisions valables tombaient | Le recalcul garde l'instantané livré | `test_claude_604_02_*` |
| CLAUDE-604-03 | P1 | Dossier clos, puis publication du même contenu : erreur permanente, projet « analyse due » pour toujours | La référence avance, le dossier clos n'est pas touché | `test_claude_604_03_*` |
| CLAUDE-604-04 | P1 | Une règle ajoutée au même commit ne créait jamais sa ligne | La règle nouvelle est appliquée aux changements déjà dans le dossier | `test_claude_604_04_*` |
| CLAUDE-604-05 | P1 | Règle devenue stricte ou retirée : la ligne gardait l'ancien caractère | Le caractère strict suit la règle actuelle | `test_claude_604_05_*` |
| CLAUDE-604-06 | P2 | Les règles du contrat du dépôt n'entraient pas dans le contexte des décisions | Elles y entrent, comme les règles privées | `test_claude_604_06_*` |
| CLAUDE-604-07 | P2 | `depends_on: "value"` n'avait aucun effet : le fichier n'était jamais suivi | Fichier suivi par défaut, valeur seule si c'est déclaré (contrat §10) | `test_claude_604_07_*` |
| CLAUDE-604-08 | P2 | Une réserve restait comptée après sa vérification dans un autre dossier | Elle tombe à la clôture du dossier qui la vérifie. Première version trop large : voir CA-604-10 | `test_claude_604_08_*` |
| CLAUDE-604-09 | P2 | Une différence voulue ouvrait un dossier à chaque commit sans rapport | Rappelée, mais seule elle n'ouvre plus rien | `test_claude_604_09_*` |
| CLAUDE-604-10 | P2 | Projet sans dépôt GitHub : « analyse due » permanente après livraison | Dit clairement, sans erreur | `test_claude_604_10_*` |
| CLAUDE-604-11 | P2 | Une apostrophe dans la raison faisait refuser la commande | Seul le guillemet double groupe des mots ; `vérifié` est accepté | `test_claude_604_11_*` |
| CLAUDE-604-12 | P2 | Export refusé si une valeur ou une raison citait `/etc` ou `/var` | Seuls les dossiers personnels ou temporaires sont refusés, avec le nom du champ | `test_claude_604_12_*` |
| CLAUDE-604-13 | P2 | `VERIFIE` accepté sur un document absent ; « non vérifiable » effacé par un commit sans rapport | Refusé ; conservé | `test_claude_604_13_*` |
| CLAUDE-604-14 | P2 | Un seul état abîmé bloquait toute la restauration | Ce projet est signalé, les autres sont restaurés | `test_claude_604_14_*` |
| CLAUDE-604-15 | P2 | Un dossier illisible rendait `/projet` inutilisable | L'erreur est affichée, le projet reste accessible | `test_claude_604_15_*` |
| CLAUDE-604-16 | P2 | Le dossier ouvert pouvait être caché derrière trois dossiers clos | L'ouvert d'abord, puis les clos récents | `test_claude_604_16_*` |
| CLAUDE-604-17 | P2 | « activé » → « désactivé » : pris pour une faute de frappe, clos automatiquement | N'est plus une correction mineure | `test_claude_604_17_*` |
| CLAUDE-604-18 | P2 | Une page citant plus de 100 fichiers modifiés bloquait l'analyse | Limites portées à 1 000 raisons et 5 000 changements ; toute coupe d'affichage est dite | `test_claude_604_18_*` |
| CLAUDE-604-19 | P3 | Erreur système brute quand le projet n'a aucun dossier | Message clair | `test_claude_604_19_*` |
| CLAUDE-604-20 | P2 | Aucun moyen de changer le niveau, prévu au contrat §15 | `/changement niveau` | `test_claude_604_20_*` |
| CLAUDE-604-21 | P2 | Reconduction de plusieurs lignes absente, prévue au contrat §15 | Lignes nommées une par une, une raison, 20 au plus. Refusé si une ligne vient d'une règle ou d'un lien, sauf même décision à reconduire ; refusé en structurant. Ce n'est pas l'approbation groupée de G11-4 | `test_claude_604_21_*` |
| CLAUDE-604-22 | P3 | Report accepté avec une date passée | Date future exigée | `test_claude_604_22_*` |
| CLAUDE-604-23 | P2 | Fichier livré sans emplacement : sa décision tombait à chaque commit | Décision gardée | `test_claude_604_23_*` |
| CLAUDE-604-24 | P3 | Projet analysé sans conséquence affiché `INCONNU` ; source non lue affichée `CLOS` | États du contrat §27 : `CLOS`, ou `PARTIEL` si une source connue n'a pas été lue | `test_claude_604_24_*` |

L'affichage a aussi été réécrit : `detail` répond à six questions en phrases, sans JSON ; `etat` dit ce qui a changé, ce qui reste et la commande suivante.

### Tests existants modifiés

Aucun test n'a été retiré. Sept endroits ont changé, parce que leur attente décrivait un défaut ou un ancien texte :

- `closure_status(...)["can_close"]` après clôture : attendu faux (CA-604-09) ;
- réserves du projet attendues avec leur dossier (CA-604-06), deux vérifications et un affichage ;
- texte « Dossier clos. » suivi du commit et des documents non lus (contrat §15) ;
- première ligne de la vue Mentor cherchée par son numéro, car l'ordre a changé ;
- règles d'essai écrites dans la carte du projet, comme en usage réel, et empreinte de règles réelle au lieu de `ccc…`.

### Parcours complets

| Parcours | Test |
| --- | --- |
| A — mission réelle jusqu'au paquet, dossier, clôture, puis publication du même contenu | `test_journey_a_*` |
| B — 17 → 18, décision périmée, décision indépendante gardée | `test_journey_b_*` |
| C — panne puis arrêt, plusieurs commits, un seul dossier | `test_journey_c_*` |
| D — nouvelle dépendance au même commit, clôture refusée, recalcul, clôture | `test_journey_d_*` |
| E — réserve, puis source revenue | `test_claude_604_08_*` |
| F — sauvegarde et restauration ailleurs | `test_journey_f_*` |
| G — deux projets, mêmes fichiers et mêmes numéros | `test_journey_g_*` |

Le parcours A utilise les vraies fonctions d'analyse, de plan, d'audit et de paquet. Seules les réponses du modèle et le téléchargement GitHub sont simulés.

### Contrôles

| Contrôle | Environnement | Résultat |
| --- | --- | --- |
| Suite Python complète, en huit parties | Local, Python 3.13 | 5 318 réussites, 23 ignorés, 0 échec ; couverture du module 83 %, du projet 85 % |
| Ruff, mypy | Local | PASS, 248 fichiers source |
| Tests G11-2, G11-1, missions et conversations, rejoués sur le code publié | Local, Python 3.13 | 452 réussites |
| Tests G11-2 et conversations | Local, Python 3.12 | 232 réussites |
| `make validate`, `make docs` | Local | PASS ; 39 réussites |
| `make shellcheck` | Local, ShellCheck 0.9.0 | Échec sur des remarques déjà présentes dans `main` ; le job de la CI, avec une autre version, fait foi |
| OpenClaw 2026.12.21, archive approuvée, réseau coupé | Local, Node 24.22.3 | `NATIVE_SCHEMA=PASS`, `NATIVE_ROLE_ISOLATION=PASS`, `NATIVE_COMMAND_REGISTRATION=PASS count=33`, `NATIVE_CHANGE_JOURNEYS=PASS scenarios=31,56,61,74 delivery=prepared`, `PROMPT_SIZE=PASS` |
| Mesure G11-1B | Local, clone OpsDesk en lecture seule | Aucune régression ; seules les durées et l'environnement diffèrent |

Le code de ces relevés est celui du commit qui ajoute cette section. Les contrôles GitHub du dernier commit sont ceux affichés par la PR.

### Quelles clôtures fonctionnent aujourd'hui ?

| Clôture | Aujourd'hui |
| --- | --- |
| Mineure, automatique | Oui |
| Normale | Oui |
| Avec réserves acceptées | Oui |
| Abandon | Oui |
| Structurante | **Non** : elle exige un audit lié au dossier, que rien ne produit avant G11-3 |
| Exceptionnelle | **Non**, pour la même raison |

ClawFedora l'affiche sur le dossier concerné. Le refus est voulu.

### Reste ouvert

| ID | Priorité | Sujet | Proposition |
| --- | --- | --- | --- |
| CLAUDE-604-25 | P2 | Le contrat (§14) prévoit une commande OpenClaw pour actualiser un dépôt. Elle n'existe pas : il faut `clawfedora-github-refresh` dans un terminal | Décision de Mathias : petit lot séparé, ou G11-4A avec les autres accès réseau |
| CLAUDE-604-26 | P3 | Le niveau `structurant` n'est jamais proposé automatiquement | Avec G11-3, quand l'audit correspondant existera |
| CLAUDE-604-27 | P3 | Un écart de plus de 500 fichiers est refusé par le moteur, et le projet reste « analyse due » | Actualiser par étapes ; sinon décider d'un nouveau point de départ |
| CLAUDE-604-28 | P3 | Les instantanés de livraison ne sont jamais nettoyés ; aucun clone ne peut être déclaré pour compter les fichiers non commités | À traiter après usage réel |

Une règle ajoutée après la clôture ne relit pas les anciens changements. Un projet lié à plusieurs dépôts ne peut pas analyser une livraison : l'erreur est affichée.

### Maintenabilité

`change_dossier.py` compte environ 3 270 lignes. C'est trop pour un seul fichier à long terme, mais ce n'est pas un défaut de fonctionnement. Le découper dans cette PR mêlerait déplacement et corrections, et rendrait le contre-audit difficile. Recommandation : un lot séparé, sans changement de comportement, avant G11-3, en trois fichiers : stockage et format, analyse et références, commande et affichage. Décision de Mathias.

## 10. CA-604-10 — réserve levée sans vérification (28 décembre 2026)

**Confirmé.** ChatGPT a trouvé ce défaut en relisant `241370715ea91b31b043c4ca0ebe8d8f68435011`. Il venait de la correction CLAUDE-604-08.

**Contrat (§15).** « Une réserve reste comptée au niveau du projet jusqu'à ce qu'un nouveau dossier la vérifie. » Le contrat n'est pas modifié.

**Cause.** `_live_reserves()` retirait la réserve dès qu'un dossier plus récent était clos avec une ligne sur le même document, quelle que soit la décision.

| Nouveau dossier | Avant | Maintenant |
| --- | --- | --- |
| Clos, `SANS_OBJET` | **Réserve perdue** | Réserve gardée |
| Clos, `DIFFERENCE_VOULUE` | **Réserve perdue** | Réserve gardée |
| Clos, `VERIFIE` | Levée | Levée |
| Clos, `ACCEPTE_NON_VERIFIE` | Remplacée par la nouvelle | Remplacée par la nouvelle |
| Abandonné, même avec une ligne vérifiée | Gardée | Gardée |
| Encore ouvert, même avec une ligne vérifiée | Gardée | Gardée |

Les six cas sont contrôlés dans le calcul, `status()`, `render_status()` et la vue Mentor. `/reprise` nomme maintenant aussi les réserves.

**Rapprochement.** Le même chemin ne suffit plus. La ligne doit rappeler cette réserve (`reserve_from`, déjà présent dans le format), ou porter tous ses motifs dans le même dépôt. Une vérification faite pour un autre motif ne compte pas.

**Deux conséquences traitées**, sans quoi une réserve gardée serait restée sans issue :

- le dossier suivant rappelle toute réserve non levée, même si la dernière décision était `SANS_OBJET` ou venait d'un dossier abandonné ;
- si le document a été déplacé à l’identique, même après la clôture, la réserve suit son nouveau chemin. Un déplacement avec modification n’est pas suivi avec certitude : la réserve reste alors à l’ancien chemin, visible.

**Tests.** `test_ca_604_10_*` : 18. Sur l'ancien code, 12 échouent et 6 réussissent.

| Contrôle local | Résultat |
| --- | --- |
| Suite complète, Python 3.13, huit parties | 5 337 réussites, 23 ignorés, 0 échec |
| Tests G11-2 et conversations, Python 3.12 | 251 réussites |
| Ruff, mypy, `make validate`, `make docs` | PASS |
| OpenClaw 2026.12.21 réel, réseau coupé | Un premier essai, lancé en même temps que huit suites de tests, s'est arrêté sur « Outil refusé » après les trajets de changement. Relancé seul : PASS. La surcharge est l'explication probable, non démontrée |

Le moteur d'analyse G11-1B n'est pas touché : sa mesure n'a pas été rejouée.

**Limites.** Une réserve seule n'ouvre pas de dossier : elle attend le prochain changement utile. Après une différence voulue inchangée, la ligne ne se rouvre que si le document ou sa source change, comme le veut le contrat.

### Points acceptés comme réserves par Mathias

| Point | Décision |
| --- | --- |
| CLAUDE-604-25 | Actualisation GitHub depuis OpenClaw, au plus tard dans G11-4A |
| CLAUDE-604-26 | Proposition du niveau structurant dans G11-3, avec les audits réellement disponibles |
| CLAUDE-604-27 | Limite de 500 fichiers acceptée pour la V1. L'écran dit « plus de 500 fichiers modifiés » et reste `ANALYSE_DUE` : `test_claude_604_27_*` |
| CLAUDE-604-28 | Copies de livraison et fichiers non commités : à réexaminer à la consolidation finale |
| Découpage de `change_dossier.py` | Après G11-4. Cette décision remplace la recommandation de la section 9 |

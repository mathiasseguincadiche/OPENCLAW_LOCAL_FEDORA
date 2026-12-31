# PR 614 — contrôle `surfaces` : ancienne et nouvelle distribution

Audit de développement, **non indépendant**. Modèles simulés, sans réseau, données fictives.

## Conditions

Même machine, en même temps : Node 24.22.3, OpenClaw 2026.12.21, code ClawFedora du commit `704d30dc9608a0724ccd2ef83230a8a853a16ac3`, même version du contrôle, dossiers d'état séparés. Seul `config/` change : celui de `main` (`905226bb`) pour l'ancienne distribution (verrou `821d45e4…`), celui de la PR pour la nouvelle (verrou `d4e4a6a6…`).

Relevés : [ancienne](../../validation/evidence-npm-2026-12-31/surfaces-ancien-candidat.json) (SHA-256 `7354bdc73e0439d957c9e5f790fe59f53abb1f058c4e779d40fc866885548304`), [nouvelle](../../validation/evidence-npm-2026-12-31/surfaces-nouveau-candidat.json) (SHA-256 `d25bf30bbb47f429c0d0e0acb8e64026de946129ee85f0b174ebf11f53b3058f`).

**Résultat : `SURFACES=PASS`, 32/32 pour chacune, sans différence.** Même résultat au passage précédent (commit `4da50e25`), et dans la CI GitHub sur la distribution qu'elle a reconstruite elle-même.

Versions réellement chargées, relevées dans les processus d'OpenClaw en marche (cinq façons de poser une question, puis démarrage au repos) :

| | Ancienne | Nouvelle |
| --- | --- | --- |
| `ws` | 8.23.0 | **8.23.4** |
| Compression d'OpenClaw branchée sur `ws` | chargée | chargée, même module |
| Copies de `ws` fondues dans `playwright-core` et `chrome-devtools-mcp` | jamais chargées | jamais chargées |
| `glob` | non chargé par OpenClaw | non chargé par OpenClaw ; vérifié à part avec npm |

## Les 32 vérifications

« Premier passage » : essais du 31 décembre faits sur un banc défectueux. Ils sont gardés ici parce qu'ils ont échoué ; ils ne prouvent rien sur les distributions.

| Vérification | Premier passage, ancienne | Premier passage, nouvelle | Ancienne distribution | Nouvelle distribution | Différence | Cause de l'échec du premier passage |
| --- | --- | --- | --- | --- | --- | --- |
| `ca573_04_concurrent_foreign_request_refused` | PASS | PASS | PASS | PASS | aucune | — |
| `ca573_04_orphan_record_after_gateway_restart_admits_nothing` | FAIL | FAIL | PASS | PASS | aucune | SURF-614-03 : espace de processus sans init |
| `ca573_05_disconnect_before_headers_stopped_and_attested` | PASS | PASS | PASS | PASS | aucune | — |
| `ca573_05_gateway_crash_mid_request_attested` | PASS | PASS | PASS | PASS | aucune | — |
| `ca573_05_one_generation_at_a_time` | PASS | PASS | PASS | PASS | aucune | — |
| `ca573_06_bypass_configurations_refused` | PASS | PASS | PASS | PASS | aucune | — |
| `ca573_06_generations_reach_ollama_only_through_gate` | PASS | PASS | PASS | PASS | aucune | — |
| `ca573_06_runtime_patch_refused_at_next_turn` | PASS | PASS | PASS | PASS | aucune | — |
| `cleanup_complete` | PASS | PASS | PASS | PASS | aucune | — |
| `config_neutralisations_valid` | PASS | PASS | PASS | PASS | aucune | — |
| `daily_admin_methods_refused_without_effect` | PASS | PASS | PASS | PASS | aucune | — |
| `daily_chat_witness_admitted` | PASS | PASS | PASS | PASS | aucune | — |
| `daily_slash_config_without_effect` | PASS | PASS | PASS | PASS | aucune | — |
| `gate_admits_hooked_turns_witness` | PASS | FAIL | PASS | PASS | aucune | SURF-614-02 : liens physiques |
| `gate_down_fails_closed` | PASS | PASS | PASS | PASS | aucune | — |
| `gate_fail_closed_every_toolkit_failure` | PASS | PASS | PASS | PASS | aucune | — |
| `gate_refuses_unadmitted_local_callers` | PASS | PASS | PASS | PASS | aucune | — |
| `guard_accepts_production_gateway` | PASS | PASS | PASS | PASS | aucune | — |
| `guard_offline_no_network` | PASS | FAIL | PASS | PASS | aucune | SURF-614-01 : liens physiques |
| `guard_refuses_visible_hook_failures` | PASS | FAIL | PASS | PASS | aucune | SURF-614-02 : liens physiques |
| `link_favicons_guard_in_shipped_code` | PASS | PASS | PASS | PASS | aucune | — |
| `method_table_read_from_candidate` | PASS | PASS | PASS | PASS | aucune | — |
| `no_external_host_from_browser` | PASS | PASS | PASS | PASS | aucune | — |
| `no_silent_local_pairing_with_witness` | PASS | PASS | PASS | PASS | aucune | — |
| `r03_browser_narrowing_not_durable_observed` | PASS | PASS | PASS | PASS | aucune | — |
| `refusal_explicit_to_user` | PASS | PASS | PASS | PASS | aucune | — |
| `side_inferences_of_the_gateway_serialized_during_a_turn` | PASS | PASS | PASS | PASS | aucune | — |
| `startup_offline_without_model_catalog` | FAIL | FAIL | PASS | PASS | aucune | SURF-614-01 : mémoire comptée comme pleine |
| `templates_disabled_with_witness` | PASS | PASS | PASS | PASS | aucune | — |
| `terminal_disabled_with_witness` | PASS | PASS | PASS | PASS | aucune | — |
| `ungated_control_fails_open_upstream` | PASS | PASS | PASS | PASS | aucune | — |
| `upstream_plugin_feed_at_startup_observed` | FAIL | FAIL | PASS | PASS | aucune | SURF-614-01 : mémoire comptée comme pleine ; liens physiques pour la nouvelle |

## Causes démontrées

### SURF-614-01 — contact réseau au démarrage

- **Attendu** : un seul contact, `clawhub.ai` (déjà connu et bloqué par la garde). **Obtenu** : aucun contact, ou `registry.npmjs.org`.
- **`clawhub.ai` absent.** OpenClaw saute ce préchargement quand il juge la mémoire pleine. Le conteneur d'essai est limité à 14 Go et comptait 7 à 8 Go de cache de fichiers comme mémoire occupée. Expérience croisée : cache plein, aucun contact ; cache vidé, `clawhub.ai`. Identique sur les deux distributions.
- **`registry.npmjs.org`.** Vu seulement quand l'installation avait des liens physiques (voir SURF-614-02) : OpenClaw refuse alors le greffon officiel installé et interroge npm à son sujet. Aucun contact de ce type sur une installation saine.
- La destination attendue par le contrôle **n'a pas été changée**.

### SURF-614-02 — questions légitimes refusées

- **Attendu** : les questions avec contrôle visible passent. **Obtenu** : refusées dans le profil `toolkit-not-allowed`.
- Une copie de l'installation avait été faite par liens physiques (`cp -al`) pendant l'essai. OpenClaw refuse un greffon lié ainsi (`path must not be hardlinked`) : les outils ClawFedora ne se chargent pas, et la porte refuse. Copie supprimée : les questions passent.
- L'ancienne distribution n'avait pas été copiée : elle seule passait. C'est ce qui faisait croire à une régression.

### SURF-614-03 — message différent après redémarrage

- **Attendu** : « détenteur du tour disparu ». **Obtenu** : « verrou worker non tenu par le tour admis ».
- Le lanceur d'essai isolait aussi les processus (`unshare --pid`) sans init pour ramasser les morts : le processus disparu restait visible. Expérience croisée sur les deux distributions : avec cet isolement, second message ; sans, message attendu.
- **Dans les quatre cas la demande est refusée (400), n'atteint pas Ollama, et la reprise fonctionne.** La protection n'a jamais cédé. ClawFedora n'utilise nulle part cet isolement.

### Un autre piège du banc : deux contrôles à la fois

`check_native_remote.py`, `check_native_changes.py` et `check_native_missions.py` cherchent leurs tâches de fond sur toute la machine. Lancés en même temps, l'un voit la tâche de l'autre et échoue sur `cleanup_complete`. Ils se lancent donc l'un après l'autre. Ce défaut peut créer un faux échec, jamais une fausse réussite.

## Corrections

| Fichier | Changement |
| --- | --- |
| `scripts/validation/probe_native_surfaces.py` | Refuse de démarrer sur une installation à liens physiques ou sans ramassage des processus morts (jusqu'à 15 s d'attente : certains inits ne ramassent que toutes les 2 s) |
| `scripts/validation/check_native_surfaces.py` | Signale une mémoire pleine ; le verdict reste `FAIL` |
| `scripts/validation/check_native_remote.py` | Fichier témoin absent : `FAIL` clair au lieu d'une erreur Python |
| `.github/workflows/npm-tar8-distribution-rebuild.yml` | Les 32 vérifications tournent dans la CI sur le candidat reconstruit, et bloquent `native-openclaw` |

**Aucune attente n'a été changée, aucun code de production modifié.** Écarté : accepter `registry.npmjs.org`, accepter les deux messages, ajouter une attente fixe, modifier la porte.

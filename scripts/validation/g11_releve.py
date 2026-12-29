#!/usr/bin/env python3
"""Relevé G11-5A : un verdict par partie pour chacun des 74 scénarios de la matrice.

    pytest TESTS --junitxml S.xml      puis      g11_releve.py --junit S.xml --natif DOSSIER

L'attendu est lu dans la matrice, jamais recopié ici. Un essai absent donne ``NOT_RUN``, jamais
``PASS``. ``--tests`` écrit la liste des fichiers à jouer.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[2]
MATRICE = ROOT / "docs/validation/G11_MATRICE_QUALIFICATION.md"
PASS, FAIL, NOT_RUN = "PASS", "FAIL", "NOT_RUN"
IMPACT, MESURE, MATRIX, AUDIT = (
    "test_document_impact", "test_g11_mesure", "test_change_matrix", "test_change_independent_audit")
DOSSIER, ANALYSE, SORTIE = "test_change_dossier", "test_change_analysis", "test_change_triggers"
MISSION, MISSION2 = "test_change_missions", "test_change_missions_audit"
SEUL, ENSEMBLE, PRIVE = (
    "test_change_publications", "test_change_publications_together",
    "test_publication_counter_audit")
DONNEES = "test_g11_matrix_data"
SIMULTANE = "test_change_publications_simultaneous"
PORTE, LIVRE, BOUT = (
    "test_change_portability", "test_change_delivery_integration", "test_change_end_to_end")

# Scénario -> essais automatiques, « module::nom ». Un nom exact, jamais un motif.
ESSAIS: dict[int, tuple[str, ...]] = {
    1: (f"{DONNEES}::"
         "test_1_every_declared_copy_is_found_and_no_archive",
         f"{IMPACT}::test_version_declaree_qui_diverge",
        f"{IMPACT}::test_version_majeure_et_reseau_retires"),
    2: (f"{IMPACT}::test_ajout_d_un_membre_designe_les_listes_et_les_comptes",),
    3: (f"{DONNEES}::"
         "test_3_a_removed_service_is_found_in_two_guides_and_not_in_the_journal",
         f"{MESURE}::test_moteur_ne_perd_rien_depuis_la_campagne",),
    4: (f"{IMPACT}::test_deplacement_certain",),
    5: (f"{DONNEES}::"
         "test_5_ten_moved_files_are_ten_moves_and_no_deletion",
         f"{IMPACT}::test_dossier_deplace_et_page_deplacee",),
    6: (f"{IMPACT}::test_titre_supprime_et_lien_casse_par_la_page",
        f"{IMPACT}::test_reference_vers_un_fichier_supprime"),
    7: (f"{IMPACT}::test_commande_retiree_d_une_procedure",),
    8: (f"{DONNEES}::"
         "test_8_an_adr_reopens_what_its_rule_names_and_says_when_no_rule_exists",
         f"{IMPACT}::test_regle_de_relecture",),
    9: (f"{MISSION}::test_9_a_custom_diagram_gets_a_list_and_a_lone_svg_is_said",
        f"{MISSION}::test_9_a_diagram_made_here_and_untouched_is_made_again_with_its_svg"),
    10: (f"{IMPACT}::test_texte_des_schemas",
         f"{MISSION}::test_c_a_customised_document_keeps_its_text_and_its_mermaid"),
    11: (f"{MISSION}::test_11_a_pdf_is_made_again_from_its_source_beside_the_old_one",),
    12: (f"{MISSION}::"
         "test_12_13_a_retouched_word_file_is_kept_byte_for_byte_and_its_changes_are_said",),
    13: (f"{MISSION}::test_13_a_presentation_is_made_again_only_when_nobody_retouched_it",),
    14: (f"{SEUL}::test_14_github_and_notion_changed_together_give_two_rows_and_no_merge",
         f"{ENSEMBLE}::test_14_and_24_a_text_changed_after_the_code_refuses_everything",
         f"{SIMULTANE}::"
         "test_after_both_sides_changed_the_new_texts_stay_proven_once_merged"),
    15: (f"{SEUL}::test_the_previous_text_stays_out_of_every_shared_record",
         f"{PRIVE}::test_private_words_refuse_the_draft_before_any_code"),
    16: (f"{DONNEES}::"
         "test_16_17_nothing_closes_while_github_and_notion_are_away",
         f"{SEUL}::test_g_offline_nothing_becomes_conform_and_the_resume_is_simple",),
    17: (f"{DONNEES}::"
         "test_16_17_nothing_closes_while_github_and_notion_are_away",
         f"{SEUL}::test_g_offline_nothing_becomes_conform_and_the_resume_is_simple",),
    18: (f"{SEUL}::test_g_offline_nothing_becomes_conform_and_the_resume_is_simple",
         f"{SORTIE}::test_no_model_or_network_is_needed_by_local_analysis"),
    19: (f"{MISSION}::test_g_19_an_interruption_keeps_what_is_done_and_shows_nothing_as_ready",),
    20: (f"{MATRIX}::test_s20_restart_is_read_only_and_s22_abandon_keeps_history",),
    21: (f"{SEUL}::test_f_only_the_failed_destination_is_done_again",
         f"{ENSEMBLE}::test_21_the_page_fails_and_only_the_page_is_taken_again"),
    22: (f"{MATRIX}::test_s20_restart_is_read_only_and_s22_abandon_keeps_history",
         f"{SEUL}::test_an_abandoned_mission_publishes_nothing"),
    23: (f"{MISSION}::test_23_a_refused_proposal_reopens_its_line_and_keeps_everything",),
    24: (f"{SEUL}::test_a_code_dies_when_its_context_moves",
         f"{SEUL}::test_i_a_file_added_after_the_preview_kills_the_code",
         f"{ENSEMBLE}::test_14_and_24_a_text_changed_after_the_code_refuses_everything"),
    25: (f"{SEUL}::test_a_github_goes_from_a_change_to_a_verified_line",
         f"{SEUL}::test_a_refresh_alone_recognises_the_merged_text",
         f"{SIMULTANE}::test_a_document_that_declares_the_version_is_proven_once_merged"),
    26: (f"{DONNEES}::"
         "test_26_two_documents_that_cite_each_other_come_once_each",
         f"{IMPACT}::test_un_document_plusieurs_motifs_une_seule_ligne",),
    27: (f"{MATRIX}::test_s27_project_without_map_uses_observed_links_and_shows_coverage",
         f"{IMPACT}::test_historique_absent_ne_bloque_rien"),
    28: (f"{SORTIE}::test_old_project_baseline_does_not_rewrite_history",
         f"{IMPACT}::test_mode_noms_seuls_est_annonce"),
    29: (f"{IMPACT}::test_exclusions_de_l_import_github",
         f"{SORTIE}::test_reference_analysis_preserves_coverage_and_deduplicates"),
    30: (f"{DONNEES}::"
         "test_30_two_thousand_files_are_all_counted",
         f"{IMPACT}::test_tailles", f"{IMPACT}::test_trop_de_changements_ou_de_fichiers"),
    31: (f"{BOUT}::test_journey_g_two_projects_with_the_same_files_never_mix",
         f"{MISSION}::test_i_two_projects_never_mix",
         f"{SEUL}::test_j_two_projects_never_share_a_destination",
         f"{ENSEMBLE}::test_two_projects_never_mix"),
    32: (f"{DONNEES}::"
         "test_32_a_test_file_alone_proposes_nothing_and_shows_the_coverage",
         f"{MESURE}::test_moteur_ne_perd_rien_depuis_la_campagne",
         f"{AUDIT}::test_claude_604_24_state_after_an_analysis_without_consequence_is_not_unknown"),
    33: (f"{IMPACT}::test_changement_sans_effet",
         f"{ANALYSE}::test_minor_typo_closes_automatically_but_value_change_does_not"),
    34: (f"{MATRIX}::"
         "test_s34_s55_difference_voulue_survives_independent_change_but_not_contradiction",),
    35: (f"{ANALYSE}::test_read_error_is_named_and_blocks_closure",
         f"{IMPACT}::test_erreur_de_lecture_et_limite_globale"),
    36: (f"{DOSSIER}::test_closure_refuses_open_lines_and_distinguishes_reserves",),
    37: (f"{MISSION}::test_37_an_unchanged_source_reuses_its_editions",
         f"{MISSION2}::test_ca_605_04_a_second_request_generates_nothing_and_reuses_the_editions"),
    38: (f"{MATRIX}::test_s38_status_shows_next_action_and_last_known_remote_date",
         f"{SEUL}::test_38_weeks_later_nothing_old_can_be_sent"),
    39: (f"{PORTE}::"
         "test_backup_restore_preserves_dossier_but_marks_destinations_and_context_to_recheck",
         f"{DOSSIER}::test_history_keeps_the_previous_decision_and_invalidation"),
    40: (),
    41: (f"{DONNEES}::"
         "test_41_a_document_of_170_000_bytes_is_read_or_named",
         f"{IMPACT}::test_chaque_document_a_un_etat",),
    42: (f"{DONNEES}::"
         "test_42_a_retired_image_is_found_in_three_guides_and_not_in_dated_proofs",
         f"{IMPACT}::test_ancien_port_encore_ecrit",),
    43: (f"{IMPACT}::test_historique_absent_ne_bloque_rien",),
    44: (f"{ANALYSE}::test_postgresql_17_to_18_reopens_only_the_dependent_decision",
         f"{SEUL}::test_c_a_new_commit_refuses_the_old_preview_and_keeps_other_decisions"),
    45: (f"{MISSION}::test_45_a_document_that_gives_orders_stays_a_document",),
    46: (f"{MISSION}::test_46_the_copy_is_partial_declared_and_checked",
         f"{MISSION}::test_f_an_unrelated_change_keeps_the_proposal_usable_on_the_new_base"),
    47: (f"{PRIVE}::test_every_way_to_a_draft_has_the_same_gate",
         f"{ENSEMBLE}::test_47_a_private_passage_refuses_the_whole"),
    48: (f"{SEUL}::test_e_a_lost_answer_is_read_again_and_never_sent_twice",
         f"{SEUL}::test_e_a_lost_notion_answer_is_recognised",
         f"{ENSEMBLE}::test_48_a_lost_answer_is_read_and_never_sent_again"),
    49: (f"{ANALYSE}::test_postgresql_17_to_18_reopens_only_the_dependent_decision",),
    50: (f"{MATRIX}::test_s50_document_change_alone_reopens_verification",),
    51: (f"{MATRIX}::test_s51_source_and_document_together_keep_one_contradiction_first",),
    52: (f"{MATRIX}::test_s52_ten_independent_decisions_survive_an_unrelated_commit",),
    53: (f"{MATRIX}::test_s53_two_declared_rules_are_invalidated_independently",
         f"{MATRIX}::test_s53_value_context_ignores_file_hash"),
    54: (f"{MATRIX}::test_s54_rule_digest_change_reopens_only_its_line",),
    55: (f"{MATRIX}::"
         "test_s34_s55_difference_voulue_survives_independent_change_but_not_contradiction",),
    56: (f"{MATRIX}::"
         "test_s56_source_return_reopens_accepted_reserve_and_manual_return_is_refused",),
    57: (f"{MATRIX}::"
         "test_s57_new_reference_after_closure_preserves_closed_bytes_and_carries_context",),
    58: (f"{SEUL}::test_c_a_refresh_during_the_approval_kills_the_code",
         f"{ENSEMBLE}::test_58_the_source_moves_while_the_code_is_shown"),
    59: (f"{ANALYSE}::test_return_from_17_to_16_compares_with_the_last_decision",),
    60: (f"{MATRIX}::test_s60_dependency_removed_and_added_are_explained",),
    61: (f"{LIVRE}::test_scenario_a_validated_delivery_closes_and_reloads_after_restart",
         f"{BOUT}::test_journey_a_real_delivery_dossier_closure_then_publication"),
    62: (f"{LIVRE}::"
         "test_delivery_with_identical_technical_content_records_reference_without_dossier",),
    63: (f"{DONNEES}::"
         "test_63_a_lock_then_a_stop_while_writing_end_with_one_whole_dossier",
         f"{LIVRE}::test_analysis_failure_keeps_delivery_complete_and_reprise_recovers_once",
         f"{SORTIE}::test_analysis_lock_failure_is_visible_and_recoverable"),
    64: (f"{SORTIE}::test_delivery_then_identical_commit_completes_one_reference",),
    65: (f"{SORTIE}::test_unvalidated_delivery_is_never_analysed",),
    66: (f"{MISSION}::test_e_66_a_change_during_the_mission_makes_its_result_obsolete_not_lost",),
    67: (f"{SORTIE}::test_uncommitted_changes_are_explicitly_out_of_scope",),
    68: (f"{DOSSIER}::test_closure_refuses_open_lines_and_distinguishes_reserves",
         f"{DOSSIER}::test_strict_rule_and_incomplete_analysis_block_closure"),
    69: (f"{PORTE}::test_open_import_recalculates_context_and_preserves_the_old_decision",
         f"{PORTE}::"
         "test_private_export_import_preserves_closed_history_and_refuses_another_repository",
         f"{PORTE}::"
         "test_backup_restore_preserves_dossier_but_marks_destinations_and_context_to_recheck"),
    70: (f"{DOSSIER}::test_legacy_migration_preserves_the_original",
         f"{DOSSIER}::test_newer_schema_is_refused_without_touching_the_file"),
    71: (f"{SEUL}::test_d_notion_changed_before_the_last_reading_is_refused",
         f"{SEUL}::test_d_notion_changed_after_the_last_reading_is_a_stated_limit"),
    72: (f"{MESURE}::test_campagne_g11_1b_se_recalcule_et_se_rejoue",
         f"{MESURE}::test_moteur_ne_perd_rien_depuis_la_campagne"),
    73: (),
    74: (f"{MATRIX}::test_s74_command_paginates_and_explains_without_a_model",
         f"{AUDIT}::test_scenario_74_detail_answers_six_questions_in_plain_words"),
}
# Scénario -> verdicts attendus du vrai OpenClaw. Il les faut tous.
NATIFS: dict[int, tuple[str, ...]] = {
    14: ("both.14_nothing_sent_before_a_choice",
         "stale.14_both_sides_shown_and_nothing_merged",),
    21: ("partial.21_first_kept_second_failed",
         "partial.21_nothing_left_to_group",
         "partial.21_only_the_missing_one_is_sent_again",),
    24: ("stale.24_changed_text_not_sent",),
    25: ("chain.25_our_own_merge_opens_nothing",),
    31: ("isolation.31_two_projects_two_dossiers",),
    40: ("opsdesk.40_change_found_and_files_left_out_counted",
         "opsdesk.40_closed_from_commit_to_end",
         "opsdesk.40_proposal_audited_then_drafted_with_a_code",
         "opsdesk.40_verified_after_the_merge_only",),
    47: ("isolation.47_private_passage_refused_before_any_code",),
    48: ("lost.48_lost_answers_are_uncertain",
         "lost.48_read_again_never_sent_again",),
    56: ("isolation.56_returned_source_is_examined_again",),
    58: ("stale.58_source_moved_refuses_the_code",),
    61: ("chain.61_delivery_opens_a_dossier_without_model_nor_network",),
    64: ("chain.64_same_commit_completes_the_same_dossier",),
    66: ("isolation.66_overtaken_mission_is_kept_and_never_sent",),
    71: ("lost.71_late_word_overwritten_and_old_text_kept",
         "stale.71_block_changed_before_is_kept",),
    74: ("chain.74_a_line_explains_itself_without_a_model",),
}
# Scénario dont l'attendu n'est pas entièrement démontré : le verdict ne peut pas être PASS.
RESERVES = {
    37: "Une première mission dont le texte ne change pas garde ses propres copies : « aucun "
        "nouveau fichier » n'est pas entièrement tenu",
}


def scenarios() -> dict[int, list[str]]:
    """Titre, préconditions, attendu, type, preuve, réussi si, limite : lus dans la matrice."""
    trouves = {}
    for ligne in MATRICE.read_text(encoding="utf-8").splitlines():
        cellules = [c.strip() for c in ligne.strip().strip("|").split(" | ")]
        if len(cellules) == 8 and cellules[0].isdigit():
            trouves[int(cellules[0])] = cellules[1:]
    return trouves


def joues(junit: Path) -> dict[str, list[bool]]:
    """Chaque essai, et chacune de ses variantes : réussi, ou non."""
    faits: dict[str, list[bool]] = {}
    chemins = sorted(junit.glob("*.xml")) if junit.is_dir() else [junit]
    for cas in (c for x in chemins for c in ElementTree.parse(x).getroot().iter("testcase")):
        if cas.find("skipped") is not None:
            continue
        nom = f"{(cas.get('classname') or '').rpartition('.')[2]}::" + re.sub(
            r"\[.*", "", cas.get("name") or "", flags=re.DOTALL)
        faits.setdefault(nom, []).append(
            cas.find("failure") is None and cas.find("error") is None)
    return faits


def code_sha256() -> str:
    """Empreinte du code joué : un relevé ne mélange pas deux versions."""
    total = hashlib.sha256()
    for chemin in sorted([*(ROOT / "src").rglob("*.py"), *(ROOT / "plugins").rglob("*.[jt]s"),
                          *(ROOT / "scripts/validation").glob("*.py")]):
        if "node_modules" not in chemin.parts and chemin.name != Path(__file__).name:
            total.update(str(chemin.relative_to(ROOT)).encode() + b"\0"
                         + chemin.read_bytes() + b"\0")
    return total.hexdigest()


def natifs(dossier: Path) -> dict[int, dict[str, str]]:
    """Verdicts des contrôles OpenClaw, rangés par le numéro qu'ils portent."""
    faits: dict[int, dict[str, str]] = {}
    for chemin in sorted(dossier.glob("*.json")):
        resultat = json.loads(chemin.read_text(encoding="utf-8"))
        if resultat.get("code_sha256") != code_sha256():
            raise SystemExit(f"{chemin.name} : joué sur un autre code, relevé refusé")
        for nom, verdict in resultat["verdicts"].items():
            numero = nom.partition(".")[2].partition("_")[0]
            if numero.isdigit():
                faits.setdefault(int(numero), {})[nom] = verdict
    return faits


def verdict(resultats: list[bool]) -> str:
    return NOT_RUN if not resultats else PASS if all(resultats) else FAIL


def releve(junit: Path, natif: Path) -> tuple[list[str], dict[str, str]]:
    faits, ouverts = joues(junit), natifs(natif)
    lignes = ["| N° | Exigence | Données | Attendu, puis « réussi si » | Observé et preuve "
              "| S | C | P | Limites |", "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    bilan = {}
    for numero, (titre, donnees, attendu, genre, _preuve, si, limite) in scenarios().items():
        noms = ESSAIS[numero]
        absents = [nom for nom in noms if nom not in faits]
        s = verdict([ok for nom in noms for ok in faits.get(nom, [])]) if not absents else NOT_RUN
        vus = ouverts.get(numero, {})
        manque = [nom for nom in NATIFS.get(numero, ()) if nom not in vus]
        c = NOT_RUN if manque and all(v == PASS for v in vus.values()) else verdict(
            [v == PASS for v in vus.values()])
        if numero in RESERVES and s == PASS:
            s = "PARTIAL"
        attendues = {"S": s, "C": c, "P": NOT_RUN}
        parts = {p: attendues[p] if re.search(rf"\b{p}\b", genre) else "—" for p in "SCP"}
        observe = "<br>".join(
            [f"`{nom.partition('::')[2]}` : {sum(faits.get(nom, []))}/{len(faits.get(nom, []))}"
             for nom in noms]
            + [f"OpenClaw `{nom}` : {v}" for nom, v in sorted(ouverts.get(numero, {}).items())])
        lignes.append(
            f"| {numero} | {titre} | {donnees} | {attendu}. **{si}** | {observe or 'Rien de joué'} | "
            + " | ".join(parts.values())
            + f" | {'. '.join(filter(None, (RESERVES.get(numero), limite)))} |")
        bilan |= {f"{numero}{p}": v for p, v in parts.items() if v != "—"}
    return lignes, bilan


def main() -> int:
    analyse = argparse.ArgumentParser(description=__doc__)
    analyse.add_argument("--tests", action="store_true", help="fichiers de tests à jouer")
    analyse.add_argument("--junit", type=Path, help="résultats de pytest : fichier ou dossier")
    analyse.add_argument("--natif", type=Path, help="dossier des résultats check_native_changes")
    args = analyse.parse_args()
    if args.tests:
        print(" ".join(sorted({f"tests/{n.partition('::')[0]}.py"
                               for noms in ESSAIS.values() for n in noms})))
        return 0
    if not args.junit or not args.natif:
        analyse.error("--junit et --natif sont nécessaires")
    lignes, bilan = releve(args.junit, args.natif)
    print("\n".join(lignes))
    for partie in "SC":
        compte = {v: sorted(int(k[:-1]) for k, x in bilan.items() if k[-1] == partie and x == v)
                  for v in sorted(set(bilan.values()))}
        print(f"{partie} : " + " · ".join(
            f"{v} {len(n)}" + ("" if v == PASS else f" ({', '.join(map(str, n))})")
            for v, n in compte.items() if n), file=sys.stderr)
    return int(FAIL in bilan.values())


if __name__ == "__main__":
    raise SystemExit(main())

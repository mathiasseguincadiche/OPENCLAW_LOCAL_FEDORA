"""R13: prepare support-specific human review from the existing H2e coherence check."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

from clawfedora.document_coherence import SUPPORTS, inspect
from clawfedora.document_spec import canonical_bytes

PROFILES: dict[str, tuple[str, ...]] = {
    "github": (
        "Comprend-on le projet, sa contribution et son état dès le premier écran ?",
        "Les titres, liens, ancres, commandes et preuves versionnées sont-ils utiles ?",
        "Les vues claire, sombre et mobile préservent-elles les alternatives aux figures ?",
        "Le contenu public exclut-il les données et preuves privées ?",
    ),
    "notion": (
        "L'accueil oriente-t-il vers les pages et bases réellement utiles ?",
        "Les blocs, liens, relations et parcours natifs restent-ils exploitables sur mobile ?",
        "Les explications progressives et exercices personnels sont-ils préservés ?",
        "La diffusion privée et les autorisations sont-elles contrôlées ?",
    ),
    "pdf": (
        "La lecture séquentielle, le sommaire et les renvois fonctionnent-ils ?",
        "Les sauts de page, tableaux, légendes, polices et liens restent-ils lisibles ?",
        "Le texte est-il sélectionnable, l'ordre de lecture et les alternatives vérifiés ?",
        "La version et les limites sont-elles visibles dans le fichier distribué ?",
    ),
    "docx": (
        "Les styles, titres, tableaux, légendes et sommaire sont-ils réellement éditables ?",
        "Le document s'ouvre-t-il sans réparation et conserve-t-il ses références ?",
        "Une correction de test préserve-t-elle la pagination et la structure ?",
        "Le PDF associé correspond-il à la version retenue de la source ?",
    ),
    "odt": (
        "Les styles ODF, titres, tableaux et légendes sont-ils réellement éditables ?",
        "Les champs, renvois et sommaire fonctionnent-ils dans Writer ?",
        "Une correction de test préserve-t-elle les accents, la pagination et les figures ?",
        "Le PDF associé correspond-il à la version retenue de la source ?",
    ),
    "xlsx": (
        "Le classeur explique-t-il unités, périmètre, hypothèses et origine des données ?",
        "Entrées, formules, contrôles et synthèse sont-ils distincts et éditables ?",
        "Une entrée de test modifiée provoque-t-elle un recalcul natif correct ?",
        "Les graphiques, formats et statuts restent-ils lisibles sans la seule couleur ?",
    ),
    "pptx": (
        "Chaque diapositive porte-t-elle une idée et un titre qui la formule ?",
        "Les notes exposent-elles le raisonnement, les preuves et les limites ?",
        "Les objets sont-ils éditables et le diaporama lisible sans débordement ?",
        "Les chiffres et graphiques correspondent-ils aux sources et au dossier ?",
    ),
}


def prepare_review(root: Path, manifest: str) -> dict[str, Any]:
    """Reuse verified H2e results; never infer that absent formats were required."""
    coherence = inspect(root, manifest)
    rows = coherence["artifacts"]
    present = {row["support"] for row in rows}
    return {
        "schema": 1, "classification": "private_local_only",
        "assessment": "SUPPORT_REVIEW_PREPARATION_ONLY",
        "coherence_sha256": hashlib.sha256(canonical_bytes(coherence)).hexdigest(),
        "coherence_assessment": coherence["assessment"],
        "coherence_finding_count": coherence["finding_count"],
        "coherence_findings_truncated": coherence["truncated"],
        "coverage": {
            support: "SELECTED" if support in present else "NOT_SELECTED"
            for support in SUPPORTS
        },
        "artifacts": [
            {
                "id": row["id"], "support": row["support"], "coherence_state": row["state"],
                "questions": [{"question": question, "verdict": "NOT_EVALUATED"}
                              for question in PROFILES[row["support"]]],
            }
            for row in rows
        ],
        "cross_support_questions": [
            "Les supports répondent-ils à leurs usages sans répliquer mécaniquement le texte ?",
            "Les faits, sources, limites, conditions et statuts communs restent-ils cohérents ?",
            "Les contenus propres à un support sont-ils justifiés et les omissions sûres ?",
            "Les preuves privées restent-elles absentes des supports publics ?",
            "Les corrections ont-elles été propagées aux dérivés concernés et revérifiées ?",
        ],
        "semantic_review": "REQUIRED", "native_review": "NOT_RUN",
        "editorial_score": None, "publication_approved": False,
        "limitations": [
            "Les supports non sélectionnés ne sont ni évalués ni déclarés obligatoires.",
            "La reproduction H2e ne certifie pas les faits, la lisibilité ou le rendu natif.",
            "Les questions doivent être examinées sur les livrables et preuves réels.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--manifest", required=True)
    args = parser.parse_args()
    try:
        report = prepare_review(args.root, args.manifest)
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        print("DOCUMENT_SUPPORT_REVIEW=REFUSED_OR_INCOMPLETE")
        return 2
    print(json.dumps(report, ensure_ascii=False))
    return 1 if report["coherence_finding_count"] else 0


if __name__ == "__main__":
    raise SystemExit(main())

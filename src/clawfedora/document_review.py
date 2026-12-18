"""Deterministic document-review preparation, not a semantic or visual verdict.

V26's four reader situations are questions to examine, not scores an LLM can
declare from Markdown syntax. Never assign a PASS without real reader evidence.
"""
from __future__ import annotations

import hashlib
import re
from typing import Any

from clawfedora.document_composition import composition_review
from clawfedora.document_headings import heading_review
from clawfedora.document_language import language_review
from clawfedora.document_limits import SECTION_BYTES
from clawfedora.document_paragraphs import paragraph_review

KINDS: dict[str, dict[str, tuple[str, ...]]] = {
    "readme": {
        "first_steps": ("démarr", "demarr", "commencer", "installation", "quick start"),
        "architecture": ("architecture", "fonctionnement", "composant"),
        "evidence": ("preuve", "test", "vérif", "verif"),
        "limitations": ("limite", "risque", "statut", "état", "etat"),
        # V26 visitor order: the author's role comes before any large visual.
        "role": ("mon rôle", "mon role", "rôle dans", "role dans"),
        "choices": ("pourquoi ces choix", "choix techniques"),
        "contribution": ("contribu", "reprendre"),
        "provenance": ("licence", "provenance"),
    },
    "procedure": {
        "prerequisites": ("prérequ", "prerequ", "environnement", "préparer", "preparer"),
        "actions": ("procédure", "procedure", "étape", "etape", "intervention"),
        "verification": ("vérif", "verif", "résultat", "resultat", "contrôle", "controle"),
        "failure": ("dépann", "depann", "erreur", "incident", "échec", "echec"),
        "rollback": ("retour arrière", "rollback", "restaur", "reprise"),
    },
    "course": {
        "mechanism": ("mécanisme", "mecanisme", "comprendre", "concept", "fonctionne"),
        "example": ("exemple", "démonstration", "demonstration"),
        "practice": ("pratiq", "exercice", "essai"),
        "verification": ("vérif", "verif", "contrôle", "controle", "résultat", "resultat"),
        "diagnosis": ("dépann", "depann", "erreur", "diagnostic"),
        "transfer": ("transpos", "réutil", "reutil", "approfond", "variante", "ailleurs"),
        "problem": ("problème", "probleme", "situation"),
        "explain": ("savoir expliquer",),
    },
}
# Profiles complement, rather than replace, the original three kinds.
KINDS.update({
    "wiki_home": {"purpose": ("objectif", "présentation", "projet"),
                  "navigation": ("explorer", "navigation", "commencer"),
                  "progress": ("parcours", "progression", "suivi"),
                  "references": ("références", "architecture", "état")},
    "architecture": {"context": ("contexte", "besoin"), "components": ("architecture", "composants"),
                     "decisions": ("décision", "compromis", "alternative"),
                     "validation": ("contrôle", "preuve", "validation", "limite")},
    "proof": {"scope": ("cible", "périmètre", "version"), "method": ("méthode", "contrôle"),
              "observed": ("observ", "résultat"), "limits": ("limite", "risque")},
    "journal": {"context": ("séance", "contexte", "cible"), "observed": ("observ", "résultat"),
                "next": ("suite", "prochaine", "blocage"), "help": ("aide", "assistance")},
    "portfolio": {"need": ("besoin", "projet"),
                  "contribution": ("rôle", "contribution", "réalisation"),
                  "evidence": ("preuve", "test"), "limits": ("limite", "état")},
    "release": {"changes": ("changement", "nouveauté"), "validation": ("test", "validation"),
                "rollback": ("rollback", "retour", "migration")},
    "issue": {"problem": ("problème", "symptôme", "contexte"), "reproduce": ("reprodu", "étape"),
              "expected": ("attendu", "critère"), "observed": ("observ", "preuve")},
    "pull_request": {"scope": ("périmètre", "changement", "objectif"), "tests": ("test", "contrôle"),
                     "limits": ("risque", "limite", "rollback")},
})

ARCHITECTURE_QUESTIONS: dict[str, tuple[str, ...]] = {
    "readme": ("L'utilité et le rôle précèdent-ils les détails ?",
               "Le démarrage oriente-t-il vers les preuves et limites ?"),
    "course": ("Le problème précède-t-il le mécanisme et l'exemple ?",
               "Les dépendances sont-elles expliquées avant leur utilisation ?"),
    "procedure": ("Les conditions d'arrêt et les risques précèdent-ils l'action ?",
                  "La vérification et le retour arrière sont-ils accessibles ?"),
    "architecture": ("Le contexte éclaire-t-il les frontières et les flux ?",
                     "Les alternatives, décisions et conséquences sont-elles reliées ?"),
    "proof": ("Le périmètre et la méthode précèdent-ils le résultat ?",
              "Les limites bornent-elles la portée de la preuve ?"),
    "issue": ("Le symptôme est-il distingué de la cause supposée ?",
              "Le scénario et les critères permettent-ils de reproduire le défaut ?"),
    "pull_request": ("Le besoin et le changement sont-ils reliés ?",
                     "Les contrôles et les limites sont-ils accessibles ?"),
}

RUBRIC = (
    ("accuracy", 20, "Exactitude technique : sources, version et cible"),
    ("writing", 15, "Qualité rédactionnelle : précision, clarté, sobriété"),
    ("information", 15, "Architecture de l’information : hiérarchie et absence de doublons"),
    ("learning", 10, "Pédagogie : mécanisme, pratique, signes de réussite"),
    ("graphics", 10, "Qualité graphique : source, rendu et lisibilité"),
    ("navigation", 10, "Ergonomie : parcours de lecture, mobile et thèmes"),
    ("cross_support", 10, "Cohérence des supports : révisions et séparation public/privé"),
    ("evidence", 5, "Sources et preuves : date, portée, limites"),
    ("maintenance", 5, "Maintenabilité : propriétaire, révision, impact"),
)
BLOCKERS = (
    "technical_error", "fabricated_evidence", "private_disclosure",
    "required_content_removed", "unsafe_procedure", "missing_required_review",
)

# V26 module 05 « Ce qu'il faut éviter » and module 02 command rules, as located signals.
ABSOLUTE_WORDS = re.compile(
    r"\b(?:robuste|puissante?s?|moderne|incontournable|révolutionnaire|optimale?s?"
    r"|parfaite?s?|ultra|garanti(?:e|t)?s?|sans faille)\b|\b100 ?%", re.I)
FILLER = re.compile(
    r"(il est important de noter|il convient de|en résumé|concrètement,|cette section vous "
    r"propose|n'hésitez pas|comme mentionné|dans cette section, nous)", re.I)
VAGUE_LINK = re.compile(r"\[(ici|cliquez ici|lien|voir la documentation|ce lien)\]\(", re.I)
WEAK_ALT = re.compile(r"!\[(|image|schéma|schema|capture|diagramme|illustration)\]\(", re.I)
AUDIT_WORDS = re.compile(r"(NON EXÉCUTÉ|NON VÉRIFIÉ|non revendiqué|attendu/observé|NOT_EVALUATED)")
AI_TOOLS = re.compile(r"\b(ChatGPT|Claude|Gemini|Copilot|Mistral|Le Chat|Perplexity)\b")
SHELLS = {"bash", "sh", "shell", "zsh", "console"}
PLACEHOLDER = re.compile(r"<[A-Za-zÀ-ÿ_][^<>\s]{1,30}>|\b(?:TON|TA|VOTRE|YOUR)_[A-Z_]+\b")


def writing_signals(content: str, kind: str) -> list[dict[str, Any]]:
    """Located signals to examine, never a verdict: a flagged word may be justified."""
    signals: list[dict[str, Any]] = []

    def add(rule: str, line: int, text: str) -> None:
        if len(signals) < 40:
            signals.append({"rule": rule, "line": line, "excerpt": text.strip()[:80]})

    fence: tuple[str, int] | None = None
    language = ""
    for number, raw in enumerate(content.splitlines(), 1):
        marker = re.match(r"^ {0,3}(\x60{3,}|~{3,})(.*)$", raw)
        if fence is not None:
            if marker and marker.group(1)[0] == fence[0] and len(marker.group(1)) >= fence[1] \
                    and not marker.group(2).strip():
                fence = None
                continue
            if language in SHELLS:
                if raw.lstrip().startswith("$ "):
                    add("invite_dollar_dans_commande", number, raw)
                if PLACEHOLDER.search(raw) and "<<" not in raw:
                    add("valeur_a_remplacer_cachee", number, raw)
            continue
        if marker:
            fence = (marker.group(1)[0], len(marker.group(1)))
            language = marker.group(2).strip().split(" ")[0].lower()
            if not language:
                add("bloc_de_code_sans_langage", number, raw)
            continue
        for rule, pattern in (("qualificatif_a_justifier", ABSOLUTE_WORDS),
                              ("formule_de_remplissage", FILLER),
                              ("lien_qui_ne_dit_pas_ou_il_mene", VAGUE_LINK),
                              ("texte_alternatif_absent_ou_vague", WEAK_ALT),
                              ("nom_d_outil_d_ia", AI_TOOLS)):
            if pattern.search(raw):
                add(rule, number, raw)
        if kind in {"course", "wiki_home"} and AUDIT_WORDS.search(raw):
            add("vocabulaire_d_audit_dans_un_cours", number, raw)
        if raw.lstrip().startswith("|") and re.search(r"\bImplémenté\b", raw):
            add("statut_hors_vocabulaire", number, raw)
    return signals


READERS = (
    ("discovery", "Découvrir le projet et trouver le point d'entrée sans défilement"),
    ("learning", "Suivre une procédure avec prérequis et signes de réussite"),
    ("lookup", "Retrouver rapidement un port, une décision ou une restauration"),
    ("expert", "Contrôler un choix, une limite et la preuve correspondante"),
)


def inspect_document(content: str, kind: str, support: str = "markdown") -> dict[str, Any]:
    if support not in ("markdown", "github", "notion", "document"):
        raise ValueError("support documentaire inconnu")
    if not isinstance(kind, str) or kind not in KINDS:
        raise ValueError("type de document inconnu")
    if not isinstance(content, str) or not 0 < len(content.encode("utf-8")) <= SECTION_BYTES:
        raise ValueError("document texte limité à 12000 octets")
    headings = []
    fence: tuple[str, int, int] | None = None
    for line_number, raw in enumerate(content.splitlines(), 1):
        marker = re.match(r"^ {0,3}(\x60{3,}|~{3,})(.*)$", raw)
        if fence is not None:
            if marker:
                run, suffix = marker.groups()
                if run[0] == fence[0] and len(run) >= fence[1] and not suffix.strip():
                    fence = None
            continue
        if marker:
            run, _suffix = marker.groups()
            fence = (run[0], len(run), line_number)
            continue
        match = re.match(r"^(#{1,6})[ \t]+(.+?)\s*#*\s*$", raw)
        if match:
            headings.append({"line": line_number, "level": len(match.group(1)),
                             "title": match.group(2)[:140]})
    levels = [int(item["level"]) for item in headings]
    skipped = [item["line"] for prev, item in zip(levels, headings[1:], strict=False)
               if int(item["level"]) > prev + 1]
    seen: set[str] = set()
    repeated: list[int] = []
    for item in headings:
        normalized = " ".join(str(item["title"]).casefold().split())
        if normalized in seen:
            repeated.append(int(item["line"]))
        seen.add(normalized)
    indicators: list[dict[str, Any]] = []
    for label, variants in KINDS[kind].items():
        found = [item["line"] for item in headings if any(
            token in str(item["title"]).casefold() for token in variants
        )]
        indicators.append({
            "id": label, "explicit_heading_lines": found,
            "state": "SIGNAL_FOUND" if found else "NOT_LOCATED_IN_HEADINGS",
        })
    return {
        "assessment": "STRUCTURAL_REVIEW_ONLY_NO_EDITORIAL_PASS",
        "document_kind": kind,
        "support": support,
        "content_sha256": hashlib.sha256(content.encode("utf-8")).hexdigest(),
        "editorial_rubric": [{"id": key, "weight": weight, "criterion": label,
                              "verdict": "NOT_EVALUATED"} for key, weight, label in RUBRIC],
        "blocking_criteria": [{"id": key, "verdict": "NOT_EVALUATED"} for key in BLOCKERS],
        "editorial_score": None,
        "premium_review": [
            {"id": "opening", "question": "Le besoin et le lectorat sont-ils explicites ?"},
            {"id": "explanation",
             "question": "Essentiel accessible sans acquis supposés, "
                         "mécanisme, exemple et limites reliés ?"},
            {"id": "voice",
             "question": "Phrases naturelles, transitions causales, "
                         "cohérence des sections et rythme sans remplissage ?"},
            {"id": "composition", "question": "Visuels utiles et hiérarchie propres au projet ?"},
            {"id": "native", "question": "Composants adaptés au support, vérifiés en contexte ?"},
            {"id": "preservation", "question": "Contenu, liens, exercices et preuves préservés ?"},
        ],
        "support_review": {
            "markdown": ["Hiérarchie, liens, code et sources"],
            "github": ["README et navigation réelle", "SVG et Draw.io, clair/sombre/mobile",
                       "Preuves publiques expurgées et liens versionnés"],
            "notion": ["Blocs, mentions, médias et bases à préserver",
                       "Rendu natif et empilement mobile", "Installation et suivi personnel intacts"],
            "document": ["Source éditable, pagination, figures et export natif"],
        }[support],
        "headings": headings[:80],
        "architecture_review": {
            "assessment": "MANUAL_QUESTIONS_ONLY",
            "questions": [
                {"question": question, "verdict": "NOT_EVALUATED"}
                for question in ARCHITECTURE_QUESTIONS.get(kind, (
                    "Le parcours répond-il au but sans répéter les mêmes informations ?",
                    "Les preuves et limites sont-elles accessibles au bon moment ?",
                ))
            ],
        },
        "heading_review": heading_review(content),
        "paragraph_review": paragraph_review(content),
        "language_review": language_review(content),
        "composition_review": composition_review(content),
        "learning_depth_review": {
            "assessment": "MANUAL_QUESTIONS_ONLY",
            "questions": [
                {"question": question, "verdict": "NOT_EVALUATED"}
                for question in (
                    "L'essentiel est-il autonome et exact avant l'approfondissement ?",
                    "Les détails ajoutent-ils des mécanismes ou des conditions utiles ?",
                    "Les exemples distincts et contre-exemples éclairent-ils une relation ?",
                    "Les prérequis, aides et limites sont-ils explicites ?",
                    "Le transfert reste-t-il volontaire hors exercice consenti ?",
                )
            ],
        },
        "explanation_review": {
            "assessment": "MANUAL_QUESTIONS_ONLY",
            "questions": [
                {"question": question, "verdict": "NOT_EVALUATED"}
                for question in (
                    "Les termes nécessaires sont-ils définis au moment utile ?",
                    "Le mécanisme relie-t-il cause, fonctionnement et effet ?",
                    "Les analogies précisent-elles où elles cessent d'être exactes ?",
                    "Les conditions, exceptions et preuves sont-elles préservées ?",
                    "L'essentiel est-il juste sans devoir lire l'approfondissement ?",
                )
            ],
        },
        "structure": {
            "main_heading_count": levels.count(1),
            "skipped_heading_levels_at": skipped,
            "main_heading_signal": levels.count(1) == 1,
            "repeated_heading_lines": repeated,
            "unclosed_code_fence_at": fence[2] if fence else None,
        },
        "indicators": indicators,
        "writing_signals": writing_signals(content, kind),
        "reader_situations": [
            {"id": key, "question": question, "verdict": "NOT_EVALUATED"}
            for key, question in READERS
        ],
        "manual_review": [
            "Exactitude du contenu à comparer aux sources et au commit",
            "Parcours réel des lecteurs, pas seulement présence de titres ; "
            "reformulation ou transfert consentis",
            "Titres répétés : vérifier leur utilité et la navigation, sans les interdire",
            "Commandes : cible, droits, installation, résultat attendu et retour arrière",
            "Visuel natif GitHub/Notion en clair, sombre et mobile ; "
            "clavier, contraste, zoom et alternatives selon support",
            "Préservation des sections existantes et des exercices personnels",
        ],
        "limitations": [
            "Un titre trouvé ne prouve pas le contenu ni la pédagogie",
            "Une rubrique absente peut être volontaire pour un document court",
            "Aucune navigation, source externe ou action Fedora vérifiée",
        ],
    }

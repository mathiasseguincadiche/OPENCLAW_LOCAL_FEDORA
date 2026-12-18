"""Offline bridge from six documentary V1 sources to the existing private Notion studio."""

from __future__ import annotations

from typing import Any

from clawfedora import editorial_notion, notion_editorial, notion_premium_tools
from clawfedora.document_spec import canonical_bytes, normalize, require_v10_features
from clawfedora.document_theme import signature_line
from clawfedora.structured_response import parse_response

SPACES = {
    "comprendre": ("Comprendre", "🔎"),
    "preparer": ("Préparer", "🧰"),
    "pratiquer": ("Pratiquer", "🛠️"),
    "suivre": ("Suivre", "📈"),
    "ressources": ("Ressources", "📚"),
}
MAX_SOURCE = 12_000


def _page(spec: dict[str, Any], icon: str) -> dict[str, Any]:
    require_v10_features(spec, "Notion")
    french = spec["language"] == "fr"
    blocks: list[dict[str, Any]] = [{
        "type": "callout", "text": spec["identity"]["tagline"],
        "icon": icon, "color": "blue_background",
    }]
    for block in spec["blocks"]:
        kind = block["kind"]
        if kind == "heading":
            if block["level"] > 3:
                raise ValueError("Notion : trois niveaux de titre maximum")
            blocks.append({"type": f"heading_{block['level']}", "text": block["text"]})
        elif kind == "paragraph":
            blocks.append({"type": "paragraph", "text": block["text"]})
        elif kind == "list":
            native = "numbered_list_item" if block["ordered"] else "bulleted_list_item"
            blocks.extend({"type": native, "text": item} for item in block["items"])
        elif kind == "table":
            blocks.append({"type": "table", "rows": [block["headers"], *block["rows"]]})
        elif kind == "code":
            if block["language"] not in notion_editorial.LANGUAGES:
                raise ValueError("Notion : langage non pris en charge par le studio")
            blocks.append({"type": "code", "language": block["language"], "text": block["text"]})
        elif kind == "callout":
            callout = {"type": "callout", "tone": block["tone"], "text": block["text"]}
            if block.get("items"):
                callout["items"] = block["items"]
            blocks.append(callout)
        else:
            raise ValueError("Notion : liens et images nécessitent le parcours studio dédié")
        if block["sources"]:
            label = "Références déclarées" if french else "Declared references"
            blocks.append({"type": "paragraph", "text": label + " : " + ", ".join(block["sources"])})
    if "signature" in spec:
        blocks.append({
            "type": "paragraph", "text": signature_line(spec["signature"], spec["language"]),
        })
    if spec["sources"]:
        label = "Sources déclarées (non vérifiées)" if french else "Declared sources (unverified)"
        blocks.append({"type": "heading_2", "text": label})
        blocks.extend({
            "type": "bulleted_list_item", "text": f"{source['id']} — {source['path']}",
        } for source in spec["sources"])
    return {"title": spec["title"], "icon": icon, "blocks": blocks}


def render_wiki(content: str) -> str:
    """Compile and preflight; never read credentials, files, or a remote workspace."""
    if not isinstance(content, str) or not 0 < len(content.encode()) <= MAX_SOURCE:
        raise ValueError("wiki V1 : source hors limites")
    raw = parse_response(content, {"type": "object"})
    fields = {"schema_version", "classification", "home", "spaces", "tracker", "navigation"}
    if (
        not fields <= set(raw) or not set(raw) <= fields | {"curriculum"}
        or raw["schema_version"] != "1.0.0" or raw["classification"] != "private_local_only"
        or not isinstance(raw["spaces"], dict) or set(raw["spaces"]) != set(SPACES)
    ):
        raise ValueError("wiki V1 privé : accueil, cinq espaces, suivi et navigation requis")
    home = normalize(canonical_bytes(raw["home"]).decode("utf-8"))
    pages = []
    identities = {home["document_id"]}
    for key, (title, icon) in SPACES.items():
        spec = normalize(canonical_bytes(raw["spaces"][key]).decode("utf-8"))
        if (
            spec["title"] != title or spec["language"] != home["language"]
            or spec["document_id"] in identities
            or any(spec["identity"][k] != home["identity"][k] for k in ("project", "palette"))
        ):
            raise ValueError("wiki V1 : titre, identité ou langue divergente")
        identities.add(spec["document_id"])
        pages.append(_page(spec, icon))
    studio: dict[str, Any] = {
        "home": _page(home, "🧭"), "pages": pages,
        "tracker": raw["tracker"], "navigation": raw["navigation"],
    }
    if "curriculum" in raw:
        studio["curriculum"] = raw["curriculum"]
    # No model-selected remote URL or upload path in this source bridge.
    # Any curriculum cover must go through the separate operator media workflow.
    if "curriculum" in studio:
        curriculum = studio["curriculum"]
        if not isinstance(curriculum, dict) or not isinstance(curriculum.get("modules"), list):
            raise ValueError("wiki V1 : curriculum invalide")
        if any(not isinstance(m, dict) or "cover_file" in m for m in curriculum["modules"]):
            raise ValueError("wiki V1 : couverture via le studio opérateur uniquement")
    result = canonical_bytes(studio).decode("utf-8")
    checked = notion_premium_tools.studio_check(result)
    if checked["issues"] or not editorial_notion.has_installation({"home": pages[1], "pages": []}):
        raise ValueError("wiki V1 : structure à corriger, installation requise dans Préparer")
    return result

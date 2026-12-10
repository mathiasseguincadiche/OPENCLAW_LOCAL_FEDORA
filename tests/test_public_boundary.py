"""One public/private boundary for diagrams, public Markdown and GitHub PR text."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from clawfedora import github_pr, public_boundary
from clawfedora.github_document_render import render_markdown

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "docs/editorial-demo/atlas-document-spec.json"
REPO = "example/opsdesk"
PRIVATE_TEXTS = {
    "adresse_ipv4_privee": "Le serveur répond sur 192.168.150.10.",
    "domaine_interne": "Ouvrir https://grafana.opsdesk.lan après le déploiement.",
    "courriel": "Alertes envoyées à exploitation@mon-domaine.fr.",
}


@pytest.mark.parametrize("kind,text", PRIVATE_TEXTS.items())
def test_private_kinds_are_named_without_values(kind: str, text: str) -> None:
    assert public_boundary.private_markers(text) == [kind]
    message = public_boundary.refusal("README.md", [kind])
    assert kind in message and "192.168" not in message and "opsdesk.lan" not in message


@pytest.mark.parametrize("text", [
    "Exemple : contact@example.com",
    "Co-authored-by: 12345+bot@users.noreply.github.com",
    "Ollama écoute sur 127.0.0.1:11434, version 0.40.19",
    "Kubernetes 1.31.2 et Grafana 11.3.0",
])
def test_documentation_and_loopback_values_stay_public(text: str) -> None:
    assert public_boundary.public_text_problems(text) == []


def test_secret_and_private_reasons_are_combined() -> None:
    text = "ghp_" + "A" * 40 + " sur 10.0.0.4"
    assert public_boundary.public_text_problems(text) == ["secret", "adresse_ipv4_privee"]


def test_diagram_publication_uses_the_shared_boundary() -> None:
    from clawfedora import diagram_publication

    assert diagram_publication.private_markers is public_boundary.private_markers
    assert diagram_publication.PRIVATE_PATTERNS is public_boundary.PRIVATE_PATTERNS


def _stage(tmp_path: Path, readme: str) -> Path:
    root = tmp_path / "proposal"
    root.mkdir()
    (root / "README.md").write_text(readme, encoding="utf-8")
    return root


@pytest.mark.parametrize("text", PRIVATE_TEXTS.values())
def test_public_markdown_with_private_values_is_never_staged(
    tmp_path: Path, text: str,
) -> None:
    root = _stage(tmp_path, "# OpsDesk\n\n" + text + "\n")
    with pytest.raises(github_pr.PublicationError, match="frontière publique"):
        github_pr.collect_files(root)


def test_code_files_keep_their_own_review(tmp_path: Path) -> None:
    root = _stage(tmp_path, "# OpsDesk\n")
    (root / "inventory.ini").write_text("[lab]\n192.168.150.10\n", encoding="utf-8")
    assert [name for name, _ in github_pr.collect_files(root)] == ["README.md", "inventory.ini"]


@pytest.mark.parametrize("field", ["title", "body"])
def test_pr_title_and_body_refuse_private_values(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, field: str,
) -> None:
    root = _stage(tmp_path, "# OpsDesk\n")
    monkeypatch.setenv("GITHUB_TOKEN", "dummy-not-real-token")
    plan = github_pr.make_plan(
        repo=REPO, base="main", base_sha="a" * 40, branch="atelier/opsdesk-doc",
        changes=root, allow_workflows=False,
    )

    def no_network(**_params: object) -> dict[str, object]:
        raise AssertionError("refus attendu avant tout appel réseau")

    monkeypatch.setattr(github_pr, "_api_request", no_network)
    texts = {"title": "Documentation OpsDesk", "body": "Description suffisante"}
    texts[field] += " — hôte vault.opsdesk.lan"
    with pytest.raises(github_pr.PublicationError, match="domaine_interne"):
        github_pr.publish_draft(
            repo=REPO, base="main", base_sha="a" * 40, branch="atelier/opsdesk-doc",
            changes=root, approve_repo=REPO, approve_manifest=plan["manifest_sha256"],
            **texts,
        )


def test_github_markdown_render_refuses_private_values() -> None:
    spec = json.loads(FIXTURE.read_text())
    spec["blocks"][1]["text"] = "Réseau du laboratoire : 192.168.150.0/24"
    with pytest.raises(ValueError, match="adresse_ipv4_privee"):
        render_markdown(json.dumps(spec))

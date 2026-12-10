"""No real Podman in unit tests: prove command isolation and refusals."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import pytest

from clawfedora import devops_lab as lab


def test_dry_run_never_uses_podman(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    (tmp_path / "main.tf").write_text('terraform { required_version = ">= 1.8.0" }')
    monkeypatch.setattr(lab.subprocess, "run", lambda *args, **kwargs: pytest.fail("no subprocess"))
    assert lab.run_lab(tmp_path, "terraform-fmt", None, False) == 0


@pytest.mark.parametrize("name", [
    ".env", "my.tfvars", "terraform.tfstate", "secret.pem", "id_ed25519",
])
def test_sensitive_files_refuse_snapshot(tmp_path: Path, name: str) -> None:
    (tmp_path / "main.tf").write_text("resource {}")
    (tmp_path / name).write_text("top secret")
    with pytest.raises(lab.LabRefusal, match="sensible"):
        lab.snapshot_manifest(tmp_path)


def test_symlink_file_and_directory_are_refused(tmp_path: Path) -> None:
    (tmp_path / "main.tf").write_text("test")
    (tmp_path / "alias.yaml").symlink_to(tmp_path / "main.tf")
    with pytest.raises(lab.LabRefusal, match="lié"):
        lab.snapshot_manifest(tmp_path)
    (tmp_path / "alias.yaml").unlink()
    (tmp_path / "linked-dir").symlink_to(tmp_path, target_is_directory=True)
    with pytest.raises(lab.LabRefusal, match="lié"):
        lab.snapshot_manifest(tmp_path)


def test_hidden_git_history_and_binary_are_not_copied(tmp_path: Path) -> None:
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "config").write_text("token")
    (tmp_path / "program.bin").write_bytes(b"bad")
    (tmp_path / "main.tf").write_text("safe")
    assert lab.snapshot_manifest(tmp_path) == (Path("main.tf"),)


def test_snapshot_byte_limit(tmp_path: Path) -> None:
    (tmp_path / "main.tf").write_bytes(b"x" * (lab.MAX_BYTES + 1))
    with pytest.raises(lab.LabRefusal, match="volumineux"):
        lab.snapshot_manifest(tmp_path)


@pytest.mark.parametrize("image", [
    "rockylinux:9",
    "rockylinux:latest",
    "localhost/test@sha256:nope",
    "../test@sha256:" + "a" * 64,
])
def test_reject_unpinned_or_suspicious_image(image: str) -> None:
    assert not lab.image_is_pinned(image)


def test_validation_commands_are_fixed(tmp_path: Path) -> None:
    manifest = (Path("main.tf"), Path(".github/workflows/ci.yml"), Path("run.sh"))
    assert lab.command_for("terraform-fmt", tmp_path, manifest) == [
        "terraform", "-chdir=/workspace", "fmt", "-check", "-recursive", "-no-color"
    ]
    validate = lab.command_for("terraform-validate", tmp_path, manifest)
    assert validate[:3] == ["sh", "-eu", "-c"]
    assert validate[-1] == "/workspace"
    assert "-backend=false" in validate[3] and "-lockfile=readonly" in validate[3]
    assert "-plugin-dir=/opt/clawfedora/terraform-providers" in validate[3]
    assert lab.command_for("ansible-lint", tmp_path, manifest)[1] == "--offline"
    assert lab.command_for("actionlint", tmp_path, manifest) == [
        "actionlint", "-no-color", "/workspace/.github/workflows/ci.yml",
    ]
    with pytest.raises(lab.LabRefusal, match="Aucun fichier Terraform"):
        lab.command_for("terraform-fmt", tmp_path, (Path("README.md"),))
    with pytest.raises(lab.LabRefusal, match="Aucun workflow"):
        lab.command_for("actionlint", tmp_path, (Path(".github/workflows/notes.md"),))
    assert lab.command_for("shellcheck", tmp_path, manifest) == [
        "shellcheck", "--", "/workspace/run.sh"
    ]
    with pytest.raises(lab.LabRefusal):
        lab.command_for("tool;rm", tmp_path, manifest)
    with pytest.raises(lab.LabRefusal):
        lab.command_for("hadolint", tmp_path, manifest)


def test_apply_uses_only_snapshot_and_offline_container(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    (tmp_path / "hello.sh").write_text("#!/bin/sh\necho hello\n")
    original = tmp_path / "hello.sh"
    image = "registry.example.net/rocky-validators@sha256:" + "a" * 64
    calls: list[list[str]] = []

    def fake_run(argv: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        calls.append(argv)
        if len(argv) >= 2 and argv[1] == "run":
            assert "--network=none" in argv
            assert "--read-only" in argv
            assert "--pull=never" in argv
            assert "--cap-drop=ALL" in argv
            assert "--userns=keep-id" in argv
            volume = argv[argv.index("--volume") + 1]
            assert volume.endswith(":/workspace:ro,Z")
            staged = Path(volume.split(":/workspace:", 1)[0])
            assert staged != tmp_path
            assert (staged / "hello.sh").read_bytes() == original.read_bytes()
            assert tmp_path.as_posix() not in " ".join(argv)
            assert argv[-3:] == ["shellcheck", "--", "/workspace/hello.sh"]
        return subprocess.CompletedProcess(argv, 0)

    monkeypatch.setattr(lab.os, "geteuid", lambda: 1000)
    monkeypatch.setattr(lab.shutil, "which", lambda _: "/usr/bin/podman")
    monkeypatch.setattr(lab.subprocess, "run", fake_run)
    assert lab.run_lab(tmp_path, "shellcheck", image, True) == 0
    assert [call[1] for call in calls] == ["image", "run", "rm"]


def test_apply_requires_user_and_immutable_image(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    (tmp_path / "main.tf").write_text("test")
    monkeypatch.setattr(lab.os, "geteuid", lambda: 1000)
    with pytest.raises(lab.LabRefusal, match="épinglée"):
        lab.run_lab(tmp_path, "terraform-fmt", "rocky:latest", True)
    monkeypatch.setattr(lab.os, "geteuid", lambda: 0)
    with pytest.raises(lab.LabRefusal, match="root"):
        lab.run_lab(tmp_path, "terraform-fmt", None, True)


def test_missing_image_refuses_without_pulling(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    (tmp_path / "main.tf").write_text("test")
    image = "registry.example.net/rocky-validators@sha256:" + "b" * 64
    monkeypatch.setattr(lab.os, "geteuid", lambda: 1000)
    monkeypatch.setattr(lab.shutil, "which", lambda _: "/usr/bin/podman")
    monkeypatch.setattr(
        lab.subprocess,
        "run",
        lambda *args, **kwargs: subprocess.CompletedProcess(args[0], 1),
    )
    with pytest.raises(lab.LabRefusal, match="aucun téléchargement"):
        lab.run_lab(tmp_path, "terraform-fmt", image, True)

def test_kubeconform_uses_only_offline_schemas_and_manifests(tmp_path: Path) -> None:
    manifest = (
        Path(".github/workflows/ci.yml"),
        Path("k8s/deployment.yaml"),
        Path("manifests/service.yml"),
        Path("notes.yaml"),
    )
    command = lab.command_for("kubeconform", tmp_path, manifest)
    assert command == [
        "kubeconform", "-strict", "-summary", "-schema-location", "/schemas",
        "/workspace/k8s/deployment.yaml", "/workspace/manifests/service.yml",
    ]
    assert "default" not in command
    with pytest.raises(lab.LabRefusal, match="Aucun manifeste"):
        lab.command_for("kubeconform", tmp_path, (Path("unrelated.yaml"),))


def test_pytest_runner_is_fixed_and_requires_project_tests(tmp_path: Path) -> None:
    files = (Path("app.py"), Path("tests/test_app.py"), Path("tests/helpers.py"))
    command = lab.command_for("pytest", tmp_path, files)
    assert command == [
        "python3", "-B", "-m", "pytest", "-q", "--disable-warnings",
        "--maxfail=1", "-p", "no:cacheprovider", "/workspace/tests/test_app.py",
    ]
    with pytest.raises(lab.LabRefusal, match="Aucun test Python"):
        lab.command_for("pytest", tmp_path, (Path("app.py"),))
    argv = lab.isolated_argv(
        "registry.example/validators@sha256:" + "a" * 64,
        tmp_path, command, "test-validator",
    )
    assert "--network=none" in argv and "--read-only" in argv
    assert "--cap-drop=ALL" in argv and "bash" not in argv


def test_terraform_validate_targets_unique_nested_root(tmp_path: Path) -> None:
    manifest = (Path("infra/main.tf"), Path("infra/modules/vm/main.tf"))
    command = lab.command_for("terraform-validate", tmp_path, manifest)
    assert command[-1] == "/workspace/infra"
    assert command[3].index("LAB_STAGE=fmt") < command[3].index("LAB_STAGE=init")
    assert command[3].index("LAB_STAGE=init") < command[3].index("LAB_STAGE=validate")
    for files in ((Path("notes.md"),), (Path("one/main.tf"), Path("two/main.tf"))):
        with pytest.raises(lab.LabRefusal, match="Racine Terraform"):
            lab.command_for("terraform-validate", tmp_path, files)


def test_terraform_lockfile_is_included_but_other_hidden_files_are_not(tmp_path: Path) -> None:
    (tmp_path / "main.tf").write_text("terraform {}")
    (tmp_path / ".terraform.lock.hcl").write_text("# provider lock")
    (tmp_path / ".hidden.tf").write_text("not included")
    assert lab.snapshot_manifest(tmp_path) == (Path(".terraform.lock.hcl"), Path("main.tf"))


def test_helm_lint_targets_the_unique_root_chart(tmp_path: Path) -> None:
    files = (Path("deploy/Chart.yaml"), Path("deploy/charts/redis/Chart.yaml"),
             Path("deploy/templates/_helpers.tpl"))
    assert lab.command_for("helm-lint", tmp_path, files) == [
        "helm", "lint", "--strict", "/workspace/deploy",
    ]
    with pytest.raises(lab.LabRefusal, match="ambigu"):
        lab.command_for("helm-lint", tmp_path, (Path("a/Chart.yaml"), Path("b/Chart.yaml")))
    with pytest.raises(lab.LabRefusal, match="absent"):
        lab.command_for("helm-lint", tmp_path, (Path("values.yaml"),))


def test_promtool_checks_rule_files_never_the_scrape_config(tmp_path: Path) -> None:
    files = (Path("prometheus/prometheus.yml"), Path("prometheus/rules/node.yml"),
             Path("api.rules.yaml"), Path("k8s/alerts.yaml"))
    assert lab.command_for("promtool-rules", tmp_path, files) == [
        "promtool", "check", "rules",
        "/workspace/prometheus/rules/node.yml", "/workspace/api.rules.yaml",
    ]
    with pytest.raises(lab.LabRefusal, match="Aucune règle"):
        lab.command_for("promtool-rules", tmp_path, (Path("prometheus/prometheus.yml"),))


def test_k6_inspect_parses_scripts_without_sending_load(tmp_path: Path) -> None:
    files = (Path("k6/smoke.js"), Path("web/app.js"), Path("tests/charge/pic.js"))
    command = lab.command_for("k6-inspect", tmp_path, files)
    assert command[:2] == ["sh", "-eu"]
    assert "k6 inspect --execution-requirements" in command[3]
    assert " run " not in command[3]
    assert command[4:] == ["clawfedora-k6", "/workspace/k6/smoke.js",
                           "/workspace/tests/charge/pic.js"]
    with pytest.raises(lab.LabRefusal, match="Aucun script k6"):
        lab.command_for("k6-inspect", tmp_path, (Path("web/app.js"),))


def test_load_scripts_and_helm_templates_enter_the_snapshot(tmp_path: Path) -> None:
    (tmp_path / "k6").mkdir()
    (tmp_path / "k6" / "smoke.js").write_text("export default function () {}\n")
    (tmp_path / "chart" / "templates").mkdir(parents=True)
    helpers = tmp_path / "chart" / "templates" / "_helpers.tpl"
    helpers.write_text('{{- define "x" -}}{{- end -}}\n')
    manifest = lab.snapshot_manifest(tmp_path)
    assert Path("k6/smoke.js") in manifest
    assert Path("chart/templates/_helpers.tpl") in manifest

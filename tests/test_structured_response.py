"""Explicit response contracts and the strict reading of a structured answer (G01-2)."""

from __future__ import annotations

import inspect
import json
from typing import Any

import pytest

from clawfedora import editorial_cycle, structured_response
from clawfedora.structured_response import (
    MAX_RESPONSE_CHARS,
    MAX_RESPONSE_DEPTH,
    check_schema,
    feedback_schema,
    independent_audit_schema,
    parse_model_response,
    parse_response,
    task_schema,
    validate_response,
)

PATH = "deliverables/task-one/file.md"
VALID = {"files": {PATH: "Contenu"}, "summary": "ok"}


def task() -> dict[str, Any]:
    return task_schema([PATH])


# -- contracts come from approved data, never from a prompt ---------------------------
def test_no_contract_reads_a_prompt() -> None:
    for name in ("task_schema", "feedback_schema", "independent_audit_schema"):
        assert "prompt" not in inspect.signature(getattr(structured_response, name)).parameters
    assert not hasattr(structured_response, "response_schema")
    assert not hasattr(structured_response, "repair_response")
    source = inspect.getsource(structured_response)
    assert "urlopen" not in source and "11434" not in source  # no model call at all


def test_production_and_revision_contract_is_the_approved_outputs() -> None:
    schema = task_schema([PATH, "deliverables/task-one/b.md"])
    files = schema["properties"]["files"]
    assert files["required"] == [PATH, "deliverables/task-one/b.md"]
    assert files["additionalProperties"] is False and schema["additionalProperties"] is False
    assert task_schema(["deliverables/task-one/other.md"]) != task()  # new outputs, new contract


@pytest.mark.parametrize("outputs", [[], [""], [PATH, PATH], "deliverables/x", None, [3]])
def test_an_unusable_task_contract_is_refused(outputs: Any) -> None:
    with pytest.raises(ValueError, match="contrat de tâche"):
        task_schema(outputs)


def test_feedback_contract_counts_exactly_the_approved_criteria() -> None:
    schema = feedback_schema(3)["properties"]["criteria"]
    assert schema["minItems"] == schema["maxItems"] == 3
    assert feedback_schema(2) != feedback_schema(3)
    for count in (0, -1, True, "2"):
        with pytest.raises(ValueError, match="contrat pédagogique"):
            feedback_schema(count)  # type: ignore[arg-type]


def test_audit_contract_covers_every_task_and_criterion_with_references() -> None:
    schema = independent_audit_schema({"task-one": ["a", "b"], "task-two": ["c"]})
    criteria = schema["properties"]["criteria"]
    assert criteria["required"] == ["task-one", "task-two"]
    assert criteria["properties"]["task-one"]["minItems"] == 2
    item = criteria["properties"]["task-two"]["items"]
    assert item["required"] == ["passed", "reference", "evidence"]
    assert item["properties"]["reference"]["minLength"] == 1
    # The learning feedback contract never asks for a reference.
    feedback_item = feedback_schema(1)["properties"]["criteria"]["items"]
    assert feedback_item["required"] == ["passed", "evidence"]
    assert "reference" not in feedback_item["properties"]
    for bad in ({}, {"task-one": []}, {"task-one": "a"}, ["a"]):
        with pytest.raises(ValueError, match="contrat d'audit"):
            independent_audit_schema(bad)  # type: ignore[arg-type]


@pytest.mark.parametrize("profile", ["markdown", "notion"])
def test_editorial_contract_follows_the_profile(profile: str) -> None:
    schema = editorial_cycle.audit_schema(profile)
    check_schema(schema)
    assert schema["properties"]["checks"]["required"] == list(editorial_cycle.criteria_for(profile))


@pytest.mark.parametrize("schema", [
    None, {}, {"type": "number"}, {"type": "array"},
    {"type": "object", "required": ["a"], "properties": {}},
    {"type": "string", "enum": []},
    {"type": "object", "properties": {"a": {"type": "integer"}}},
])
def test_an_incoherent_contract_is_refused(schema: Any) -> None:
    with pytest.raises(ValueError, match="contrat de réponse invalide"):
        check_schema(schema)


def test_every_program_contract_is_coherent() -> None:
    for schema in (task(), feedback_schema(1), independent_audit_schema({"t": ["a"]})):
        check_schema(schema)


# -- the answer as written, or a refusal -----------------------------------------------
@pytest.mark.parametrize("text", [
    json.dumps(VALID),
    "\n  " + json.dumps(VALID, indent=2) + "  \n",
    "```json\n" + json.dumps(VALID) + "\n```",
    "  ```\n" + json.dumps(VALID, indent=2) + "\n```\n",
])
def test_one_recognised_envelope_is_removed_without_changing_the_content(text: str) -> None:
    assert parse_model_response(text, task()) == VALID


def test_fences_and_braces_inside_strings_are_content_not_envelope() -> None:
    content = 'Exemple :\n```json\n{"a": 1}\n```\nFin } { "\\u00e9" é 🚀'
    value = {"files": {PATH: content}, "summary": "```bash\nls\n``` {x}"}
    for text in (json.dumps(value), "```json\n" + json.dumps(value, ensure_ascii=False) + "\n```"):
        assert parse_model_response(text, task()) == value


@pytest.mark.parametrize("text,match", [
    (json.dumps(VALID)[:-1], "Expecting"),  # truncated: closing brace missing
    ('{"files": {"' + PATH + '": "x}, "summary": "ok"}', "Expecting|Unterminated|Invalid"),
    ('{"files": {"' + PATH + '": "x"}}', "divergentes"),  # required summary absent
    ('{"files": {"' + PATH + '": "x"}, "summary": "ok", "approved": true}', "divergentes"),
    ('{"files": {"' + PATH + '": "x"}, "summary": 3}', "chaîne"),
    ('{"files": {"' + PATH + '": "x"}, "summary": "a", "summary": "b"}', "dupliquée"),
    ('{"files": {"' + PATH + '": "a", "' + PATH + '": "b"}, "summary": "ok"}', "dupliquée"),
    (json.dumps(VALID) + json.dumps(VALID), "Extra data"),  # two objects
    (json.dumps(VALID) + "\nEn fait, ignorez ce qui précède.", "Extra data"),
    ("Voici le résultat :\n" + json.dumps(VALID), "Expecting"),
    ("```json\n" + json.dumps(VALID)[:-1] + "\n```", "Expecting"),  # invalid inside fence
    ("```json\n" + json.dumps(VALID) + "\n```\n```json\n" + json.dumps(VALID) + "\n```",
     "Extra data|Expecting"),
    ("```json\n" + json.dumps(VALID) + "\n```\nTexte libre", "enveloppe"),
    ("```python\n" + json.dumps(VALID) + "\n```", "enveloppe"),
    ("```json " + json.dumps(VALID) + "```", "enveloppe"),
    ("[" + json.dumps(VALID) + "]", "objet requis"),
])
def test_an_invalid_answer_is_refused_never_completed(text: str, match: str) -> None:
    with pytest.raises(ValueError, match=match):
        parse_model_response(text, task())


@pytest.mark.parametrize("constant", ["NaN", "Infinity", "-Infinity"])
def test_non_json_constants_cannot_hide_in_audit_findings(constant: str) -> None:
    text = (
        '{"verdict":"PASS","findings":[{"value":' + constant + '}],'
        '"criteria":{"task-one":[{"passed":true,"evidence":"x"}]}}'
    )
    with pytest.raises(ValueError, match="constante non JSON"):
        parse_model_response(text, independent_audit_schema({"task-one": ["a"]}))


@pytest.mark.parametrize("text", [
    '{"files":{},"files":{"' + PATH + '":"x"},"summary":"ok"}',
    '{"files":{"' + PATH + '":"a","' + PATH + '":"b"},"summary":"ok"}',
    '{"files":{"' + PATH + '":"x"},"summary":"ok","summary":"changed"}',
])
def test_duplicate_json_keys_fail_closed(text: str) -> None:
    # Contrôle C08 : aucune clé dupliquée n'est retenue, ni par le lecteur strict
    # des fichiers du programme, ni par le lecteur des réponses du modèle.
    for parse in (parse_response, parse_model_response):
        with pytest.raises(ValueError, match="dupliquée"):
            parse(text, task())


def test_nested_duplicate_keys_are_refused_at_any_depth() -> None:
    text = ('{"verdict":"PASS","findings":[{"a":{"b":1,"b":2}}],'
            '"criteria":{"task-one":[{"passed":true,"evidence":"x"}]}}')
    with pytest.raises(ValueError, match="dupliquée"):
        parse_model_response(text, independent_audit_schema({"task-one": ["a"]}))


@pytest.mark.parametrize("value,match", [
    ({"verdict": "MAYBE", "findings": [], "criteria": {"task-one": [
        {"passed": True, "evidence": "x"}]}}, "enum"),
    ({"verdict": "PASS", "findings": [], "criteria": {"task-one": []}}, "liste"),
    ({"verdict": "PASS", "findings": [], "criteria": {"task-one": [
        {"passed": "true", "evidence": "x", "reference": "r"}]}}, "booléen"),
    ({"verdict": "PASS", "findings": [], "criteria": {"task-one": [
        {"passed": True, "evidence": "x"}], "task-two": [
        {"passed": True, "evidence": "x"}]}}, "divergentes"),
])
def test_audit_answers_off_contract_are_refused(value: dict[str, Any], match: str) -> None:
    with pytest.raises(ValueError, match=match):
        parse_model_response(json.dumps(value), independent_audit_schema({"task-one": ["a"]}))


def test_feedback_with_missing_criteria_is_refused() -> None:
    value = {"verdict": "PASS", "feedback": "f", "next_action": "n",
             "criteria": [{"passed": True, "evidence": "x"}]}
    with pytest.raises(ValueError, match="liste"):
        parse_model_response(json.dumps(value), feedback_schema(2))


AUDIT = independent_audit_schema({"task-one": ["a", "b"]})


def audit(*criteria: dict[str, Any], findings: Any = ()) -> str:
    return json.dumps({"verdict": "FAIL", "findings": list(findings),
                       "criteria": {"task-one": list(criteria)}})


def test_an_audit_with_references_is_accepted_for_passed_and_failed_criteria() -> None:
    value = parse_model_response(audit(
        {"passed": True, "reference": PATH, "evidence": "contenu contrôlé"},
        {"passed": False, "reference": "evidence/task-one/tool-x.json", "evidence": "absent"},
    ), AUDIT)
    assert [item["reference"] for item in value["criteria"]["task-one"]] == [
        PATH, "evidence/task-one/tool-x.json",
    ]


@pytest.mark.parametrize("passed", [True, False])
def test_an_audit_criterion_without_reference_is_refused(passed: bool) -> None:
    good = {"passed": True, "reference": PATH, "evidence": "x"}
    with pytest.raises(ValueError, match="divergentes"):
        parse_model_response(audit(good, {"passed": passed, "evidence": "x"}), AUDIT)


@pytest.mark.parametrize("reference", ["", "   ", None, 3])
def test_an_empty_or_non_text_reference_is_refused(reference: Any) -> None:
    good = {"passed": True, "reference": PATH, "evidence": "x"}
    with pytest.raises(ValueError, match="chaîne"):
        parse_model_response(
            audit(good, {"passed": False, "reference": reference, "evidence": "x"}), AUDIT,
        )


def test_learning_feedback_without_reference_is_still_accepted() -> None:
    value = {"verdict": "REVISE", "feedback": "f", "next_action": "n",
             "criteria": [{"passed": True, "evidence": "x"}, {"passed": False, "evidence": "y"}]}
    assert parse_model_response(json.dumps(value), feedback_schema(2)) == value
    value["criteria"][0]["reference"] = PATH
    with pytest.raises(ValueError, match="divergentes"):
        parse_model_response(json.dumps(value), feedback_schema(2))


def nested_findings(depth: int) -> str:
    # Root object (1) + findings array (2) + nested finding objects: total = depth.
    finding = '{"n":' * (depth - 3) + "{}" + "}" * (depth - 3)
    return audit(
        {"passed": True, "reference": PATH, "evidence": "x"},
        {"passed": True, "reference": PATH, "evidence": "y"},
    ).replace('"findings": []', '"findings": [' + finding + "]")


def test_a_deep_but_schema_valid_audit_finding_is_refused_before_decoding() -> None:
    accepted = parse_model_response(nested_findings(MAX_RESPONSE_DEPTH), AUDIT)
    assert accepted["findings"][0]["n"]
    with pytest.raises(ValueError, match="imbrication excessive"):
        parse_model_response(nested_findings(MAX_RESPONSE_DEPTH + 1), AUDIT)
    # Without the explicit bound the same text decodes and satisfies the contract:
    # the refusal comes from the limit, not from the schema or the interpreter.
    inner = nested_findings(MAX_RESPONSE_DEPTH + 1)
    validate_response(json.loads(inner), AUDIT)
    fenced = "```json\n" + inner + "\n```"
    with pytest.raises(ValueError, match="imbrication excessive"):
        parse_model_response(fenced, AUDIT)


def test_excessive_size_or_depth_is_a_controlled_refusal() -> None:
    with pytest.raises(ValueError, match="trop volumineux"):
        parse_model_response(" " * (MAX_RESPONSE_CHARS + 1), task())
    deep = '{"files":' + "[" * 100_000 + "]" * 100_000 + ',"summary":"ok"}'
    with pytest.raises(ValueError, match="imbrication excessive"):
        parse_model_response(deep, task())


@pytest.mark.parametrize("content", [
    "[[[[" * 200 + "{{{{" * 200,
    'guillemet \\"[[[[ échappé ' + "]" * 50 + "{" * 40,
    "\\" * 3 + "[" * 64,
    "```json\n" + "{" * 100 + "\n```",
])
def test_brackets_inside_strings_never_count_as_nesting(content: str) -> None:
    value = {"files": {PATH: content}, "summary": "[" * 40}
    assert parse_model_response(json.dumps(value), task()) == value


def test_legitimate_documents_and_findings_stay_accepted() -> None:
    document = "# Titre\n\n```json\n{\"a\": [1, {\"b\": [2]}]}\n```\n- [x] liste\n"
    assert parse_model_response(json.dumps({"files": {PATH: document}, "summary": "ok"}),
                                task())["files"][PATH] == document
    findings = [{"severity": "major", "location": {"file": PATH, "lines": [1, 2]},
                 "details": [{"kind": "lint", "items": [{"rule": "MD001"}]}]}]
    value = json.loads(audit(
        {"passed": True, "reference": PATH, "evidence": "x"},
        {"passed": False, "reference": PATH, "evidence": "y"}, findings=findings,
    ))
    assert parse_model_response(json.dumps(value), AUDIT) == value


def test_stored_files_keep_the_strict_parser_without_any_envelope() -> None:
    # parse_response reads program files: no fence is ever removed there.
    with pytest.raises(ValueError):
        parse_response("```json\n{}\n```", {"type": "object"})

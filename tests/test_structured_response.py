"""Explicit response contracts and the strict reading of a structured answer (G01-2)."""

from __future__ import annotations

import inspect
import json
from typing import Any

import pytest

from clawfedora import editorial_cycle, structured_response
from clawfedora.structured_response import (
    MAX_RESPONSE_CHARS,
    check_schema,
    feedback_schema,
    independent_audit_schema,
    parse_model_response,
    parse_response,
    task_schema,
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
    assert "reference" in criteria["properties"]["task-two"]["items"]["properties"]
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
        {"passed": "true", "evidence": "x"}]}}, "booléen"),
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


def test_excessive_size_or_depth_is_a_controlled_refusal() -> None:
    with pytest.raises(ValueError, match="trop volumineux"):
        parse_model_response(" " * (MAX_RESPONSE_CHARS + 1), task())
    deep = '{"files":' + "[" * 100_000 + "]" * 100_000 + ',"summary":"ok"}'
    # Selon l'interpréteur, le décodeur refuse l'imbrication ou la construit :
    # dans les deux cas le refus reste une ValueError contrôlée, jamais un crash.
    with pytest.raises(ValueError, match="imbrication|divergente|objet requis"):
        parse_model_response(deep, task())


def test_stored_files_keep_the_strict_parser_without_any_envelope() -> None:
    # parse_response reads program files: no fence is ever removed there.
    with pytest.raises(ValueError):
        parse_response("```json\n{}\n```", {"type": "object"})

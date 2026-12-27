"""Integration tests for suite execution, golden updates, and output formatters."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from promptdiff.formatters import (
    format_json,
    format_suite_markdown,
    format_suite_sarif,
    format_suite_terminal,
)
from promptdiff.suite import SuiteError, run_suite


def test_suite_pass_and_formatters(tmp_path: Path) -> None:
    golden = tmp_path / "golden.json"
    golden.write_text('{\n  "ok": true,\n  "score": 0.95\n}', encoding="utf-8")
    suite_file = tmp_path / "suite.json"
    suite_file.write_text(
        json.dumps(
            {
                "name": "demo",
                "cases": [
                    {
                        "id": "c1",
                        "description": "passing case",
                        "expected_file": "golden.json",
                        "mock": {"response": {"ok": True, "score": 0.95}},
                        "schema": {
                            "type": "object",
                            "required": ["ok", "score"],
                            "properties": {
                                "ok": {"type": "boolean"},
                                "score": {"type": "number"},
                            },
                        },
                        "rubric": {"min_rouge_l": 0.95, "max_token_delta": 0},
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    report = run_suite(suite_file)
    assert report.ok
    assert report.passed == 1
    assert report.failed == 0

    term = format_suite_terminal(report)
    assert "[PASS] c1" in term
    md = format_suite_markdown(report)
    assert "| `c1` | PASS |" in md
    parsed_json = json.loads(format_json(report.to_dict()))
    assert parsed_json["summary"]["status"] == "pass"

    sarif = json.loads(format_suite_sarif(report))
    assert sarif["version"] == "2.1.0"
    assert sarif["runs"][0]["results"] == []


def test_suite_sarif_contains_results_on_failure(tmp_path: Path) -> None:
    suite_file = tmp_path / "fail_suite.json"
    suite_file.write_text(
        json.dumps(
            {
                "name": "failing-demo",
                "cases": [
                    {
                        "id": "bad-schema",
                        "prompt": "Return JSON",
                        "mock": {"response": '{"status": "broken"}'},
                        "schema": {
                            "type": "object",
                            "required": ["status", "code"],
                            "properties": {
                                "status": {"type": "string", "enum": ["ok"]},
                                "code": {"type": "integer"},
                            },
                        },
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    report = run_suite(suite_file)
    assert not report.ok
    assert report.failed == 1

    sarif = json.loads(format_suite_sarif(report))
    assert sarif["version"] == "2.1.0"
    assert sarif["$schema"].endswith("sarif-schema-2.1.0.json")
    results = sarif["runs"][0]["results"]
    assert len(results) == 2
    rule_ids = {r["ruleId"] for r in results}
    assert rule_ids == {"schema.enum", "schema.required"}
    for item in results:
        loc = item["locations"][0]["physicalLocation"]
        assert loc["artifactLocation"]["uri"]
        assert loc["region"]["startLine"] >= 1


def test_suite_update_golden(tmp_path: Path) -> None:
    golden = tmp_path / "expected.txt"
    golden.write_text("old answer", encoding="utf-8")
    suite_file = tmp_path / "suite.json"
    suite_file.write_text(
        json.dumps(
            {
                "name": "update-test",
                "cases": [
                    {
                        "id": "g1",
                        "expected_file": "expected.txt",
                        "actual": "new approved answer",
                        "rubric": {"exact_match": True},
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    before = run_suite(suite_file)
    assert not before.ok

    updated = run_suite(suite_file, update_golden=True)
    assert updated.ok
    assert updated.updated_golden == 1
    assert golden.read_text(encoding="utf-8") == "new approved answer"


def test_suite_invalid_inputs_raise(tmp_path: Path) -> None:
    with pytest.raises(SuiteError):
        run_suite(tmp_path / "missing.json")

    bad_json = tmp_path / "bad.json"
    bad_json.write_text("{oops", encoding="utf-8")
    with pytest.raises(SuiteError):
        run_suite(bad_json)

    empty_cases = tmp_path / "empty.json"
    empty_cases.write_text('{"name": "x", "cases": []}', encoding="utf-8")
    with pytest.raises(SuiteError):
        run_suite(empty_cases)

"""Tests for rubric checks and offline deterministic mock runner."""

from __future__ import annotations

from pathlib import Path

from promptdiff.mock_runner import render_prompt_template, run_mock_case
from promptdiff.rubric import evaluate_rubric


def test_rubric_keywords_and_regex_pass_and_fail() -> None:
    checks, sim = evaluate_rubric(
        "Order ORD-4200 confirmed with total $19.99.",
        {
            "contains": ["confirmed", "total"],
            "not_contains": ["error", "failed"],
            "regex_match": [r"ORD-\d{4}"],
            "regex_exclude": [r"SSN:\d+"],
            "min_tokens": 5,
            "max_tokens": 30,
        },
        expected="Order ORD-4200 confirmed with total $19.99.",
    )
    assert sim is not None and sim.exact_match
    assert all(c.passed for c in checks)

    fail_checks, _ = evaluate_rubric(
        "error: missing invoice",
        {
            "contains": ["confirmed"],
            "not_contains": ["error"],
            "regex_match": [r"[unclosed"],
        },
    )
    assert len(fail_checks) == 3
    assert not any(c.passed for c in fail_checks)


def test_rubric_json_malformed_and_schema_violation() -> None:
    checks, _ = evaluate_rubric(
        "{not valid json",
        {"require_json": True},
        schema={"type": "object"},
    )
    assert len(checks) == 1
    assert checks[0].rule_id == "json.valid"
    assert not checks[0].passed


def test_rubric_thresholds_with_expected() -> None:
    checks, _ = evaluate_rubric(
        "short text",
        {"min_jaccard": 0.9, "min_rouge_l": 0.9, "max_token_delta": 1},
        expected="a much longer reference sentence with many extra tokens",
    )
    assert all(not c.passed for c in checks)
    assert {c.rule_id for c in checks} == {
        "similarity.jaccard",
        "similarity.rouge_l",
        "tokens.max_delta",
    }


def test_mock_runner_is_deterministic(tmp_path: Path) -> None:
    rendered = render_prompt_template("Hello {{name}}!", {"name": "Ada"})
    assert rendered == "Hello Ada!"

    case = {
        "prompt": "Classify {{item}}",
        "variables": {"item": "refund request"},
        "mock": {
            "seed": "v1",
            "responses": ["billing", "support", "sales", "security"],
        },
    }
    first = run_mock_case(case, base_dir=tmp_path)
    second = run_mock_case(case, base_dir=tmp_path)
    assert first == second
    assert first in {"billing", "support", "sales", "security"}

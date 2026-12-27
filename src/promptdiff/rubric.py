"""Rubric evaluation rules for prompt outputs (keywords, regex, bounds, schema)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from promptdiff.schema import parse_json_text, validate_json_schema
from promptdiff.similarity import SimilarityReport, compare_texts
from promptdiff.tokens import estimate_tokens


@dataclass(frozen=True)
class CheckResult:
    """Outcome of a single rubric or regression assertion."""

    rule_id: str
    passed: bool
    message: str
    severity: str = "error"  # "error" | "warning"

    def to_dict(self) -> dict[str, str | bool]:
        return {
            "rule_id": self.rule_id,
            "passed": self.passed,
            "message": self.message,
            "severity": self.severity,
        }


def evaluate_rubric(
    actual: str,
    rubric: dict[str, Any],
    *,
    expected: str | None = None,
    schema: dict[str, Any] | None = None,
) -> tuple[list[CheckResult], SimilarityReport | None]:
    """Evaluate ``actual`` output against a rubric specification dictionary.

    Supported rubric keys:
    - ``contains``: list[str] required substrings
    - ``not_contains``: list[str] forbidden substrings
    - ``case_sensitive``: bool (default ``False``)
    - ``regex_match``: list[str] patterns that must match
    - ``regex_exclude``: list[str] patterns that must NOT match
    - ``min_tokens``: int
    - ``max_tokens``: int
    - ``max_token_delta``: int (requires ``expected``)
    - ``min_jaccard``: float in [0, 1] (requires ``expected``)
    - ``min_rouge_l``: float in [0, 1] (requires ``expected``)
    - ``exact_match``: bool (requires ``expected``)
    - ``require_json``: bool
    - ``schema``: inline JSON schema dict (used if ``schema`` arg is omitted)
    """
    checks: list[CheckResult] = []
    case_sensitive = bool(rubric.get("case_sensitive", False))
    haystack = actual if case_sensitive else actual.lower()

    for keyword in rubric.get("contains", []):
        needle = keyword if case_sensitive else str(keyword).lower()
        found = needle in haystack
        checks.append(
            CheckResult(
                rule_id="rubric.contains",
                passed=found,
                message=(
                    f"contains required keyword {keyword!r}"
                    if found
                    else f"missing required keyword {keyword!r}"
                ),
            )
        )

    for forbidden in rubric.get("not_contains", []):
        needle = forbidden if case_sensitive else str(forbidden).lower()
        absent = needle not in haystack
        checks.append(
            CheckResult(
                rule_id="rubric.not_contains",
                passed=absent,
                message=(
                    f"excluded forbidden keyword {forbidden!r}"
                    if absent
                    else f"found forbidden keyword {forbidden!r}"
                ),
            )
        )

    re_flags = 0 if case_sensitive else re.IGNORECASE
    for pattern in rubric.get("regex_match", []):
        try:
            matched = re.search(str(pattern), actual, flags=re_flags) is not None
            checks.append(
                CheckResult(
                    rule_id="rubric.regex_match",
                    passed=matched,
                    message=(
                        f"matched pattern {pattern!r}"
                        if matched
                        else f"output did not match required pattern {pattern!r}"
                    ),
                )
            )
        except re.error as exc:
            checks.append(
                CheckResult(
                    rule_id="rubric.regex_match",
                    passed=False,
                    message=f"invalid regex pattern {pattern!r}: {exc}",
                )
            )

    for pattern in rubric.get("regex_exclude", []):
        try:
            matched = re.search(str(pattern), actual, flags=re_flags) is not None
            checks.append(
                CheckResult(
                    rule_id="rubric.regex_exclude",
                    passed=not matched,
                    message=(
                        f"excluded pattern {pattern!r}"
                        if not matched
                        else f"output matched forbidden pattern {pattern!r}"
                    ),
                )
            )
        except re.error as exc:
            checks.append(
                CheckResult(
                    rule_id="rubric.regex_exclude",
                    passed=False,
                    message=f"invalid regex pattern {pattern!r}: {exc}",
                )
            )

    token_count = estimate_tokens(actual)
    if "min_tokens" in rubric:
        min_tokens = int(rubric["min_tokens"])
        ok = token_count >= min_tokens
        checks.append(
            CheckResult(
                rule_id="tokens.min",
                passed=ok,
                message=f"estimated tokens {token_count} {'>=' if ok else '<'} min {min_tokens}",
            )
        )
    if "max_tokens" in rubric:
        max_tokens = int(rubric["max_tokens"])
        ok = token_count <= max_tokens
        checks.append(
            CheckResult(
                rule_id="tokens.max",
                passed=ok,
                message=f"estimated tokens {token_count} {'<=' if ok else '>'} max {max_tokens}",
            )
        )

    effective_schema = schema if schema is not None else rubric.get("schema")
    if rubric.get("require_json") or effective_schema is not None:
        parsed, parse_err = parse_json_text(actual)
        if parse_err is not None:
            checks.append(
                CheckResult(
                    rule_id="json.valid",
                    passed=False,
                    message=parse_err,
                )
            )
        else:
            checks.append(
                CheckResult(
                    rule_id="json.valid",
                    passed=True,
                    message="output is valid JSON",
                )
            )
            if isinstance(effective_schema, dict):
                violations = validate_json_schema(parsed, effective_schema)
                if not violations:
                    checks.append(
                        CheckResult(
                            rule_id="schema.valid",
                            passed=True,
                            message="output satisfies JSON schema",
                        )
                    )
                else:
                    for v in violations:
                        checks.append(
                            CheckResult(
                                rule_id=f"schema.{v.keyword}",
                                passed=False,
                                message=f"{v.path}: {v.message}",
                            )
                        )

    similarity: SimilarityReport | None = None
    if expected is not None:
        similarity = compare_texts(expected, actual)
        if rubric.get("exact_match"):
            ok = similarity.exact_match
            checks.append(
                CheckResult(
                    rule_id="similarity.exact_match",
                    passed=ok,
                    message="exact match passed" if ok else "output differs from golden snapshot",
                )
            )
        if "min_jaccard" in rubric:
            threshold = float(rubric["min_jaccard"])
            ok = similarity.jaccard >= threshold
            checks.append(
                CheckResult(
                    rule_id="similarity.jaccard",
                    passed=ok,
                    message=(
                        f"Jaccard {similarity.jaccard:.3f} {'>=' if ok else '<'} "
                        f"threshold {threshold:.3f}"
                    ),
                )
            )
        if "min_rouge_l" in rubric:
            threshold = float(rubric["min_rouge_l"])
            ok = similarity.rouge_l.f1 >= threshold
            checks.append(
                CheckResult(
                    rule_id="similarity.rouge_l",
                    passed=ok,
                    message=(
                        f"ROUGE-L F1 {similarity.rouge_l.f1:.3f} {'>=' if ok else '<'} "
                        f"threshold {threshold:.3f}"
                    ),
                )
            )
        if "max_token_delta" in rubric:
            max_delta = int(rubric["max_token_delta"])
            abs_delta = abs(similarity.token_delta.delta)
            ok = abs_delta <= max_delta
            checks.append(
                CheckResult(
                    rule_id="tokens.max_delta",
                    passed=ok,
                    message=(
                        f"|token delta| {abs_delta} {'<=' if ok else '>'} max {max_delta} "
                        f"(signed: {similarity.token_delta.delta:+d})"
                    ),
                )
            )

    return checks, similarity

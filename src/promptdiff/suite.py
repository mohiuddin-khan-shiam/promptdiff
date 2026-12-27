"""Regression suite execution, diff report construction, and golden snapshot locking."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from promptdiff.mock_runner import MockRunnerError, run_mock_case
from promptdiff.rubric import CheckResult, evaluate_rubric
from promptdiff.schema import JsonDiffEntry, diff_json_values, parse_json_text
from promptdiff.similarity import SimilarityReport, compare_texts, unified_diff_lines


class SuiteError(ValueError):
    """Raised when a suite file is missing, malformed, or violates suite structure."""


@dataclass(frozen=True)
class CaseResult:
    """Execution result for one test case inside a regression suite."""

    case_id: str
    description: str
    passed: bool
    checks: list[CheckResult]
    similarity: SimilarityReport | None = None
    source_file: str = ""
    line: int = 1
    expected_preview: str = ""
    actual_preview: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.case_id,
            "description": self.description,
            "passed": self.passed,
            "source_file": self.source_file,
            "line": self.line,
            "checks": [c.to_dict() for c in self.checks],
            "similarity": self.similarity.to_dict() if self.similarity is not None else None,
        }


@dataclass(frozen=True)
class SuiteReport:
    """Aggregate report for a full regression suite run."""

    suite_name: str
    suite_file: str
    total: int
    passed: int
    failed: int
    cases: list[CaseResult] = field(default_factory=list)
    updated_golden: int = 0

    @property
    def ok(self) -> bool:
        return self.failed == 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "suite_name": self.suite_name,
            "suite_file": self.suite_file,
            "summary": {
                "total": self.total,
                "passed": self.passed,
                "failed": self.failed,
                "updated_golden": self.updated_golden,
                "status": "pass" if self.ok else "fail",
            },
            "cases": [c.to_dict() for c in self.cases],
        }


@dataclass(frozen=True)
class DiffReport:
    """Result of comparing a baseline file against a candidate file."""

    base_path: str
    candidate_path: str
    similarity: SimilarityReport
    diff_lines: list[str]
    json_diffs: list[JsonDiffEntry]
    checks: list[CheckResult]

    @property
    def ok(self) -> bool:
        return all(c.passed for c in self.checks)

    def to_dict(self) -> dict[str, Any]:
        return {
            "base_path": self.base_path,
            "candidate_path": self.candidate_path,
            "status": "pass" if self.ok else "fail",
            "similarity": self.similarity.to_dict(),
            "checks": [c.to_dict() for c in self.checks],
            "json_diffs": [d.to_dict() for d in self.json_diffs],
            "unified_diff": self.diff_lines,
        }


def _preview(text: str, limit: int = 160) -> str:
    single = " ".join(text.split())
    return single if len(single) <= limit else single[: limit - 3] + "..."


def _resolve_expected(case: dict[str, Any], base_dir: Path) -> str | None:
    if "expected" in case:
        exp = case["expected"]
        return json.dumps(exp, indent=2, sort_keys=True) if not isinstance(exp, str) else exp
    if "expected_file" in case:
        exp_path = base_dir / str(case["expected_file"])
        if not exp_path.is_file():
            raise SuiteError(f"expected_file not found: {exp_path}")
        return exp_path.read_text(encoding="utf-8")
    return None


def _resolve_schema(case: dict[str, Any], base_dir: Path) -> dict[str, Any] | None:
    if "schema" in case:
        schema = case["schema"]
        if not isinstance(schema, dict):
            raise SuiteError(f"case {case.get('id', '?')!r}: 'schema' must be a JSON object")
        return schema
    if "schema_file" in case:
        schema_path = base_dir / str(case["schema_file"])
        if not schema_path.is_file():
            raise SuiteError(f"schema_file not found: {schema_path}")
        parsed, err = parse_json_text(schema_path.read_text(encoding="utf-8"))
        if err is not None or not isinstance(parsed, dict):
            raise SuiteError(f"invalid schema_file {schema_path}: {err or 'expected JSON object'}")
        return parsed
    return None


def load_suite(suite_path: Path) -> dict[str, Any]:
    """Load and validate a regression suite JSON file."""
    if not suite_path.is_file():
        raise SuiteError(f"suite file not found: {suite_path}")
    raw = suite_path.read_text(encoding="utf-8")
    parsed, err = parse_json_text(raw)
    if err is not None:
        raise SuiteError(f"failed to parse suite {suite_path}: {err}")
    if not isinstance(parsed, dict):
        raise SuiteError("suite file root must be a JSON object")
    cases = parsed.get("cases")
    if not isinstance(cases, list) or not cases:
        raise SuiteError("suite file must contain a non-empty 'cases' array")
    return parsed


def run_suite(suite_path: Path, *, update_golden: bool = False) -> SuiteReport:
    """Execute all cases in ``suite_path`` and return a ``SuiteReport``."""
    data = load_suite(suite_path)
    base_dir = suite_path.parent
    suite_name = str(data.get("name", suite_path.stem))
    raw_defaults = data.get("defaults")
    defaults: dict[str, Any] = raw_defaults if isinstance(raw_defaults, dict) else {}
    raw_default_rubric = defaults.get("rubric")
    default_rubric: dict[str, Any] = (
        raw_default_rubric if isinstance(raw_default_rubric, dict) else {}
    )

    results: list[CaseResult] = []
    updated_count = 0

    for idx, case in enumerate(data["cases"], start=1):
        if not isinstance(case, dict):
            raise SuiteError(f"case #{idx} must be a JSON object")
        case_id = str(case.get("id", f"case-{idx}"))
        description = str(case.get("description", ""))
        source_file = str(case.get("actual_file", case.get("prompt_file", suite_path.name)))

        try:
            actual = run_mock_case(case, base_dir=base_dir, defaults=defaults)
        except MockRunnerError as exc:
            results.append(
                CaseResult(
                    case_id=case_id,
                    description=description,
                    passed=False,
                    checks=[CheckResult(rule_id="runner.error", passed=False, message=str(exc))],
                    source_file=source_file,
                )
            )
            continue

        if update_golden and "expected_file" in case:
            exp_path = base_dir / str(case["expected_file"])
            exp_path.parent.mkdir(parents=True, exist_ok=True)
            exp_path.write_text(actual, encoding="utf-8")
            updated_count += 1
            expected: str | None = actual
        else:
            expected = _resolve_expected(case, base_dir)

        schema = _resolve_schema(case, base_dir)
        raw_case_rubric = case.get("rubric")
        case_rubric: dict[str, Any] = raw_case_rubric if isinstance(raw_case_rubric, dict) else {}
        merged_rubric: dict[str, Any] = dict(default_rubric)
        merged_rubric.update(case_rubric)

        checks, similarity = evaluate_rubric(
            actual,
            merged_rubric,
            expected=expected,
            schema=schema,
        )
        # If no explicit checks were configured but an expected output exists,
        # default to exact match so golden-snapshot cases are always meaningful.
        if not checks and expected is not None:
            sim = similarity or compare_texts(expected, actual)
            checks.append(
                CheckResult(
                    rule_id="similarity.exact_match",
                    passed=sim.exact_match,
                    message=(
                        "matches golden snapshot"
                        if sim.exact_match
                        else "differs from golden snapshot"
                    ),
                )
            )
            similarity = sim

        passed = all(c.passed for c in checks)
        results.append(
            CaseResult(
                case_id=case_id,
                description=description,
                passed=passed,
                checks=checks,
                similarity=similarity,
                source_file=source_file,
                expected_preview=_preview(expected) if expected is not None else "",
                actual_preview=_preview(actual),
            )
        )

    passed_count = sum(1 for r in results if r.passed)
    return SuiteReport(
        suite_name=suite_name,
        suite_file=str(suite_path),
        total=len(results),
        passed=passed_count,
        failed=len(results) - passed_count,
        cases=results,
        updated_golden=updated_count,
    )


def diff_texts(
    base_text: str,
    candidate_text: str,
    *,
    base_path: str = "base",
    candidate_path: str = "candidate",
    max_token_delta: int | None = None,
    min_rouge_l: float | None = None,
    min_jaccard: float | None = None,
    json_diff: bool = False,
) -> DiffReport:
    """Compare baseline and candidate strings with optional regression thresholds."""
    similarity = compare_texts(base_text, candidate_text)
    lines = unified_diff_lines(base_text, candidate_text, fromfile=base_path, tofile=candidate_path)
    checks: list[CheckResult] = []
    json_entries: list[JsonDiffEntry] = []

    if json_diff:
        base_obj, base_err = parse_json_text(base_text)
        cand_obj, cand_err = parse_json_text(candidate_text)
        if base_err is not None:
            checks.append(
                CheckResult(rule_id="json.base", passed=False, message=f"base: {base_err}")
            )
        if cand_err is not None:
            checks.append(
                CheckResult(
                    rule_id="json.candidate", passed=False, message=f"candidate: {cand_err}"
                )
            )
        if base_err is None and cand_err is None:
            json_entries = diff_json_values(base_obj, cand_obj)

    if max_token_delta is not None:
        abs_delta = abs(similarity.token_delta.delta)
        ok = abs_delta <= max_token_delta
        checks.append(
            CheckResult(
                rule_id="tokens.max_delta",
                passed=ok,
                message=(
                    f"|token delta| {abs_delta} {'<=' if ok else '>'} max {max_token_delta} "
                    f"(signed: {similarity.token_delta.delta:+d})"
                ),
            )
        )

    if min_rouge_l is not None:
        ok = similarity.rouge_l.f1 >= min_rouge_l
        checks.append(
            CheckResult(
                rule_id="similarity.rouge_l",
                passed=ok,
                message=(
                    f"ROUGE-L F1 {similarity.rouge_l.f1:.3f} {'>=' if ok else '<'} "
                    f"min {min_rouge_l:.3f}"
                ),
            )
        )

    if min_jaccard is not None:
        ok = similarity.jaccard >= min_jaccard
        checks.append(
            CheckResult(
                rule_id="similarity.jaccard",
                passed=ok,
                message=(
                    f"Jaccard {similarity.jaccard:.3f} {'>=' if ok else '<'} min {min_jaccard:.3f}"
                ),
            )
        )

    return DiffReport(
        base_path=base_path,
        candidate_path=candidate_path,
        similarity=similarity,
        diff_lines=lines,
        json_diffs=json_entries,
        checks=checks,
    )

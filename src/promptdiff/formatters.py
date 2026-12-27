"""Output formatters for terminal, JSON, Markdown, and SARIF 2.1.0."""

from __future__ import annotations

import json
from typing import Any

from promptdiff import __version__
from promptdiff.similarity import SimilarityReport
from promptdiff.suite import DiffReport, SuiteReport

_SARIF_SCHEMA = (
    "https://raw.githubusercontent.com/oasis-tcs/sarif-spec/main/sarif-2.1/schema/"
    "sarif-schema-2.1.0.json"
)


def format_similarity_terminal(report: SimilarityReport) -> str:
    """Format a standalone similarity/scoring report for terminal output."""
    td = report.token_delta
    pct = f"{td.percent_change:+.2f}%" if td.percent_change is not None else "n/a"
    lines = [
        f"Exact match      : {'yes' if report.exact_match else 'no'}",
        f"Normalized match : {'yes' if report.normalized_match else 'no'}",
        f"Jaccard          : {report.jaccard:.4f}",
        (
            f"ROUGE-L          : F1={report.rouge_l.f1:.4f} "
            f"(P={report.rouge_l.precision:.4f}, R={report.rouge_l.recall:.4f}, "
            f"LCS={report.rouge_l.lcs_length})"
        ),
        f"Tokens           : {td.base_tokens} -> {td.candidate_tokens} ({td.delta:+d}, {pct})",
        f"Line changes     : +{report.line_additions} / -{report.line_deletions}",
    ]
    return "\n".join(lines)


def format_diff_terminal(report: DiffReport) -> str:
    """Format a ``DiffReport`` for human-readable terminal display."""
    status = "PASS" if report.ok else "FAIL"
    lines = [
        f"promptdiff diff [{status}]",
        f"  base      : {report.base_path}",
        f"  candidate : {report.candidate_path}",
        "",
        format_similarity_terminal(report.similarity),
    ]
    if report.json_diffs:
        lines.append("")
        lines.append(f"Structural JSON diffs ({len(report.json_diffs)}):")
        for entry in report.json_diffs:
            lines.append(f"  - [{entry.kind}] {entry.path}")
    if report.checks:
        lines.append("")
        lines.append("Threshold checks:")
        for chk in report.checks:
            mark = "PASS" if chk.passed else "FAIL"
            lines.append(f"  [{mark}] {chk.rule_id}: {chk.message}")
    if report.diff_lines:
        lines.append("")
        lines.append("Unified diff:")
        lines.extend(report.diff_lines)
    return "\n".join(lines)


def format_diff_markdown(report: DiffReport) -> str:
    """Format a ``DiffReport`` as Markdown suitable for pull request comments."""
    td = report.similarity.token_delta
    pct = f"{td.percent_change:+.2f}%" if td.percent_change is not None else "n/a"
    badge = "PASS" if report.ok else "FAIL"
    lines = [
        f"## promptdiff Diff Report ({badge})",
        "",
        "| Metric | Value |",
        "| --- | --- |",
        f"| Base | `{report.base_path}` |",
        f"| Candidate | `{report.candidate_path}` |",
        f"| Jaccard | `{report.similarity.jaccard:.4f}` |",
        f"| ROUGE-L F1 | `{report.similarity.rouge_l.f1:.4f}` |",
        f"| Tokens | `{td.base_tokens}` -> `{td.candidate_tokens}` (`{td.delta:+d}`, `{pct}`) |",
        (
            f"| Lines | `+{report.similarity.line_additions}` / "
            f"`-{report.similarity.line_deletions}` |"
        ),
    ]
    if report.checks:
        lines.extend(["", "### Checks", ""])
        for chk in report.checks:
            mark = "PASS" if chk.passed else "FAIL"
            lines.append(f"- **{mark}** `{chk.rule_id}`: {chk.message}")
    if report.diff_lines:
        lines.extend(["", "```diff", *report.diff_lines, "```"])
    return "\n".join(lines)


def format_suite_terminal(report: SuiteReport) -> str:
    """Format a ``SuiteReport`` for terminal display."""
    status = "PASS" if report.ok else "FAIL"
    lines = [
        f"promptdiff suite: {report.suite_name} [{status}]",
        f"  passed={report.passed} failed={report.failed} total={report.total}",
    ]
    if report.updated_golden:
        lines.append(f"  updated golden snapshots: {report.updated_golden}")
    lines.append("")
    for case in report.cases:
        mark = "PASS" if case.passed else "FAIL"
        suffix = f" - {case.description}" if case.description else ""
        lines.append(f"[{mark}] {case.case_id}{suffix}")
        if case.similarity is not None:
            td = case.similarity.token_delta
            lines.append(
                f"       jaccard={case.similarity.jaccard:.3f} "
                f"rouge_l={case.similarity.rouge_l.f1:.3f} "
                f"tokens={td.base_tokens}->{td.candidate_tokens} ({td.delta:+d})"
            )
        for chk in case.checks:
            if not chk.passed:
                lines.append(f"       x {chk.rule_id}: {chk.message}")
    return "\n".join(lines)


def format_suite_markdown(report: SuiteReport) -> str:
    """Format a ``SuiteReport`` as Markdown."""
    status = "PASS" if report.ok else "FAIL"
    lines = [
        f"## promptdiff Suite: {report.suite_name} ({status})",
        "",
        f"**Summary:** {report.passed}/{report.total} passed, {report.failed} failed.",
        "",
        "| Case | Status | Jaccard | ROUGE-L F1 | Token Delta | Details |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for case in report.cases:
        mark = "PASS" if case.passed else "FAIL"
        if case.similarity is not None:
            jac = f"{case.similarity.jaccard:.3f}"
            rl = f"{case.similarity.rouge_l.f1:.3f}"
            td = f"{case.similarity.token_delta.delta:+d}"
        else:
            jac = rl = td = "-"
        failed_msgs = [f"{c.rule_id}: {c.message}" for c in case.checks if not c.passed]
        details = "; ".join(failed_msgs) if failed_msgs else "OK"
        details = details.replace("|", "\\|")
        lines.append(f"| `{case.case_id}` | {mark} | {jac} | {rl} | {td} | {details} |")
    return "\n".join(lines)


def format_suite_sarif(report: SuiteReport) -> str:
    """Format a ``SuiteReport`` as SARIF 2.1.0 JSON for GitHub Code Scanning."""
    rules_map: dict[str, dict[str, Any]] = {}
    results: list[dict[str, Any]] = []

    for case in report.cases:
        for chk in case.checks:
            if chk.passed:
                continue
            if chk.rule_id not in rules_map:
                rules_map[chk.rule_id] = {
                    "id": chk.rule_id,
                    "name": chk.rule_id.replace(".", " ").title().replace(" ", ""),
                    "shortDescription": {"text": f"promptdiff assertion {chk.rule_id}"},
                    "defaultConfiguration": {"level": "error"},
                }
            uri = case.source_file or report.suite_file
            results.append(
                {
                    "ruleId": chk.rule_id,
                    "level": "warning" if chk.severity == "warning" else "error",
                    "message": {"text": f"[{case.case_id}] {chk.message}"},
                    "locations": [
                        {
                            "physicalLocation": {
                                "artifactLocation": {"uri": uri.replace("\\", "/")},
                                "region": {"startLine": max(1, case.line)},
                            }
                        }
                    ],
                }
            )

    sarif: dict[str, Any] = {
        "$schema": _SARIF_SCHEMA,
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "promptdiff",
                        "version": __version__,
                        "informationUri": "https://github.com/example/promptdiff",
                        "rules": [rules_map[k] for k in sorted(rules_map)],
                    }
                },
                "results": results,
            }
        ],
    }
    return json.dumps(sarif, indent=2, sort_keys=False)


def format_json(payload: dict[str, Any]) -> str:
    """Serialize a report payload as deterministic indented JSON."""
    return json.dumps(payload, indent=2, sort_keys=True)

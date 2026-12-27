"""Command-line interface for promptdiff."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from promptdiff import __version__
from promptdiff.formatters import (
    format_diff_markdown,
    format_diff_terminal,
    format_json,
    format_similarity_terminal,
    format_suite_markdown,
    format_suite_sarif,
    format_suite_terminal,
)
from promptdiff.similarity import compare_texts
from promptdiff.suite import SuiteError, diff_texts, run_suite

_STARTER_SCHEMA = {
    "type": "object",
    "required": ["summary", "sentiment", "confidence"],
    "properties": {
        "summary": {"type": "string", "minLength": 5},
        "sentiment": {"type": "string", "enum": ["positive", "neutral", "negative"]},
        "confidence": {"type": "number", "minimum": 0.0, "maximum": 1.0},
    },
    "additionalProperties": False,
}

_STARTER_EXPECTED = {
    "summary": "Customer praised fast checkout and requested invoice export.",
    "sentiment": "positive",
    "confidence": 0.92,
}

_STARTER_SUITE = {
    "name": "starter-regression-suite",
    "defaults": {
        "rubric": {
            "min_rouge_l": 0.8,
            "max_token_delta": 20,
        }
    },
    "cases": [
        {
            "id": "feedback-summary-json",
            "description": "Validate structured JSON feedback extraction.",
            "prompt": "Summarize customer feedback as JSON: {{text}}",
            "variables": {"text": "Checkout was super fast, though I need PDF invoice export."},
            "expected_file": "golden/feedback_summary.json",
            "schema_file": "schemas/feedback.schema.json",
            "mock": {
                "response": _STARTER_EXPECTED,
            },
            "rubric": {
                "contains": ["checkout", "invoice"],
                "require_json": True,
                "min_jaccard": 0.75,
            },
        }
    ],
}


def _read_text_file(path_str: str) -> str:
    path = Path(path_str)
    if not path.is_file():
        raise FileNotFoundError(f"file not found: {path}")
    return path.read_text(encoding="utf-8")


def _write_output(text: str, output_path: str | None) -> None:
    if output_path:
        dest = Path(output_path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(text + "\n", encoding="utf-8")
    else:
        print(text)


def _cmd_init(args: argparse.Namespace) -> int:
    target = Path(args.dir)
    files = {
        target / "promptdiff.suite.json": json.dumps(_STARTER_SUITE, indent=2) + "\n",
        target / "schemas" / "feedback.schema.json": json.dumps(_STARTER_SCHEMA, indent=2) + "\n",
        target / "golden" / "feedback_summary.json": (
            json.dumps(_STARTER_EXPECTED, indent=2, sort_keys=True) + "\n"
        ),
    }
    if not args.force:
        existing = [str(p) for p in files if p.exists()]
        if existing:
            print(
                f"error: refusing to overwrite existing files (use --force): {', '.join(existing)}",
                file=sys.stderr,
            )
            return 2

    for path, content in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    print(f"Initialized promptdiff workspace in {target}")
    print(f"Next step: promptdiff test {target / 'promptdiff.suite.json'}")
    return 0


def _cmd_diff(args: argparse.Namespace) -> int:
    try:
        base_text = _read_text_file(args.base)
        cand_text = _read_text_file(args.candidate)
    except (FileNotFoundError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    report = diff_texts(
        base_text,
        cand_text,
        base_path=args.base,
        candidate_path=args.candidate,
        max_token_delta=args.max_token_delta,
        min_rouge_l=args.min_rouge_l,
        min_jaccard=args.min_jaccard,
        json_diff=args.json_diff,
    )

    if args.format == "json":
        output = format_json(report.to_dict())
    elif args.format == "markdown":
        output = format_diff_markdown(report)
    else:
        output = format_diff_terminal(report)

    _write_output(output, args.output)
    return 0 if report.ok else 1


def _cmd_test(args: argparse.Namespace) -> int:
    try:
        report = run_suite(Path(args.suite), update_golden=args.update_golden)
    except (SuiteError, FileNotFoundError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if args.format == "json":
        output = format_json(report.to_dict())
    elif args.format == "markdown":
        output = format_suite_markdown(report)
    elif args.format == "sarif":
        output = format_suite_sarif(report)
    else:
        output = format_suite_terminal(report)

    _write_output(output, args.output)
    return 0 if report.ok else 1


def _cmd_score(args: argparse.Namespace) -> int:
    try:
        if args.text:
            expected_text = args.expected
            actual_text = args.actual
        else:
            expected_text = _read_text_file(args.expected)
            actual_text = _read_text_file(args.actual)
    except (FileNotFoundError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    report = compare_texts(expected_text, actual_text)
    if args.format == "json":
        print(format_json(report.to_dict()))
    else:
        print(format_similarity_terminal(report))
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Build the top-level argument parser for ``promptdiff``."""
    parser = argparse.ArgumentParser(
        prog="promptdiff",
        description="Zero-dependency regression testing and semantic diffing CLI for LLM prompts.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="Create a starter promptdiff suite and golden snapshot.")
    p_init.add_argument("--dir", default=".", help="Target directory (default: current directory).")
    p_init.add_argument("--force", action="store_true", help="Overwrite existing starter files.")
    p_init.set_defaults(func=_cmd_init)

    p_diff = sub.add_parser("diff", help="Diff two prompt or output files with regression gates.")
    p_diff.add_argument("base", help="Baseline file path.")
    p_diff.add_argument("candidate", help="Candidate file path.")
    p_diff.add_argument(
        "--format",
        choices=("terminal", "json", "markdown"),
        default="terminal",
        help="Output format.",
    )
    p_diff.add_argument(
        "--max-token-delta", type=int, default=None, help="Fail if |delta| exceeds."
    )
    p_diff.add_argument("--min-rouge-l", type=float, default=None, help="Fail if ROUGE-L F1 < min.")
    p_diff.add_argument("--min-jaccard", type=float, default=None, help="Fail if Jaccard < min.")
    p_diff.add_argument(
        "--json-diff",
        action="store_true",
        help="Parse both inputs as JSON and compute structural diffs.",
    )
    p_diff.add_argument("--output", default=None, help="Write report to a file instead of stdout.")
    p_diff.set_defaults(func=_cmd_diff)

    p_test = sub.add_parser("test", help="Run a regression suite JSON file.")
    p_test.add_argument("suite", help="Path to suite JSON file.")
    p_test.add_argument(
        "--format",
        choices=("terminal", "json", "markdown", "sarif"),
        default="terminal",
        help="Output format.",
    )
    p_test.add_argument(
        "--update-golden",
        action="store_true",
        help="Overwrite referenced expected_file golden snapshots with current outputs.",
    )
    p_test.add_argument("--output", default=None, help="Write report to a file instead of stdout.")
    p_test.set_defaults(func=_cmd_test)

    p_score = sub.add_parser("score", help="Score similarity and token delta between two inputs.")
    p_score.add_argument("expected", help="Expected file path (or literal text with --text).")
    p_score.add_argument("actual", help="Actual file path (or literal text with --text).")
    p_score.add_argument("--text", action="store_true", help="Treat arguments as literal strings.")
    p_score.add_argument(
        "--format",
        choices=("terminal", "json"),
        default="terminal",
        help="Output format.",
    )
    p_score.set_defaults(func=_cmd_score)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint returning process exit code (0 pass, 1 regression, 2 error)."""
    parser = build_parser()
    args = parser.parse_args(argv)
    handler = args.func
    result: int = handler(args)
    return result

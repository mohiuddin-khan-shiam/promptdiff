"""CLI end-to-end tests covering all subcommands and exit codes."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from promptdiff import __version__
from promptdiff.cli import main


def test_cli_version(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0
    assert __version__ in capsys.readouterr().out


def test_cli_init_and_test_roundtrip(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code = main(["init", "--dir", str(tmp_path)])
    assert code == 0
    suite_path = tmp_path / "promptdiff.suite.json"
    assert suite_path.is_file()

    # Refusing to overwrite without --force returns exit code 2.
    assert main(["init", "--dir", str(tmp_path)]) == 2

    # Drain init stdout before capturing test JSON output.
    capsys.readouterr()

    # Running generated starter suite passes with exit code 0.
    assert main(["test", str(suite_path), "--format", "json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["summary"]["status"] == "pass"
    assert payload["summary"]["passed"] == 1

    out_file = tmp_path / "report.sarif"
    assert main(["test", str(suite_path), "--format", "sarif", "--output", str(out_file)]) == 0
    sarif = json.loads(out_file.read_text(encoding="utf-8"))
    assert sarif["version"] == "2.1.0"


def test_cli_diff_exit_codes(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    base = tmp_path / "base.json"
    cand = tmp_path / "cand.json"
    base.write_text('{"answer": "Paris is the capital of France."}', encoding="utf-8")
    cand.write_text('{"answer": "Lyon is a city in southern France today."}', encoding="utf-8")

    # Passing diff with loose threshold -> 0
    assert main(["diff", str(base), str(cand), "--json-diff", "--format", "markdown"]) == 0
    md = capsys.readouterr().out
    assert "## promptdiff Diff Report (PASS)" in md

    # Failing diff with strict threshold -> 1
    assert main(["diff", str(base), str(cand), "--min-rouge-l", "0.95", "--format", "json"]) == 1
    diff_json = json.loads(capsys.readouterr().out)
    assert diff_json["status"] == "fail"

    # Missing file -> 2
    assert main(["diff", str(tmp_path / "nope.txt"), str(cand)]) == 2


def test_cli_score_text_and_empty(capsys: pytest.CaptureFixture[str]) -> None:
    code = main(["score", "--text", "alpha beta", "alpha gamma", "--format", "json"])
    assert code == 0
    data = json.loads(capsys.readouterr().out)
    assert data["jaccard"] == pytest.approx(1.0 / 3.0, abs=1e-4)

    code_empty = main(["score", "--text", "", "", "--format", "terminal"])
    assert code_empty == 0
    out = capsys.readouterr().out
    assert "Exact match      : yes" in out


def test_cli_python_module_entrypoint() -> None:
    proc = subprocess.run(
        [sys.executable, "-m", "promptdiff", "--version"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0
    assert f"promptdiff {__version__}" in proc.stdout

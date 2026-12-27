"""Tests for text normalization, Jaccard, ROUGE-L, and unified diffs."""

from __future__ import annotations

import pytest

from promptdiff.similarity import (
    compare_texts,
    jaccard_similarity,
    normalize_text,
    rouge_l_score,
    unified_diff_lines,
)


def test_normalize_text() -> None:
    assert normalize_text("  Hello,\n\tWorld!  ") == "hello, world!"


def test_jaccard_edge_cases() -> None:
    assert jaccard_similarity("", "") == 1.0
    assert jaccard_similarity("   ", "") == 1.0
    assert jaccard_similarity("alpha beta", "") == 0.0
    assert jaccard_similarity("", "alpha beta") == 0.0


def test_jaccard_exact_value() -> None:
    # {the, cat, sat} & {the, dog, sat} = {the, sat} (2); union = 4 => 0.5
    assert jaccard_similarity("The cat sat.", "the dog sat!") == pytest.approx(0.5)


def test_rouge_l_edge_cases() -> None:
    both_empty = rouge_l_score("", "")
    assert both_empty.f1 == 1.0
    assert both_empty.lcs_length == 0

    one_empty = rouge_l_score("hello world", "")
    assert one_empty.precision == 0.0
    assert one_empty.recall == 0.0
    assert one_empty.f1 == 0.0


def test_rouge_l_order_sensitivity() -> None:
    # Reversed tokens have LCS length 1 rather than 3.
    rev = rouge_l_score("alpha beta gamma", "gamma beta alpha")
    assert rev.lcs_length == 1
    assert rev.f1 == pytest.approx(1.0 / 3.0)

    # Identical tokens give F1 = 1.0.
    same = rouge_l_score("alpha beta gamma", "Alpha beta gamma.")
    assert same.f1 == pytest.approx(1.0)
    assert same.lcs_length == 3


def test_compare_texts_and_unified_diff() -> None:
    base = "line one\nline two\nline three"
    cand = "line one\nline TWO\nline three\nline four"
    report = compare_texts(base, cand)
    assert not report.exact_match
    assert not report.normalized_match
    assert report.line_additions == 2
    assert report.line_deletions == 1
    diff = unified_diff_lines(base, cand, fromfile="a.txt", tofile="b.txt")
    assert any(line.startswith("+line four") for line in diff)
    assert "rouge_l" in report.to_dict()

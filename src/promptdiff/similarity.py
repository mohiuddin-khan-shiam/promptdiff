"""Text normalization, Jaccard/ROUGE-L similarity scoring, and unified diff helpers."""

from __future__ import annotations

import difflib
import re
from dataclasses import dataclass

from promptdiff.tokens import TokenDelta, compute_token_delta

_WORD_RE = re.compile(r"[A-Za-z0-9]+(?:'[A-Za-z0-9]+)?")


@dataclass(frozen=True)
class RougeLScore:
    """ROUGE-L precision, recall, and F1 scores in ``[0.0, 1.0]``."""

    precision: float
    recall: float
    f1: float
    lcs_length: int

    def to_dict(self) -> dict[str, float | int]:
        """Return a JSON-serializable dictionary representation."""
        return {
            "precision": round(self.precision, 6),
            "recall": round(self.recall, 6),
            "f1": round(self.f1, 6),
            "lcs_length": self.lcs_length,
        }


@dataclass(frozen=True)
class SimilarityReport:
    """Combined similarity and token-delta report comparing expected vs. actual text."""

    exact_match: bool
    normalized_match: bool
    jaccard: float
    rouge_l: RougeLScore
    token_delta: TokenDelta
    line_additions: int
    line_deletions: int

    def to_dict(self) -> dict[str, object]:
        """Return a JSON-serializable dictionary representation."""
        return {
            "exact_match": self.exact_match,
            "normalized_match": self.normalized_match,
            "jaccard": round(self.jaccard, 6),
            "rouge_l": self.rouge_l.to_dict(),
            "token_delta": self.token_delta.to_dict(),
            "line_additions": self.line_additions,
            "line_deletions": self.line_deletions,
        }


def normalize_text(text: str) -> str:
    """Lowercase text and collapse all whitespace runs to single spaces."""
    return " ".join(text.lower().split())


def tokenize_words(text: str) -> list[str]:
    """Extract lowercase alphanumeric word tokens suitable for similarity metrics."""
    if not text:
        return []
    return [tok.lower() for tok in _WORD_RE.findall(text)]


def jaccard_similarity(expected: str, actual: str) -> float:
    """Compute Jaccard similarity over sets of normalized word tokens.

    Returns ``1.0`` when both inputs yield empty token sets, and ``0.0`` when
    exactly one input is empty.
    """
    exp_set = set(tokenize_words(expected))
    act_set = set(tokenize_words(actual))
    if not exp_set and not act_set:
        return 1.0
    if not exp_set or not act_set:
        return 0.0
    return len(exp_set & act_set) / len(exp_set | act_set)


def _lcs_length(a: list[str], b: list[str]) -> int:
    """Compute Longest Common Subsequence length using O(min(len(a), len(b))) memory."""
    if not a or not b:
        return 0
    if len(a) < len(b):
        a, b = b, a
    prev = [0] * (len(b) + 1)
    for token_a in a:
        curr = [0] * (len(b) + 1)
        for j, token_b in enumerate(b, start=1):
            if token_a == token_b:
                curr[j] = prev[j - 1] + 1
            else:
                left = curr[j - 1]
                up = prev[j]
                curr[j] = left if left >= up else up
        prev = curr
    return prev[-1]


def rouge_l_score(expected: str, actual: str) -> RougeLScore:
    """Compute token-level ROUGE-L precision, recall, and F1.

    When both inputs contain zero word tokens, scores are ``1.0`` with
    ``lcs_length = 0``. When only one is empty, scores are ``0.0``.
    """
    ref_tokens = tokenize_words(expected)
    cand_tokens = tokenize_words(actual)
    if not ref_tokens and not cand_tokens:
        return RougeLScore(precision=1.0, recall=1.0, f1=1.0, lcs_length=0)
    if not ref_tokens or not cand_tokens:
        return RougeLScore(precision=0.0, recall=0.0, f1=0.0, lcs_length=0)

    lcs = _lcs_length(ref_tokens, cand_tokens)
    precision = lcs / len(cand_tokens)
    recall = lcs / len(ref_tokens)
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
    return RougeLScore(precision=precision, recall=recall, f1=f1, lcs_length=lcs)


def unified_diff_lines(
    base_text: str,
    candidate_text: str,
    fromfile: str = "base",
    tofile: str = "candidate",
) -> list[str]:
    """Return unified diff lines between ``base_text`` and ``candidate_text``."""
    return list(
        difflib.unified_diff(
            base_text.splitlines(),
            candidate_text.splitlines(),
            fromfile=fromfile,
            tofile=tofile,
            lineterm="",
        )
    )


def count_line_changes(base_text: str, candidate_text: str) -> tuple[int, int]:
    """Return ``(additions, deletions)`` from the unified diff."""
    additions = 0
    deletions = 0
    for line in unified_diff_lines(base_text, candidate_text):
        if line.startswith("+++") or line.startswith("---"):
            continue
        if line.startswith("+"):
            additions += 1
        elif line.startswith("-"):
            deletions += 1
    return additions, deletions


def compare_texts(expected: str, actual: str) -> SimilarityReport:
    """Compute a complete similarity and token-delta report."""
    exact = expected == actual
    normalized = normalize_text(expected) == normalize_text(actual)
    jaccard = jaccard_similarity(expected, actual)
    rouge = rouge_l_score(expected, actual)
    token_delta = compute_token_delta(expected, actual)
    additions, deletions = count_line_changes(expected, actual)
    return SimilarityReport(
        exact_match=exact,
        normalized_match=normalized,
        jaccard=jaccard,
        rouge_l=rouge,
        token_delta=token_delta,
        line_additions=additions,
        line_deletions=deletions,
    )

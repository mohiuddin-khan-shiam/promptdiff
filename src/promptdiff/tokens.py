"""Deterministic, zero-dependency token-count estimation and delta utilities.

The estimator approximates BPE-style subword tokenization using a regex split
over alphanumeric runs, punctuation sequences, and newlines. It is intentionally
deterministic, offline, and fast—suitable for regression deltas in CI rather
than exact provider billing.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

_TOKEN_PATTERN = re.compile(
    r"[A-Za-z]+(?:'[A-Za-z]+)?"
    r"|[0-9]+(?:\.[0-9]+)?"
    r"|[^\sA-Za-z0-9]"
    r"|\n+"
)


@dataclass(frozen=True)
class TokenDelta:
    """Comparison of estimated token counts between baseline and candidate text."""

    base_tokens: int
    candidate_tokens: int
    delta: int
    percent_change: float | None

    def to_dict(self) -> dict[str, int | float | None]:
        """Return a JSON-serializable dictionary representation."""
        return {
            "base_tokens": self.base_tokens,
            "candidate_tokens": self.candidate_tokens,
            "delta": self.delta,
            "percent_change": (
                round(self.percent_change, 2) if self.percent_change is not None else None
            ),
        }


def estimate_tokens(text: str) -> int:
    """Estimate subword token count for ``text``.

    Long ASCII words (>= 8 chars) and large numeric runs (>= 5 digits) are split
    into approximate 4-character subword chunks so the heuristic stays close to
    modern BPE tokenizers without external dependencies.
    """
    if not text:
        return 0

    total = 0
    for match in _TOKEN_PATTERN.finditer(text):
        piece = match.group(0)
        if piece.startswith("\n"):
            total += len(piece)
        elif piece.isascii() and piece.isalpha() and len(piece) >= 8:
            total += math.ceil(len(piece) / 4)
        elif piece.isascii() and piece.isdigit() and len(piece) >= 5:
            total += math.ceil(len(piece) / 3)
        elif not piece.isascii():
            # Non-ASCII characters commonly encode to multiple BPE tokens.
            total += max(1, math.ceil(len(piece.encode("utf-8")) / 2))
        else:
            total += 1
    return total


def compute_token_delta(base_text: str, candidate_text: str) -> TokenDelta:
    """Compute estimated token counts and delta from ``base_text`` to ``candidate_text``."""
    base_count = estimate_tokens(base_text)
    cand_count = estimate_tokens(candidate_text)
    delta = cand_count - base_count
    pct: float | None = (
        (0.0 if cand_count == 0 else None) if base_count == 0 else (delta / base_count) * 100.0
    )
    return TokenDelta(
        base_tokens=base_count,
        candidate_tokens=cand_count,
        delta=delta,
        percent_change=pct,
    )

"""Tests for token estimation and token delta calculation."""

from __future__ import annotations

from promptdiff.tokens import compute_token_delta, estimate_tokens


def test_estimate_tokens_empty() -> None:
    assert estimate_tokens("") == 0


def test_estimate_tokens_basic_sentence() -> None:
    count = estimate_tokens("Summarize this invoice in JSON.")
    assert count >= 6
    assert count <= 12


def test_estimate_tokens_splits_long_words_and_numbers() -> None:
    short = estimate_tokens("cat")
    long_word = estimate_tokens("internationalization")
    big_num = estimate_tokens("123456789012")
    assert short == 1
    assert long_word == 5  # ceil(20 / 4)
    assert big_num == 4  # ceil(12 / 3)


def test_estimate_tokens_unicode_nonzero() -> None:
    assert estimate_tokens("日本語テスト") >= 3


def test_compute_token_delta_from_empty_base() -> None:
    both_empty = compute_token_delta("", "")
    assert both_empty.base_tokens == 0
    assert both_empty.candidate_tokens == 0
    assert both_empty.delta == 0
    assert both_empty.percent_change == 0.0

    from_empty = compute_token_delta("", "hello world")
    assert from_empty.delta == 2
    assert from_empty.percent_change is None


def test_compute_token_delta_positive_and_negative() -> None:
    inc = compute_token_delta("hello world", "hello brave new world")
    assert inc.delta == 2
    assert inc.percent_change is not None
    assert inc.percent_change == 100.0

    dec = compute_token_delta("one two three four", "one two")
    assert dec.delta == -2
    assert dec.percent_change == -50.0
    payload = dec.to_dict()
    assert payload["delta"] == -2
    assert payload["percent_change"] == -50.0

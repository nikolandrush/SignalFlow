from __future__ import annotations

from signalflow.ingestion.domain_gate import score_domain_match


def test_no_keywords_configured_scores_zero():
    assert score_domain_match("any text about the economy", []) == 0.0


def test_full_keyword_overlap_scores_one():
    text = "The central bank raised interest rates amid inflation concerns."
    score = score_domain_match(text, ["bank", "inflation"])
    assert score == 1.0


def test_partial_keyword_overlap_scores_fraction():
    text = "The central bank raised interest rates."
    score = score_domain_match(text, ["bank", "inflation", "tariff"])
    assert score == 1 / 3


def test_match_is_case_insensitive_and_word_bounded():
    text = "Bankruptcy filings rose sharply this quarter."
    # "bank" should NOT match inside "Bankruptcy" (word-boundary match)
    score = score_domain_match(text, ["bank"])
    assert score == 0.0


def test_no_overlap_scores_zero():
    text = "A completely unrelated sports recap."
    score = score_domain_match(text, ["bank", "inflation"])
    assert score == 0.0

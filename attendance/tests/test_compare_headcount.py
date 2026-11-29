"""Unit tests for the headcount comparison helpers (tools/compare_headcount.py).

Only the pure helper functions are tested here - the real script calls Gemini / OpenCV
on real class photos, which must not run in automated tests (network, private photos).
"""
import pytest

from tools.compare_headcount import (abs_error, mean_absolute_error, mean_relative_error,
                                     rel_error, true_count_for, trust_level_if_honest)

TRUTH = {"class_p32": 45, "class_p34_flare": 46}


def test_abs_and_rel_error():
    assert abs_error(40, 45) == 5
    assert abs_error(50, 45) == 5
    assert rel_error(36, 45) == pytest.approx(0.2)
    assert rel_error(45, 45) == 0


def test_errors_of_failed_call_are_none():
    """A counter that failed (None) has no error value - it must not count as 0."""
    assert abs_error(None, 45) is None
    assert rel_error(None, 45) is None


def test_means_skip_failed_calls():
    preds, trues = [40, None, 50], [45, 46, 40]
    assert mean_absolute_error(preds, trues) == pytest.approx((5 + 10) / 2)
    assert mean_relative_error(preds, trues) == pytest.approx((5 / 45 + 10 / 40) / 2)


def test_means_when_everything_failed():
    assert mean_absolute_error([None, None], [45, 46]) is None
    assert mean_relative_error([], []) is None


def test_true_count_matches_file_name_without_extension():
    assert true_count_for("class_p32.jpeg", TRUTH) == 45
    assert true_count_for("sample_photos/class_p34_flare.JPG", TRUTH) == 46
    assert true_count_for("unknown.png", TRUTH) is None


def test_trust_level_if_honest_uses_the_real_tolerance_rule():
    """Honest class: every present student scanned (scans = true count).
    The method's count is the headcount -> what would the lecturer have seen?"""
    assert trust_level_if_honest(45, 45) == "GREEN"
    assert trust_level_if_honest(45, 41) == "GREEN"     # 4 missing <= tolerance max(2, 10% of 41 -> 5)
    assert trust_level_if_honest(45, 30) == "RED"       # model undercounts -> false alarm
    assert trust_level_if_honest(45, 60) == "YELLOW"    # model overcounts
    assert trust_level_if_honest(45, None) is None

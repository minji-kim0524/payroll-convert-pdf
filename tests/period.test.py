"""core/period.py 테스트."""

from pathlib import Path

import pytest

from payslip.core.period import guess_pay_period, is_pay_period, parse_pay_period


@pytest.mark.parametrize(
    ("filename", "expected"),
    [
        ("2026년 10월 급여대장.xlsx", 10),
        ("3월 급여대장.xlsx", 3),
        ("급여대장(10월분).xlsx", 10),
        ("급여대장_2026-03.xlsx", 3),
        ("급여대장 2026.11.xlsx", 11),
        ("급여대장_202612.xlsx", 12),
        (Path("/어딘가/2026년 1월 급여.xlsx"), 1),
    ],
)
def test_guess_pay_period_known_patterns_returns_month(filename, expected):
    assert guess_pay_period(filename) == expected


@pytest.mark.parametrize(
    "filename",
    ["급여대장.xlsx", "급여대장_13월.xlsx", "급여대장_2026-13.xlsx", "급여대장_20261015.xlsx"],
)
def test_guess_pay_period_unknown_or_invalid_returns_none(filename):
    assert guess_pay_period(filename) is None


@pytest.mark.parametrize(("text", "expected"), [("10", 10), (" 3월 ", 3), ("1", 1), ("12", 12)])
def test_parse_pay_period_valid_text_returns_month(text, expected):
    assert parse_pay_period(text) == expected


@pytest.mark.parametrize("text", ["", "0", "13", "-1", "열", "1.5", "10월분"])
def test_parse_pay_period_invalid_text_returns_none(text):
    assert parse_pay_period(text) is None


@pytest.mark.parametrize(
    ("value", "expected"),
    [(1, True), (12, True), (0, False), (13, False), (True, False), (10.0, False), ("10", False)],
)
def test_is_pay_period_accepts_only_int_1_to_12(value, expected):
    assert is_pay_period(value) is expected

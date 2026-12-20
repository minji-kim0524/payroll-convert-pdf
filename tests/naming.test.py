"""core/naming.py 테스트."""

import pytest

from payslip.core.naming import (
    clean_filename_part,
    make_employee_label,
    make_output_dirname,
    make_payslip_filename,
)


def test_make_payslip_filename_month_and_name_returns_template_format():
    assert make_payslip_filename(10, "김민지") == "10월 급여명세서(김민지).pdf"


def test_make_payslip_filename_forbidden_chars_are_removed():
    assert make_payslip_filename(1, " 김/민:지?* ") == "1월 급여명세서(김민지).pdf"


@pytest.mark.parametrize(
    ("suffix", "expected"),
    [
        ("980101", "10월 급여명세서(김민지_980101).pdf"),
        ("1234", "10월 급여명세서(김민지_1234).pdf"),
    ],
)
def test_make_payslip_filename_duplicate_name_suffix_appended(suffix, expected):
    assert make_payslip_filename(10, "김민지", suffix) == expected


@pytest.mark.parametrize("suffix", [None, "", " "])
def test_make_payslip_filename_empty_suffix_omitted(suffix):
    assert make_payslip_filename(10, "김민지", suffix) == "10월 급여명세서(김민지).pdf"


def test_make_employee_label_with_and_without_suffix():
    assert make_employee_label("김민지", "980101") == "김민지_980101"
    assert make_employee_label("김민지") == "김민지"


@pytest.mark.parametrize("month", [0, 13, -1, True])
def test_make_payslip_filename_invalid_month_raises_value_error(month):
    with pytest.raises(ValueError, match="귀속월"):
        make_payslip_filename(month, "김민지")


@pytest.mark.parametrize("name", ["", "   ", '/\\:*?"<>|', "..."])
def test_make_payslip_filename_empty_name_raises_value_error(name):
    with pytest.raises(ValueError, match="이름이 비어"):
        make_payslip_filename(10, name)


@pytest.mark.parametrize(
    ("text", "expected"),
    [("김민지", "김민지"), ("김민지.", "김민지"), ("김\t민지\n", "김민지"), ("a<b>c", "abc")],
)
def test_clean_filename_part_various_inputs_returns_safe_text(text, expected):
    assert clean_filename_part(text) == expected


def test_make_output_dirname_month_returns_template_format():
    assert make_output_dirname(2026, 10) == "2026년 10월 급여명세서"


@pytest.mark.parametrize("month", [0, 13])
def test_make_output_dirname_invalid_month_raises_value_error(month):
    with pytest.raises(ValueError, match="귀속월"):
        make_output_dirname(2026, month)


@pytest.mark.parametrize("year", [26, 1999, 2100, True])
def test_make_output_dirname_invalid_year_raises_value_error(year):
    with pytest.raises(ValueError):
        make_output_dirname(year, 10)

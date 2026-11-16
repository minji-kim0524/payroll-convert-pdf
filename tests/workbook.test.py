"""core/workbook.py 테스트."""

import pytest
from make_fixtures import create_payroll_workbook

from payslip.core.workbook import (
    WorkbookOpenError,
    classify_sheets,
    guess_roster_sheet,
    is_employee_sheet,
    load_sheet_names,
)


def test_load_sheet_names_payroll_workbook_returns_names_in_tab_order(tmp_path):
    path = create_payroll_workbook(
        tmp_path / "급여대장.xlsx", employee_names=["김철수", "이영희"], extra_sheets=["요약"]
    )

    assert load_sheet_names(path) == ["요약", "김철수", "이영희"]


def test_load_sheet_names_missing_file_raises_open_error(tmp_path):
    with pytest.raises(WorkbookOpenError, match="찾을 수 없습니다"):
        load_sheet_names(tmp_path / "없는파일.xlsx")


def test_load_sheet_names_not_excel_file_raises_open_error(tmp_path):
    path = tmp_path / "가짜.xlsx"
    path.write_text("엑셀 아님", encoding="utf-8")

    with pytest.raises(WorkbookOpenError, match="열 수 없습니다"):
        load_sheet_names(path)


@pytest.mark.parametrize(
    ("sheet_name", "expected"),
    [("김철수", True), ("요약", False), (" 합계 ", False), ("직원명부", False)],
)
def test_is_employee_sheet_default_excluded_names_returns_expected(sheet_name, expected):
    assert is_employee_sheet(sheet_name) is expected


def test_classify_sheets_mixed_sheets_splits_employee_and_excluded():
    result = classify_sheets(["요약", "김철수", "합계", "이영희"])

    assert result.employee_sheets == ("김철수", "이영희")
    assert result.excluded_sheets == ("요약", "합계")


def test_classify_sheets_custom_excluded_names_uses_given_names():
    result = classify_sheets(["김철수", "명단"], excluded_names={"명단"})

    assert result.employee_sheets == ("김철수",)
    assert result.excluded_sheets == ("명단",)


@pytest.mark.parametrize(
    ("sheet_names", "expected"),
    [
        (["요약", "김철수", "직원명부"], "직원명부"),
        (["명단", "김철수"], "명단"),
        (["김철수"], None),
    ],
)
def test_guess_roster_sheet_keyword_in_name_returns_first_match(sheet_names, expected):
    assert guess_roster_sheet(sheet_names) == expected

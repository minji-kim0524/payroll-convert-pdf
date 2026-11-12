"""core/roster.py 테스트. 주민번호는 모두 가짜 값이다."""

import pytest
from make_fixtures import (
    create_payroll_workbook,
    create_roster_workbook,
    fake_resident_number,
    fake_roster_rows,
)

from payslip.core.roster import (
    MatchedEmployee,
    RosterEntry,
    RosterFormatError,
    extract_password,
    load_roster,
    match_employees,
)

# ── extract_password ─────────────────────────────


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("000000-0000001", "0000001"),
        ("0000000000001", "0000001"),
        (" 000000 - 0000002 ", "0000002"),
        ("0000003", "0000003"),
        (9001011000004, "1000004"),  # 숫자형 셀
        (101011000005, "1000005"),  # 앞자리 0이 빠진 12자리
        (9001011000006.0, "1000006"),
    ],
)
def test_extract_password_valid_formats_returns_last_seven_digits(value, expected):
    assert extract_password(value) == expected


@pytest.mark.parametrize(
    "value", [None, "", "000000-1******", "12345", "000000-00000012", True, 1.5, "가나다"]
)
def test_extract_password_invalid_formats_returns_none(value):
    assert extract_password(value) is None


# ── load_roster ──────────────────────────────────


def test_load_roster_separate_file_reads_names_and_passwords(tmp_path):
    path = create_roster_workbook(tmp_path / "명부.xlsx", fake_roster_rows(["김철수", "이영희"]))

    entries = load_roster(path)

    assert [(entry.name, entry.password) for entry in entries] == [
        ("김철수", "0000001"),
        ("이영희", "0000002"),
    ]


def test_load_roster_sheet_inside_payroll_reads_named_sheet(tmp_path):
    path = create_payroll_workbook(tmp_path / "급여대장.xlsx", roster_rows=fake_roster_rows())

    entries = load_roster(path, sheet_name="직원명부")

    assert [entry.name for entry in entries] == ["김철수", "이영희", "박민수"]


def test_load_roster_header_below_title_rows_finds_header(tmp_path):
    path = create_roster_workbook(
        tmp_path / "명부.xlsx",
        [(1, "김철수", "0000001")],
        header=("No", "성 명", "주민번호 뒷자리"),
        title_rows=2,
    )

    assert load_roster(path) == [RosterEntry("김철수", "0000001")]


def test_load_roster_blank_name_rows_are_skipped(tmp_path):
    rows = [("김철수", fake_resident_number(1)), (None, None), ("", fake_resident_number(2))]
    path = create_roster_workbook(tmp_path / "명부.xlsx", rows)

    assert [entry.name for entry in load_roster(path)] == ["김철수"]


def test_load_roster_without_header_raises_format_error(tmp_path):
    path = create_roster_workbook(tmp_path / "명부.xlsx", [], header=("직원", "번호"))

    with pytest.raises(RosterFormatError, match="칸을 찾지 못했습니다"):
        load_roster(path)


def test_load_roster_unknown_sheet_raises_format_error(tmp_path):
    path = create_roster_workbook(tmp_path / "명부.xlsx", fake_roster_rows())

    with pytest.raises(RosterFormatError, match="시트"):
        load_roster(path, sheet_name="없는시트")


# ── match_employees ──────────────────────────────


def test_match_employees_all_found_returns_matched_in_sheet_order():
    entries = [RosterEntry("이영희", "0000002"), RosterEntry("김철수", "0000001")]

    result = match_employees(["김철수", "이영희"], entries)

    assert result.matched == (
        MatchedEmployee("김철수", "0000001"),
        MatchedEmployee("이영희", "0000002"),
    )
    assert result.has_problems is False


def test_match_employees_name_not_in_roster_reports_missing():
    result = match_employees(["김철수", "박민수"], [RosterEntry("김철수", "0000001")])

    assert result.missing == ("박민수",)
    assert result.has_problems is True


def test_match_employees_duplicate_name_reports_conflict():
    entries = [RosterEntry("김철수", "0000001"), RosterEntry("김철수", "0000002")]

    result = match_employees(["김철수"], entries)

    assert result.duplicated == ("김철수",)
    assert result.matched == ()


def test_match_employees_invalid_resident_number_reports_invalid():
    result = match_employees(["김철수"], [RosterEntry("김철수", None)])

    assert result.invalid == ("김철수",)


def test_match_employees_spaces_in_names_are_ignored():
    result = match_employees([" 김 철수 "], [RosterEntry("김철수", "0000001")])

    assert result.matched == (MatchedEmployee(" 김 철수 ", "0000001"),)


def test_roster_entry_repr_hides_password():
    assert "0000001" not in repr(RosterEntry("김철수", "0000001"))
    assert "0000001" not in repr(MatchedEmployee("김철수", "0000001"))

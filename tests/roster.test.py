"""core/roster.py 테스트. 주민번호는 모두 가짜 값이다."""

import unicodedata

import pytest
from make_fixtures import (
    create_payroll_workbook,
    create_roster_workbook,
    fake_resident_number,
    fake_roster_rows,
)
from openpyxl import Workbook

from payslip.core.roster import (
    MatchedEmployee,
    RosterEntry,
    RosterFormatError,
    RosterMatch,
    check_names_inside_sheets,
    extract_birth_date,
    extract_password,
    extract_phone_suffix,
    find_employees,
    load_roster,
    match_employees,
    normalize_employee_id,
    read_sheet_employee_ids,
    sheets_needing_employee_id,
    with_phone_suffix,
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
        (101013000005, "3000005"),  # 2001년생: 0이 하나 빠진 12자리
        (12313000006, "3000006"),  # 2000년 12월생: 0이 두 개 빠진 11자리
        (1014000007, "4000007"),  # 2000년 1월생: 0이 세 개 빠진 10자리
        (1014000007.0, "4000007"),
        (2297000008, "7000008"),  # 2000년 2월 29일생 외국인
        ("1014000009", "4000009"),  # 0이 빠진 채 글자로 바뀐 셀
        ("101-4000010", "4000010"),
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


@pytest.mark.parametrize(
    "value",
    [
        "980101-100001",  # 뒷자리에서 숫자 하나가 빠짐
        98010100001,  # 숫자형 셀에서 두 자리가 빠짐
        101231300001,  # 0을 채우면 날짜는 맞지만 2000년대생 번호가 아님 (010123-1300001)
        "101231-30001",  # 0을 채우면 맞아 보이지만(001012-3130001) 뒷자리가 5자리
        13013000001,  # 0을 채워도 13월
        "01013000001",  # 0으로 시작하므로 앞의 0이 사라진 값이 아님 (휴대폰번호 등)
        133000001,  # 9자리
    ],
)
def test_extract_password_missing_digits_returns_none(value):
    assert extract_password(value) is None
    assert extract_birth_date(value) is None


# ── load_roster ──────────────────────────────────


def test_load_roster_separate_file_reads_names_and_passwords(tmp_path):
    path = create_roster_workbook(tmp_path / "명부.xlsx", fake_roster_rows(["김철수", "이영희"]))

    entries = load_roster(path)

    assert [(entry.name, entry.password) for entry in entries] == [
        ("김철수", "0000001"),
        ("이영희", "0000002"),
    ]


def test_load_roster_number_cells_restores_lost_leading_zeros(tmp_path):
    rows = [("김철수", 1013000001), ("이영희", 98010100002)]
    path = create_roster_workbook(tmp_path / "명부.xlsx", rows)

    entries = load_roster(path)

    assert [(entry.password, entry.birth_date) for entry in entries] == [
        ("3000001", "000101"),
        (None, None),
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


def test_roster_entry_repr_hides_birth_date():
    assert "980101" not in repr(RosterEntry("김민지", "0000001", "980101", "1023"))


# ── extract_birth_date ───────────────────────────


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("980101-0000001", "980101"),
        ("9801010000001", "980101"),
        (" 000229 - 0000002 ", "000229"),  # 윤년 2월 29일
        (101013000003, "010101"),  # 0이 하나 빠진 12자리
        (12313000004, "001231"),  # 0이 두 개 빠진 11자리
        (1014000005, "000101"),  # 0이 세 개 빠진 10자리
    ],
)
def test_extract_birth_date_valid_formats_returns_front_six_digits(value, expected):
    assert extract_birth_date(value) == expected


@pytest.mark.parametrize(
    "value", [None, "0000001", "000000-0000001", "981301-0000001", "980132-0000001", "가나다"]
)
def test_extract_birth_date_back_only_or_impossible_date_returns_none(value):
    assert extract_birth_date(value) is None


# ── 사번·휴대폰번호 ──────────────────────────────


@pytest.mark.parametrize(
    ("value", "expected"),
    [(1023, "1023"), (1023.0, "1023"), (" A 01 ", "A01"), ("", None), (None, None), (True, None)],
)
def test_normalize_employee_id_various_cells(value, expected):
    assert normalize_employee_id(value) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("010-1234-5678", "5678"),
        ("01012345678", "5678"),
        (" 5678 ", "5678"),
        ("0101234567", "4567"),
    ],
)
def test_extract_phone_suffix_valid_formats_returns_last_four_digits(value, expected):
    assert extract_phone_suffix(value) == expected


@pytest.mark.parametrize("value", ["", "123", "12345", "010-1234-567a", "010123456789"])
def test_extract_phone_suffix_invalid_formats_returns_none(value):
    assert extract_phone_suffix(value) is None


def test_with_phone_suffix_sets_suffix_and_clears_flag():
    employee = MatchedEmployee("김민지(2)", "0000002", name="김민지", needs_phone_suffix=True)

    result = with_phone_suffix(employee, "010-1234-5678")

    assert result.name_suffix == "5678"
    assert result.needs_phone_suffix is False
    assert result.password == "0000002"


def test_with_phone_suffix_invalid_input_not_echoed_in_error():
    employee = MatchedEmployee("김민지", "0000001", name="김민지", needs_phone_suffix=True)

    with pytest.raises(ValueError, match="휴대폰번호를 확인") as error:
        with_phone_suffix(employee, "010-98")

    assert "010-98" not in str(error.value)


# ── 명부의 사번·생년월일 ─────────────────────────


def test_load_roster_with_employee_id_column_reads_id_and_birth_date(tmp_path):
    path = create_roster_workbook(
        tmp_path / "명부.xlsx",
        [("김민지", 1023, fake_resident_number(1, "980101")), ("이영희", "A7", "0000002")],
        header=("이름", "사번", "주민등록번호"),
    )

    assert load_roster(path) == [
        RosterEntry("김민지", "0000001", "980101", "1023"),
        RosterEntry("이영희", "0000002", None, "A7"),
    ]


def test_load_roster_without_employee_id_column_leaves_id_empty(tmp_path):
    path = create_roster_workbook(tmp_path / "명부.xlsx", fake_roster_rows(["김철수"]))

    assert load_roster(path)[0].employee_id is None


# ── 동명이인 매칭 ────────────────────────────────

TWO_KIMS_DIFFERENT_BIRTH = [
    RosterEntry("김민지", "0000001", "980101", "1023"),
    RosterEntry("김민지", "0000002", "990505", "2048"),
]
TWO_KIMS_SAME_BIRTH = [
    RosterEntry("김민지", "0000001", "980101", "1023"),
    RosterEntry("김민지", "0000002", "980101", "2048"),
]


def test_match_employees_duplicate_name_found_by_employee_id_uses_birth_date():
    result = match_employees(
        ["김민지", "김민지(2)"],
        TWO_KIMS_DIFFERENT_BIRTH,
        {"김민지": "2048", "김민지(2)": "1023"},
    )

    assert result.has_problems is False
    assert [(e.sheet_name, e.password, e.name, e.name_suffix) for e in result.matched] == [
        ("김민지", "0000002", "김민지", "990505"),
        ("김민지(2)", "0000001", "김민지", "980101"),
    ]


def test_match_employees_duplicate_name_same_birth_date_needs_phone():
    result = match_employees(
        ["김민지", "김민지_2"], TWO_KIMS_SAME_BIRTH, {"김민지": "1023", "김민지_2": "2048"}
    )

    assert [(e.needs_phone_suffix, e.name_suffix) for e in result.matched] == [
        (True, None),
        (True, None),
    ]
    assert [e.employee_id for e in result.matched] == ["1023", "2048"]


def test_match_employees_three_same_name_only_shared_birth_dates_need_phone():
    entries = [*TWO_KIMS_SAME_BIRTH, RosterEntry("김민지", "0000003", "010303", "3000")]

    result = match_employees(
        ["김민지", "김민지(2)", "김민지(3)"],
        entries,
        {"김민지": "1023", "김민지(2)": "2048", "김민지(3)": "3000"},
    )

    assert [(e.name_suffix, e.needs_phone_suffix) for e in result.matched] == [
        (None, True),
        (None, True),
        ("010303", False),
    ]


def test_match_employees_duplicate_name_unknown_birth_date_needs_phone():
    entries = [
        RosterEntry("김민지", "0000001", None, "1"),
        RosterEntry("김민지", "0000002", None, "2"),
    ]

    result = match_employees(["김민지"], entries, {"김민지": "1"})

    assert result.matched[0].needs_phone_suffix is True


def test_match_employees_duplicate_name_without_sheet_employee_id_reports_duplicated():
    result = match_employees(["김민지", "김민지(2)"], TWO_KIMS_DIFFERENT_BIRTH, {"김민지": "1023"})

    assert [e.sheet_name for e in result.matched] == ["김민지"]
    assert result.duplicated == ("김민지(2)",)


def test_match_employees_duplicate_name_unknown_employee_id_reports_duplicated():
    result = match_employees(["김민지"], TWO_KIMS_DIFFERENT_BIRTH, {"김민지": "9999"})

    assert result.duplicated == ("김민지",)


def test_match_employees_two_sheets_same_employee_id_both_reported_shared():
    result = match_employees(
        ["김민지", "김민지(2)"], TWO_KIMS_DIFFERENT_BIRTH, {"김민지": "1023", "김민지(2)": "1023"}
    )

    # 사번을 잘못 적은 쪽이 앞 시트일 수도 있으므로 어느 쪽도 만들지 않는다
    assert result.matched == ()
    assert result.shared == ("김민지", "김민지(2)")
    assert result.has_problems


def test_match_employees_sheets_differing_only_in_spaces_reported_shared():
    result = match_employees(
        ["김민지", "이영희", "김 민지"],
        [RosterEntry("김민지", "0000001"), RosterEntry("이영희", "0000002")],
    )

    assert [e.sheet_name for e in result.matched] == ["이영희"]
    assert result.shared == ("김민지", "김 민지")


def test_match_employees_shared_takes_priority_over_invalid_password():
    result = match_employees(["김민지", "김 민지"], [RosterEntry("김민지", None)])

    assert result.shared == ("김민지", "김 민지")
    assert result.invalid == ()


def test_match_employees_numbered_sheet_without_duplicate_name_reports_missing():
    result = match_employees(["김철수", "김철수(2)"], [RosterEntry("김철수", "0000001")])

    assert [e.sheet_name for e in result.matched] == ["김철수"]
    assert result.missing == ("김철수(2)",)


def test_match_employees_single_name_ignores_employee_id_and_suffix():
    result = match_employees(
        ["김철수"], [RosterEntry("김철수", "0000001", "980101", "1")], {"김철수": "999"}
    )

    assert result.matched == (MatchedEmployee("김철수", "0000001"),)


def test_sheets_needing_employee_id_returns_only_duplicate_name_sheets():
    entries = [*TWO_KIMS_DIFFERENT_BIRTH, RosterEntry("이영희", "0000003")]

    assert sheets_needing_employee_id(["김민지", "이영희", "김민지(2)", "박민수"], entries) == [
        "김민지",
        "김민지(2)",
    ]


# ── 시트 안의 사번 ───────────────────────────────


def _write_sheets(path, sheets):
    workbook = Workbook()
    workbook.remove(workbook.active)
    for title, rows in sheets.items():
        sheet = workbook.create_sheet(title)
        for row in rows:
            sheet.append(list(row))
    workbook.save(path)
    return path


def test_read_sheet_employee_ids_label_then_value_to_the_right(tmp_path):
    path = _write_sheets(
        tmp_path / "급여대장.xlsx",
        {
            "김민지": [("급여명세서",), ("성명", "김민지", "사 번", None, 1023)],
            "김민지(2)": [("사번: A-7",)],
            "요약": [("합계",)],
        },
    )

    assert read_sheet_employee_ids(path, ["김민지", "김민지(2)", "요약", "없는시트"]) == {
        "김민지": "1023",
        "김민지(2)": "A-7",
    }


def test_read_sheet_employee_ids_beyond_search_rows_not_found(tmp_path, monkeypatch):
    monkeypatch.setattr("payslip.config.SHEET_EMPLOYEE_ID_SEARCH_ROWS", 2)
    path = _write_sheets(tmp_path / "급여대장.xlsx", {"김민지": [(), (), ("사번", 1023)]})

    assert read_sheet_employee_ids(path, ["김민지"]) == {}


def test_read_sheet_employee_ids_fixture_workbook(tmp_path):
    path = create_payroll_workbook(
        tmp_path / "급여대장.xlsx",
        employee_names=["김민지", "김민지(2)"],
        employee_ids={"김민지(2)": "2048"},
    )

    assert read_sheet_employee_ids(path, ["김민지", "김민지(2)"]) == {"김민지(2)": "2048"}


def test_match_employees_roster_only_employees_reported_in_roster_order_not_blocking():
    entries = [
        RosterEntry("박민수", "0000003"),
        RosterEntry("김철수", "0000001"),
        RosterEntry("최지우", None),  # 주민번호가 잘못되어도 시트가 없는 것은 알린다
        RosterEntry("합계", None),  # 명부 아래의 합계 줄
    ]

    result = match_employees(["김 철수"], entries)

    assert result.without_sheet == (("박민수", None), ("최지우", None))
    assert result.has_problems is False


def test_match_employees_sheet_with_problem_is_not_reported_as_without_sheet():
    entries = [RosterEntry("김철수", None), RosterEntry("이영희", "0000002")]

    result = match_employees(["김철수", "이영희", "이 영희"], entries)

    assert (result.invalid, result.shared) == (("김철수",), ("이영희", "이 영희"))
    assert result.without_sheet == ()


def test_match_employees_same_name_without_sheet_reported_with_employee_id():
    result = match_employees(["김민지"], TWO_KIMS_DIFFERENT_BIRTH, {"김민지": "1023"})

    assert result.without_sheet == (("김민지", "2048"),)


def test_match_employees_undecided_same_name_is_not_reported_as_without_sheet():
    result = match_employees(["김민지"], TWO_KIMS_DIFFERENT_BIRTH)

    assert result.duplicated == ("김민지",)
    assert result.without_sheet == ()


def test_problem_count_adds_every_problem_list():
    match = RosterMatch(
        matched=(),
        missing=("가",),
        duplicated=("나", "다"),
        invalid=("라",),
        shared=("마", "바"),
    )
    assert match.problem_count == 6
    assert match.has_problems is True
    assert RosterMatch((), (), (), ()).problem_count == 0


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("", (0, 1, 2)),
        ("민지", (0,)),
        ("김 민지", (0,)),  # 공백은 무시한다
        ("kim", (2,)),  # 대소문자는 구분하지 않는다
        (unicodedata.normalize("NFD", "이영희"), (1,)),
        ("박", ()),
    ],
)
def test_find_employees_matches_part_of_name(query, expected):
    employees = [
        MatchedEmployee("김민지(2)", "0000001", name="김민지"),
        MatchedEmployee("이 영희", "0000002"),
        MatchedEmployee("Kim", "0000003"),
    ]

    assert find_employees(employees, query) == expected


def test_find_employees_does_not_search_password():
    assert find_employees([MatchedEmployee("이영희", "0000002")], "0000002") == ()


# ── check_names_inside_sheets ────────────────────

ROSTER = [RosterEntry("김철수", "0000001"), RosterEntry("이영희", "0000002")]


def _check_sheet(tmp_path, cells, sheet_name="이영희", entries=ROSTER, name=""):
    """cells(칸 → 값)만 적힌 시트 하나를 만들어 확인한 결과."""
    workbook = Workbook()
    workbook.active.title = sheet_name
    for address, value in cells.items():
        workbook.active[address] = value
    workbook.save(tmp_path / "급여대장.xlsx")
    match = RosterMatch((MatchedEmployee(sheet_name, "0000002", name=name),), (), (), ())
    return check_names_inside_sheets(match, tmp_path / "급여대장.xlsx", entries)


@pytest.mark.parametrize(
    "cells",
    [
        {"A3": "성명", "B3": "김철수"},
        {"A3": "성 명", "D3": "김 철수"},  # 합친 칸이라 사이가 비어 있음
        {"A3": "성명: 김철수"},
        {"A3": "이름：김철수 님"},
        {"A3": "성명", "B3": "부서", "A4": "김철수", "B4": "영업"},  # 제목이 옆으로 늘어선 표
        {"A3": "성명", "B3": unicodedata.normalize("NFD", "김철수")},
        {
            "A3": "성명",
            "B3": "김철수",
            "A9": "이영희",
        },  # 다른 곳에 그 이름이 있어도 성명 칸을 믿는다
    ],
)
def test_check_names_inside_sheets_other_employee_is_not_made(tmp_path, cells):
    match = _check_sheet(tmp_path, cells)

    assert match.matched == ()
    assert match.mismatched == (("이영희", "김철수"),)
    assert match.problem_count == 1


@pytest.mark.parametrize(
    "cells",
    [
        {"A3": "성명", "B3": "이영희"},
        {"A3": "성명: 이 영희 귀하"},
        {"A3": "성명", "B3": "부서", "A4": "이영희", "B4": "영업"},
        {"A1": "이영희 님", "A9": "작성자", "B9": "김철수"},  # 성명 칸은 없지만 이름이 있음
    ],
)
def test_check_names_inside_sheets_own_name_is_fine(tmp_path, cells):
    match = _check_sheet(tmp_path, cells)

    assert [employee.sheet_name for employee in match.matched] == ["이영희"]
    assert (match.mismatched, match.unverified) == ((), ())


@pytest.mark.parametrize(
    "cells",
    [
        {"A1": "급여명세서"},
        {"A3": "성명"},
        {"A3": "성명", "B3": "없는사람"},  # 명부에 없는 이름이라 누구인지 모른다
        {"A9": "작성자", "B9": "김철수"},
    ],
)
def test_check_names_inside_sheets_unknown_is_made_but_reported(tmp_path, cells):
    match = _check_sheet(tmp_path, cells)

    assert [employee.sheet_name for employee in match.matched] == ["이영희"]
    assert match.unverified == ("이영희",)
    assert match.has_problems is False


def test_check_names_inside_sheets_numbered_sheet_uses_roster_name(tmp_path):
    match = _check_sheet(
        tmp_path, {"A3": "성명", "B3": "이영희"}, sheet_name="이영희(2)", name="이영희"
    )

    assert (match.mismatched, match.unverified) == ((), ())


def test_check_names_inside_sheets_name_with_extra_letter_is_not_blocked(tmp_path):
    entries = [RosterEntry("이영희", "0000001"), RosterEntry("이영희B", "0000002")]

    match = _check_sheet(
        tmp_path, {"A3": "성명", "B3": "이영희"}, sheet_name="이영희B", entries=entries
    )

    assert match.mismatched == ()
    assert match.unverified == ("이영희B",)

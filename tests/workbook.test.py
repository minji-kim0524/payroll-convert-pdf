"""core/workbook.py 테스트."""

import pytest
from make_fixtures import FAKE_FILE_PASSWORD, create_payroll_workbook, encrypt_workbook

from payslip.core.workbook import (
    WorkbookOpenError,
    WorkbookPasswordError,
    WorkbookPasswordRequiredError,
    classify_sheets,
    decrypted_copy,
    guess_roster_sheet,
    is_employee_sheet,
    is_encrypted_workbook,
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


# ── 암호가 걸린 파일 ─────────────────────────────


@pytest.fixture
def plain_workbook(tmp_path):
    return create_payroll_workbook(tmp_path / "급여대장.xlsx", employee_names=["김철수"])


@pytest.fixture
def encrypted_workbook(plain_workbook, tmp_path):
    return encrypt_workbook(plain_workbook, tmp_path / "암호 급여대장.xlsx")


def test_is_encrypted_workbook_by_kind(plain_workbook, encrypted_workbook, tmp_path):
    text_file = tmp_path / "메모.xlsx"
    text_file.write_text("엑셀 아님", encoding="utf-8")

    assert is_encrypted_workbook(encrypted_workbook) is True
    assert is_encrypted_workbook(plain_workbook) is False
    assert is_encrypted_workbook(text_file) is False
    assert is_encrypted_workbook(tmp_path / "없는파일.xlsx") is False


def test_load_sheet_names_encrypted_with_password_reads_names(encrypted_workbook):
    assert load_sheet_names(encrypted_workbook, FAKE_FILE_PASSWORD) == ["요약", "김철수"]


@pytest.mark.parametrize("password", [None, ""])
def test_load_sheet_names_encrypted_without_password_raises_required(encrypted_workbook, password):
    with pytest.raises(WorkbookPasswordRequiredError, match="암호가 걸린 파일"):
        load_sheet_names(encrypted_workbook, password)


def test_load_sheet_names_encrypted_wrong_password_raises_password_error(encrypted_workbook):
    with pytest.raises(WorkbookPasswordError, match="암호가 맞지 않습니다") as error:
        load_sheet_names(encrypted_workbook, "wrong-pass")

    assert "wrong-pass" not in str(error.value)


def test_load_sheet_names_plain_workbook_ignores_password(plain_workbook):
    assert load_sheet_names(plain_workbook, "anything") == ["요약", "김철수"]


def test_decrypted_copy_encrypted_makes_readable_copy_then_deletes(encrypted_workbook):
    with decrypted_copy(encrypted_workbook, FAKE_FILE_PASSWORD) as copy_path:
        assert copy_path != encrypted_workbook
        assert copy_path.suffix == ".xlsx"
        assert load_sheet_names(copy_path) == ["요약", "김철수"]

    assert not copy_path.exists()
    assert not copy_path.parent.exists()


def test_decrypted_copy_deletes_copy_even_on_error(encrypted_workbook):
    with (
        pytest.raises(RuntimeError),
        decrypted_copy(encrypted_workbook, FAKE_FILE_PASSWORD) as path,
    ):
        copy_path = path
        raise RuntimeError

    assert not copy_path.parent.exists()


def test_decrypted_copy_plain_workbook_returns_original(plain_workbook):
    with decrypted_copy(plain_workbook, None) as path:
        assert path == plain_workbook

    assert plain_workbook.exists()

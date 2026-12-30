"""core/pipeline.py 테스트. 실제 Excel·LibreOffice 대신 가짜 변환기를 쓴다."""

from pathlib import Path

import pytest
from make_fixtures import (
    FAKE_FILE_PASSWORD,
    create_payroll_workbook,
    create_roster_workbook,
    encrypt_workbook,
    fake_resident_number,
    fake_roster_rows,
    write_blank_pdf,
)
from openpyxl import load_workbook
from pypdf import PasswordType, PdfReader, PdfWriter

from payslip.converters.base import ConversionError
from payslip.core import pipeline
from payslip.core.encrypt import EncryptionCheckError
from payslip.core.pipeline import (
    build_preview,
    find_existing_payslips,
    generate_payslips,
    run_generation,
)
from payslip.core.roster import MatchedEmployee


class FakeConverter:
    """빈 PDF를 만드는 가짜 변환기. fail_on에 있는 시트는 변환에 실패한다."""

    def __init__(self, fail_on: set[str] | None = None, crash_on: set[str] | None = None):
        self.fail_on = fail_on or set()
        self.crash_on = crash_on or set()
        self.converted: list[str] = []
        self.output_paths: list[Path] = []
        self.workbook_paths: list[Path] = []
        self.workbook_existed: list[bool] = []  # 변환하는 순간 급여대장 파일이 있었는지
        self.closed = False
        self.prepared: list[str] = []

    def prepare(self, workbook_path: Path, sheet_names) -> None:
        assert not self.converted  # 변환을 시작하기 전에 알려야 묶을 수 있다
        self.prepared = list(sheet_names)

    def convert(self, workbook_path: Path, sheet_name: str, output_path: Path) -> None:
        self.output_paths.append(output_path)
        self.workbook_paths.append(workbook_path)
        self.workbook_existed.append(workbook_path.exists())
        if sheet_name in self.fail_on:
            raise ConversionError("인쇄 영역이 비어 있습니다")
        if sheet_name in self.crash_on:
            raise RuntimeError("예상하지 못한 오류")
        write_blank_pdf(output_path)
        self.converted.append(sheet_name)

    def close(self) -> None:
        self.closed = True


# ── build_preview ────────────────────────────────


def test_build_preview_roster_inside_payroll_excludes_roster_sheet(tmp_path):
    path = create_payroll_workbook(
        tmp_path / "2026년 10월 급여대장.xlsx",
        roster_rows=fake_roster_rows(["김철수", "이영희"]),
        roster_sheet="명단",
    )

    preview = build_preview(path, path, roster_sheet="명단")

    assert preview.sheets.employee_sheets == ("김철수", "이영희", "박민수")
    assert preview.sheets.excluded_sheets == ("요약", "명단")
    assert [e.sheet_name for e in preview.roster_match.matched] == ["김철수", "이영희"]
    assert preview.roster_match.missing == ("박민수",)
    assert preview.pay_period == 10


def test_build_preview_separate_roster_file_matches_all(tmp_path):
    payroll = create_payroll_workbook(tmp_path / "급여대장.xlsx")
    roster = create_roster_workbook(tmp_path / "명부.xlsx", fake_roster_rows())

    preview = build_preview(payroll, roster)

    assert len(preview.roster_match.matched) == 3
    assert preview.roster_match.has_problems is False
    assert preview.pay_period is None


def test_build_preview_duplicate_names_matched_by_sheet_employee_id(tmp_path):
    payroll = create_payroll_workbook(
        tmp_path / "급여대장.xlsx",
        employee_names=["김민지", "김민지(2)", "김민지(3)", "이영희"],
        employee_ids={"김민지": "2048", "김민지(2)": "1023", "김민지(3)": "3000"},
    )
    roster = create_roster_workbook(
        tmp_path / "명부.xlsx",
        [
            ("김민지", 1023, fake_resident_number(1, "980101")),
            ("김민지", 2048, fake_resident_number(2, "990505")),
            ("김민지", 3000, fake_resident_number(3, "990505")),
            ("이영희", 4000, fake_resident_number(4)),
        ],
        header=("성명", "사번", "주민등록번호"),
    )

    match = build_preview(payroll, roster).roster_match

    assert match.has_problems is False
    assert [
        (e.sheet_name, e.password, e.name_suffix, e.needs_phone_suffix) for e in match.matched
    ] == [
        ("김민지", "0000002", None, True),
        ("김민지(2)", "0000001", "980101", False),
        ("김민지(3)", "0000003", None, True),
        ("이영희", "0000004", None, False),
    ]


@pytest.mark.parametrize("is_encrypted", [False, True])
def test_build_preview_copied_sheet_of_other_employee_is_not_made(tmp_path, is_encrypted):
    path = create_payroll_workbook(tmp_path / "10월.xlsx", roster_rows=fake_roster_rows())
    workbook = load_workbook(path)
    # 김철수 시트를 복사해 탭 이름만 이영희로 바꾼 급여대장
    workbook["이영희"]["A2"], workbook["이영희"]["B2"] = "성명", "김철수"
    workbook.save(path)
    password = FAKE_FILE_PASSWORD if is_encrypted else None
    if is_encrypted:
        path = encrypt_workbook(path, tmp_path / "잠긴 10월.xlsx")

    match = build_preview(path, path, "직원명부", workbook_password=password).roster_match

    assert [employee.sheet_name for employee in match.matched] == ["김철수", "박민수"]
    assert match.mismatched == (("이영희", "김철수"),)


def test_build_preview_employee_without_sheet_is_reported_and_others_are_made(tmp_path):
    names = ["김철수", "이영희"]
    path = create_payroll_workbook(tmp_path / "10월.xlsx", names, roster_rows=fake_roster_rows())

    match = build_preview(path, path, "직원명부").roster_match

    # 시트 안 이름 확인을 거친 뒤에도 남아 있어야 한다
    assert match.without_sheet == (("박민수", None),)
    assert [employee.sheet_name for employee in match.matched] == names
    assert match.has_problems is False


def test_build_preview_encrypted_workbook_with_roster_inside_uses_same_password(tmp_path):
    plain = create_payroll_workbook(tmp_path / "원본.xlsx", roster_rows=fake_roster_rows())
    workbook = encrypt_workbook(plain, tmp_path / "2026년 10월 급여대장.xlsx")

    preview = build_preview(workbook, workbook, "직원명부", workbook_password=FAKE_FILE_PASSWORD)

    assert len(preview.roster_match.matched) == 3
    assert preview.workbook_password == FAKE_FILE_PASSWORD
    assert FAKE_FILE_PASSWORD not in repr(preview)


def test_build_preview_encrypted_separate_roster_uses_roster_password(tmp_path):
    payroll = create_payroll_workbook(tmp_path / "급여대장.xlsx")
    plain_roster = create_roster_workbook(tmp_path / "원본 명부.xlsx", fake_roster_rows())
    roster = encrypt_workbook(plain_roster, tmp_path / "명부.xlsx", password="roster-pass")

    preview = build_preview(payroll, roster, roster_password="roster-pass")

    assert len(preview.roster_match.matched) == 3
    assert preview.workbook_password is None


# ── run_generation ───────────────────────────────


def test_run_generation_encrypted_workbook_uses_temp_copy_and_closes_first(tmp_path):
    plain = create_payroll_workbook(tmp_path / "원본.xlsx", roster_rows=fake_roster_rows())
    workbook = encrypt_workbook(plain, tmp_path / "급여대장.xlsx")
    preview = build_preview(workbook, workbook, "직원명부", workbook_password=FAKE_FILE_PASSWORD)
    converter = FakeConverter()

    report = run_generation(
        preview, preview.roster_match.matched, 10, tmp_path / "out", lambda: converter
    )

    assert len(report.succeeded) == 3
    assert converter.closed
    assert converter.workbook_paths[0] != workbook
    assert all(converter.workbook_existed)  # 변환하는 동안에는 사본이 있었다
    assert not converter.workbook_paths[0].parent.exists()  # 푼 사본은 폴더째 삭제


def test_run_generation_plain_workbook_uses_original_and_closes_on_crash(tmp_path):
    workbook = create_payroll_workbook(tmp_path / "급여대장.xlsx", roster_rows=fake_roster_rows())
    preview = build_preview(workbook, workbook, "직원명부")
    converter = FakeConverter()

    def broken_generate(*args, **kwargs):
        raise RuntimeError

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("payslip.core.pipeline.generate_payslips", broken_generate)
        with pytest.raises(RuntimeError):
            run_generation(preview, [], 10, tmp_path / "out", lambda: converter)

    assert converter.closed
    assert workbook.exists()


# ── generate_payslips ────────────────────────────

EMPLOYEES = [MatchedEmployee("김철수", "0000001"), MatchedEmployee("이영희", "0000002")]


def test_generate_payslips_all_succeed_creates_encrypted_pdfs(tmp_path):
    output_dir = tmp_path / "output"

    report = generate_payslips(
        tmp_path / "급여대장.xlsx", EMPLOYEES, 10, output_dir, FakeConverter()
    )

    assert [path.name for path in report.succeeded] == [
        "10월 급여명세서(김철수).pdf",
        "10월 급여명세서(이영희).pdf",
    ]
    assert report.failed == ()
    assert report.succeeded_sheet_names == ("김철수", "이영희")
    reader = PdfReader(output_dir / "10월 급여명세서(이영희).pdf")
    assert reader.decrypt("0000002") == PasswordType.USER_PASSWORD


def test_generate_payslips_tells_converter_all_sheets_in_order(tmp_path):
    converter = FakeConverter()

    generate_payslips(tmp_path / "급여대장.xlsx", EMPLOYEES, 10, tmp_path / "output", converter)

    assert converter.prepared == converter.converted == ["김철수", "이영희"]


def test_generate_payslips_conversion_error_continues_with_others(tmp_path):
    converter = FakeConverter(fail_on={"김철수"})

    report = generate_payslips(tmp_path / "x.xlsx", EMPLOYEES, 10, tmp_path / "out", converter)

    assert [path.name for path in report.succeeded] == ["10월 급여명세서(이영희).pdf"]
    assert report.failed[0].sheet_name == "김철수"
    assert "PDF 변환에 실패" in report.failed[0].reason


def test_generate_payslips_unexpected_error_reports_without_details(tmp_path):
    converter = FakeConverter(crash_on={"김철수"})

    report = generate_payslips(tmp_path / "x.xlsx", EMPLOYEES, 10, tmp_path / "out", converter)

    assert report.failed[0].reason == "처리 중 알 수 없는 오류가 발생했습니다(RuntimeError)."
    assert len(report.succeeded) == 1


def test_generate_payslips_existing_file_is_not_overwritten(tmp_path):
    output_dir = tmp_path / "out"
    output_dir.mkdir()
    existing = output_dir / "10월 급여명세서(김철수).pdf"
    existing.write_bytes(b"existing")
    converter = FakeConverter()

    report = generate_payslips(tmp_path / "x.xlsx", EMPLOYEES, 10, output_dir, converter)

    assert existing.read_bytes() == b"existing"
    assert "이미 있습니다" in report.failed[0].reason
    assert converter.converted == ["이영희"]  # 이미 있으면 변환도 하지 않는다


def test_generate_payslips_deletes_pdf_that_fails_encryption_check(tmp_path, monkeypatch):
    real_encrypt = pipeline.encrypt_pdf

    def weak_for_kim(source, destination, password):
        if "김철수" in destination.name:  # 이 직원만 약한 방식으로 암호가 걸렸다고 하자
            writer = PdfWriter(clone_from=source)
            writer.encrypt(password, algorithm="RC4-128")
            writer.write(destination)
        else:
            real_encrypt(source, destination, password)

    monkeypatch.setattr(pipeline, "encrypt_pdf", weak_for_kim)
    output_dir = tmp_path / "out"

    report = generate_payslips(tmp_path / "x.xlsx", EMPLOYEES, 10, output_dir, FakeConverter())

    assert report.failed[0].sheet_name == "김철수"
    assert "암호 확인에 실패해 만든 PDF를 지웠습니다" in report.failed[0].reason
    assert "AES-256" in report.failed[0].reason
    assert not (output_dir / "10월 급여명세서(김철수).pdf").exists()
    assert [path.name for path in report.succeeded] == ["10월 급여명세서(이영희).pdf"]


@pytest.mark.parametrize("crash", [False, True])
def test_generate_payslips_plain_pdfs_are_deleted(tmp_path, crash):
    converter = FakeConverter(crash_on={"이영희"} if crash else None)

    generate_payslips(tmp_path / "x.xlsx", EMPLOYEES, 10, tmp_path / "out", converter)

    assert converter.output_paths
    assert not any(path.exists() for path in converter.output_paths)
    assert not converter.output_paths[0].parent.exists()  # 임시 폴더째 삭제


def test_generate_payslips_invalid_month_reports_every_employee(tmp_path):
    report = generate_payslips(
        tmp_path / "x.xlsx", EMPLOYEES, 13, tmp_path / "out", FakeConverter()
    )

    assert len(report.failed) == 2
    assert all("귀속월" in failure.reason for failure in report.failed)


def test_generate_payslips_on_progress_reports_each_employee_then_finish(tmp_path):
    calls = []

    generate_payslips(
        tmp_path / "x.xlsx",
        EMPLOYEES,
        10,
        tmp_path / "out",
        FakeConverter(fail_on={"김철수"}),
        on_progress=lambda done, total, name: calls.append((done, total, name)),
    )

    assert calls == [(0, 2, "김철수"), (1, 2, "이영희"), (2, 2, None)]


def test_generate_payslips_duplicate_names_use_suffix_in_filename(tmp_path):
    employees = [
        MatchedEmployee("김민지", "0000001", name="김민지", name_suffix="980101"),
        MatchedEmployee("김민지(2)", "0000002", name="김민지", name_suffix="1234"),
    ]
    converter = FakeConverter()

    report = generate_payslips(tmp_path / "x.xlsx", employees, 10, tmp_path / "out", converter)

    assert [path.name for path in report.succeeded] == [
        "10월 급여명세서(김민지_980101).pdf",
        "10월 급여명세서(김민지_1234).pdf",
    ]
    assert converter.converted == ["김민지", "김민지(2)"]  # 변환은 시트 이름으로 한다
    assert report.succeeded_sheet_names == ("김민지", "김민지(2)")


def test_generate_payslips_phone_suffix_missing_reports_failure(tmp_path):
    employees = [MatchedEmployee("김민지", "0000001", name="김민지", needs_phone_suffix=True)]
    converter = FakeConverter()

    report = generate_payslips(tmp_path / "x.xlsx", employees, 10, tmp_path / "out", converter)

    assert report.succeeded == ()
    assert "휴대폰번호 뒤 4자리" in report.failed[0].reason
    assert converter.converted == []


# ── 멈추기 ───────────────────────────────────────

THREE_EMPLOYEES = [
    MatchedEmployee("김철수", "0000001"),
    MatchedEmployee("이영희", "0000002"),
    MatchedEmployee("박민수", "0000003"),
]


def test_generate_payslips_stop_keeps_made_pdfs_and_lists_the_rest(tmp_path):
    converter = FakeConverter()
    progress: list[tuple] = []
    output_dir = tmp_path / "out"

    report = generate_payslips(
        tmp_path / "x.xlsx",
        THREE_EMPLOYEES,
        10,
        output_dir,
        converter,
        on_progress=lambda *args: progress.append(args),
        should_stop=lambda: len(converter.converted) >= 1,
    )

    assert report.stopped
    assert converter.converted == ["김철수"]  # 멈춘 뒤에는 변환하지 않는다
    assert [path.name for path in output_dir.iterdir()] == ["10월 급여명세서(김철수).pdf"]
    assert report.succeeded_sheet_names == ("김철수",)
    assert [(f.sheet_name, f.reason, f.stopped) for f in report.failed] == [
        ("이영희", pipeline.STOPPED_REASON, True),
        ("박민수", pipeline.STOPPED_REASON, True),
    ]
    assert (3, 3, None) not in progress  # '모두 처리했습니다'를 알리지 않는다


def test_generate_payslips_stop_before_start_makes_nothing(tmp_path):
    converter = FakeConverter()

    report = generate_payslips(
        tmp_path / "x.xlsx", EMPLOYEES, 10, tmp_path / "out", converter, should_stop=lambda: True
    )

    assert report.stopped
    assert report.succeeded == ()
    assert converter.converted == []
    assert [failure.sheet_name for failure in report.failed] == ["김철수", "이영희"]


def test_generate_payslips_stop_keeps_real_failures_separate(tmp_path):
    converter = FakeConverter(fail_on={"김철수"})

    report = generate_payslips(
        tmp_path / "x.xlsx",
        THREE_EMPLOYEES,
        10,
        tmp_path / "out",
        converter,
        should_stop=lambda: len(converter.output_paths) >= 2,
    )

    assert [(f.sheet_name, f.stopped) for f in report.failed] == [
        ("김철수", False),
        ("박민수", True),
    ]
    assert report.succeeded_sheet_names == ("이영희",)


def test_generate_payslips_without_stop_is_not_stopped(tmp_path):
    report = generate_payslips(
        tmp_path / "x.xlsx",
        EMPLOYEES,
        10,
        tmp_path / "out",
        FakeConverter(),
        should_stop=lambda: False,
    )

    assert not report.stopped
    assert report.failed == ()


def test_run_generation_passes_stop_check_and_closes_converter(tmp_path):
    workbook = create_payroll_workbook(
        tmp_path / "2026년 10월 급여대장.xlsx", roster_rows=fake_roster_rows()
    )
    preview = build_preview(workbook, workbook, roster_sheet="직원명부")
    converter = FakeConverter()

    report = run_generation(
        preview, THREE_EMPLOYEES, 10, tmp_path / "out", lambda: converter, should_stop=lambda: True
    )

    assert report.stopped
    assert converter.closed


# ── 이미 만들어진 PDF ────────────────────────────


def _make_old_pdf(output_dir: Path, name: str = "김철수") -> Path:
    output_dir.mkdir(exist_ok=True)
    old = output_dir / f"10월 급여명세서({name}).pdf"
    old.write_bytes(b"old")
    return old


def test_find_existing_payslips_returns_only_employees_with_pdf(tmp_path):
    _make_old_pdf(tmp_path)
    needs_phone = MatchedEmployee("김민지", "0000009", name="김민지", needs_phone_suffix=True)

    assert find_existing_payslips([*EMPLOYEES, needs_phone], 10, tmp_path) == ("김철수",)
    assert find_existing_payslips(EMPLOYEES, 9, tmp_path) == ()
    assert find_existing_payslips(EMPLOYEES, 10, tmp_path / "없는 폴더") == ()


def test_generate_payslips_replaces_only_confirmed_sheets(tmp_path):
    output_dir = tmp_path / "out"
    kim, lee = _make_old_pdf(output_dir), _make_old_pdf(output_dir, "이영희")

    report = generate_payslips(
        tmp_path / "x.xlsx", EMPLOYEES, 10, output_dir, FakeConverter(), replace_sheets={"김철수"}
    )

    assert report.succeeded == (kim,)
    assert PdfReader(kim).decrypt(EMPLOYEES[0].password) == PasswordType.USER_PASSWORD
    assert [failure.sheet_name for failure in report.failed] == ["이영희"]
    assert lee.read_bytes() == b"old"
    assert sorted(output_dir.iterdir()) == sorted([kim, lee])  # 임시 폴더가 남지 않는다


@pytest.mark.parametrize("problem", ["변환", "암호 확인", "바꾸기"])
def test_generate_payslips_replace_failure_keeps_old_pdf(tmp_path, monkeypatch, problem):
    output_dir = tmp_path / "out"
    old = _make_old_pdf(output_dir)
    converter = FakeConverter(fail_on={"김철수"} if problem == "변환" else None)

    def fail_check(*args):
        raise EncryptionCheckError("확인 실패")

    def fail_replace(*args):
        raise PermissionError("열려 있음")

    if problem == "암호 확인":
        monkeypatch.setattr(pipeline, "verify_encrypted_pdf", fail_check)
    elif problem == "바꾸기":
        monkeypatch.setattr(pipeline.os, "replace", fail_replace)

    report = generate_payslips(
        tmp_path / "x.xlsx", EMPLOYEES[:1], 10, output_dir, converter, replace_sheets={"김철수"}
    )

    assert "기존 파일은 그대로 두었습니다" in report.failed[0].reason
    if problem == "바꾸기":
        assert "열려 있으면 닫고" in report.failed[0].reason
    assert list(output_dir.iterdir()) == [old]
    assert old.read_bytes() == b"old"


def test_generate_payslips_stop_keeps_old_pdf_of_remaining(tmp_path):
    output_dir = tmp_path / "out"
    old = _make_old_pdf(output_dir)

    generate_payslips(
        tmp_path / "x.xlsx",
        EMPLOYEES,
        10,
        output_dir,
        FakeConverter(),
        should_stop=lambda: True,
        replace_sheets={"김철수"},
    )

    assert old.read_bytes() == b"old"


def test_generate_payslips_replace_does_not_touch_file_made_in_same_run(tmp_path):
    """이름이 같아지는 두 시트를 새로 만들어도, 앞 직원의 새 PDF를 뒤 직원이 지우지 않는다."""
    output_dir = tmp_path / "out"
    old = _make_old_pdf(output_dir)
    employees = [MatchedEmployee("김철수", "0000001"), MatchedEmployee("김철수.", "0000002")]

    report = generate_payslips(
        tmp_path / "x.xlsx",
        employees,
        10,
        output_dir,
        FakeConverter(),
        replace_sheets={"김철수", "김철수."},
    )

    assert report.succeeded_sheet_names == ("김철수",)
    assert "이미 있습니다" in report.failed[0].reason
    assert PdfReader(old).decrypt("0000001") == PasswordType.USER_PASSWORD

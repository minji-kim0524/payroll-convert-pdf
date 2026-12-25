"""core/diagnostics.py 테스트. 문제 해결용 기록에 개인정보가 들어가지 않는지 확인한다."""

import os
import re
from datetime import datetime
from pathlib import Path

import pytest
from make_fixtures import (
    FAKE_EMPLOYEES,
    FAKE_FILE_PASSWORD,
    create_payroll_workbook,
    create_roster_workbook,
    encrypt_workbook,
    fake_roster_rows,
    write_blank_pdf,
)

from payslip import __version__, config
from payslip.converters.base import ConversionError
from payslip.core import diagnostics
from payslip.core.diagnostics import DiagnosticLog, describe_error, export_filename, start_log
from payslip.core.pipeline import build_preview, generate_payslips, run_generation


@pytest.fixture(autouse=True)
def fresh_log():
    """테스트마다 새 기록을 쓰고, 끝나면 원래 기록으로 돌린다."""
    previous = diagnostics.current_log()
    log = DiagnosticLog()
    diagnostics._set_current(log)
    yield log
    diagnostics._set_current(previous)


def _raise(error: BaseException, cause: BaseException | None = None) -> BaseException:
    try:
        if cause is None:
            raise error
        raise error from cause
    except BaseException as caught:
        return caught


# ── 한 줄 남기기 ──────────────────────────────────


def test_note_adds_time_and_message_after_header(fresh_log):
    diagnostics.note("화면: 파일 선택")

    text = fresh_log.text()
    assert text.startswith(diagnostics.HEADER)
    assert re.search(r"^\d\d:\d\d:\d\d\.\d{3}  화면: 파일 선택$", text, re.MULTILINE)


def test_note_error_keeps_type_and_location_but_not_message(fresh_log):
    error = _raise(ValueError("김철수 0000001 /Users/someone/급여대장.xlsx"))

    diagnostics.note_error("직원 1/3 실패", error)

    text = fresh_log.text()
    assert "직원 1/3 실패: ValueError" in text
    assert "diagnostics.test.py:" in text  # 코드 위치는 파일 이름과 줄만
    assert "김철수" not in text
    assert "0000001" not in text
    assert "/Users/someone" not in text
    assert str(Path(__file__).parent) not in text  # 폴더 경로도 남기지 않는다


def test_describe_error_follows_cause_types():
    error = _raise(ConversionError("이영희 시트"), cause=KeyError("이영희"))

    assert describe_error(error) == "ConversionError ← KeyError"


def test_describe_error_adds_excel_error_code():
    class com_error(Exception):  # noqa: N801 (pywin32의 오류 이름을 흉내 낸다)
        pass

    error = _raise(ConversionError("x"), cause=com_error(-2146827284, "김철수", None, None))

    assert describe_error(error) == "ConversionError ← com_error(0x800A03EC)"


def test_describe_error_adds_os_error_number_without_path():
    error = FileNotFoundError(2, "없음", "/Users/someone/김철수.pdf")

    assert describe_error(error) == "FileNotFoundError(2)"


def test_save_copy_writes_this_run(fresh_log, tmp_path):
    diagnostics.note("생성 시작: 직원 3명")

    saved = fresh_log.save_copy(tmp_path / "문제 기록.txt")

    assert saved.read_text(encoding="utf-8") == fresh_log.text()


def test_export_filename_has_date_and_time():
    assert export_filename(datetime(2026, 12, 9, 14, 32)) == "문제 기록 2026-12-09 1432.txt"


# ── 기록 파일 ────────────────────────────────────


def test_start_log_writes_file_with_header_and_version(tmp_path):
    log = start_log(tmp_path / "logs")

    assert diagnostics.current_log() is log
    content = log.path.read_text(encoding="utf-8")
    assert content.startswith(diagnostics.HEADER)
    assert f"프로그램 버전 {__version__}" in content
    assert log.path.name.startswith(config.LOG_FILENAME_PREFIX)


def test_start_log_keeps_only_recent_logs(tmp_path):
    for day in range(1, 13):
        (tmp_path / f"{config.LOG_FILENAME_PREFIX}202601{day:02d}-000000-1.log").write_text("")
    other = tmp_path / "다른 파일.txt"
    other.write_text("")

    log = start_log(tmp_path, keep=10)

    logs = sorted(path.name for path in tmp_path.glob(f"{config.LOG_FILENAME_PREFIX}*.log"))
    assert len(logs) == 10
    assert log.path.name in logs
    assert f"{config.LOG_FILENAME_PREFIX}20260101-000000-1.log" not in logs
    assert other.exists()


def test_start_log_unwritable_folder_keeps_log_in_memory(tmp_path):
    blocker = tmp_path / "파일"
    blocker.write_text("")

    log = start_log(blocker / "logs")

    assert log.path is None
    log.note("계속 기록됨")
    assert "계속 기록됨" in log.text()


def test_note_after_log_file_removed_keeps_going(tmp_path):
    log = start_log(tmp_path / "logs")
    os.remove(log.path)
    log.path.parent.rmdir()

    log.note("파일이 없어도 계속")

    assert log.path is None
    assert "파일이 없어도 계속" in log.text()


@pytest.mark.parametrize(
    ("platform", "expected_parts"),
    [
        ("win32", ("Local", "payslip", "logs")),
        ("darwin", ("Library", "Logs", "payslip")),
        ("linux", (".local", "state", "payslip", "logs")),
    ],
)
def test_default_log_dir_per_platform(monkeypatch, tmp_path, platform, expected_parts):
    monkeypatch.setattr(diagnostics.sys, "platform", platform)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "AppData" / "Local"))

    assert diagnostics.default_log_dir().parts[-len(expected_parts) :] == expected_parts


# ── 개인정보가 들어가지 않는지 (처음부터 끝까지) ──────────


class MixedConverter:
    """직원마다 다른 결과를 낸다. 오류 메시지에 일부러 이름·주민번호·경로를 넣는다."""

    def prepare(self, workbook_path: Path, sheet_names) -> None:
        pass

    def convert(self, workbook_path: Path, sheet_name: str, output_path: Path) -> None:
        if sheet_name == FAKE_EMPLOYEES[1]:
            raise ConversionError(f"{sheet_name} 0000002 {workbook_path}")
        if sheet_name == FAKE_EMPLOYEES[2]:
            raise RuntimeError(f"{sheet_name} {output_path}")
        write_blank_pdf(output_path)

    def close(self) -> None:
        pass


def test_full_run_log_has_no_personal_data(fresh_log, tmp_path):
    folder = tmp_path / "김철수의 문서"
    folder.mkdir()
    payroll = encrypt_workbook(
        create_payroll_workbook(folder / "2026년 10월 급여대장 원본.xlsx"),
        folder / "2026년 10월 급여대장.xlsx",
    )
    roster = create_roster_workbook(folder / "명부.xlsx", fake_roster_rows())
    output_dir = folder / "10월 급여명세서"

    preview = build_preview(payroll, roster, workbook_password=FAKE_FILE_PASSWORD)
    report = run_generation(preview, preview.roster_match.matched, 10, output_dir, MixedConverter)
    # 같은 이름 파일이 있는 경우도 기록에 남는다.
    generate_payslips(payroll, preview.roster_match.matched[:1], 10, output_dir, MixedConverter())

    text = fresh_log.text()
    assert len(report.succeeded) == 1 and len(report.failed) == 2
    assert "직원 1/3 성공" in text
    assert "직원 2/3 변환 실패: ConversionError" in text
    assert "직원 3/3 알 수 없는 오류: RuntimeError" in text
    assert "같은 이름의 파일이 이미 있음" in text
    for name in FAKE_EMPLOYEES:
        assert name not in text
    for number in ("0000001", "0000002", "0000003", "000000-"):
        assert number not in text
    for secret in (FAKE_FILE_PASSWORD, str(tmp_path), "2026년 10월", "명부.xlsx", "급여명세서("):
        assert secret not in text
    for employee in preview.roster_match.matched:
        assert employee.password not in text

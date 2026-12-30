"""미리보기(preview) 생성 → 일괄 변환·암호화 → 결과(report) 반환까지의 흐름을 묶는다.

화면은 build_preview로 문제를 먼저 보여 주고, 담당자가 확인한 뒤 generate_payslips를 부른다.
"""

import os
import tempfile
import time
import unicodedata
from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from payslip import config
from payslip.converters.base import ConversionError, PdfConverter
from payslip.core import diagnostics
from payslip.core.encrypt import EncryptionCheckError, encrypt_pdf, verify_encrypted_pdf
from payslip.core.naming import make_payslip_filename
from payslip.core.period import guess_pay_period, guess_pay_year
from payslip.core.roster import (
    MatchedEmployee,
    RosterMatch,
    check_names_inside_sheets,
    load_roster,
    match_employees,
    read_sheet_employee_ids,
    sheets_needing_employee_id,
)
from payslip.core.workbook import (
    SheetSelection,
    classify_sheets,
    decrypted_copy,
    load_sheet_names,
)


@dataclass(frozen=True)
class Preview:
    """생성 전에 화면에 보여 줄 정보."""

    workbook_path: Path
    sheets: SheetSelection
    roster_match: RosterMatch
    pay_period: int | None  # 파일명에서 추정한 귀속월. 못 찾으면 None
    workbook_password: str | None = field(default=None, repr=False)  # 급여대장 파일 암호
    pay_year: int | None = None  # 파일명에서 추정한 귀속연도. 못 찾으면 None


@dataclass(frozen=True)
class Failure:
    """PDF를 만들지 못한 직원 시트와 그 이유(담당자가 읽을 문장)."""

    sheet_name: str
    reason: str
    stopped: bool = False  # 담당자가 멈춰서 아예 만들지 않은 직원이면 True


@dataclass(frozen=True)
class Report:
    """일괄 생성 결과. succeeded_sheet_names는 succeeded와 같은 순서의 시트 이름이다."""

    succeeded: tuple[Path, ...]
    failed: tuple[Failure, ...]
    succeeded_sheet_names: tuple[str, ...] = ()
    stopped: bool = False  # 담당자가 중간에 멈췄으면 True
    kept_count: int = 0  # 이미 PDF가 있어 담당자가 그대로 두고 건너뛴 직원 수


def build_preview(
    workbook_path: Path,
    roster_path: Path,
    roster_sheet: str | None = None,
    workbook_password: str | None = None,
    roster_password: str | None = None,
) -> Preview:
    """급여대장과 명부를 읽어 미리보기 정보를 만든다. 파일은 아무것도 만들지 않는다.

    명부가 급여대장 안의 시트라면 roster_path에 급여대장 경로를, roster_sheet에 시트 이름을 준다.
    이때 명부 시트는 직원 시트에서 자동으로 제외한다.
    시트 안의 성명이 명부의 다른 직원이면 그 시트는 만들지 않게 뺀다.
    명부에 같은 이름이 여러 명인 시트만 시트 안의 사번을 읽어 명부의 누구인지 찾는다.
    암호가 걸린 파일은 workbook_password·roster_password로 연다. 명부가 급여대장 안에 있으면
    roster_password를 주지 않아도 급여대장 암호를 쓴다.
    """
    excluded = set(config.EXCLUDED_SHEET_NAMES)
    is_roster_inside = roster_path.resolve() == workbook_path.resolve()
    if roster_sheet and is_roster_inside:
        excluded.add(roster_sheet)
    if is_roster_inside and roster_password is None:
        roster_password = workbook_password

    sheets = classify_sheets(load_sheet_names(workbook_path, workbook_password), excluded)
    entries = load_roster(roster_path, roster_sheet, roster_password)
    duplicate_sheets = sheets_needing_employee_id(sheets.employee_sheets, entries)
    sheet_employee_ids = (
        read_sheet_employee_ids(workbook_path, duplicate_sheets, workbook_password)
        if duplicate_sheets
        else {}
    )
    roster_match = match_employees(sheets.employee_sheets, entries, sheet_employee_ids)
    if roster_match.matched:
        roster_match = check_names_inside_sheets(
            roster_match, workbook_path, entries, workbook_password
        )
    preview = Preview(
        workbook_path=workbook_path,
        sheets=sheets,
        roster_match=roster_match,
        pay_period=guess_pay_period(workbook_path.name),
        workbook_password=workbook_password,
        pay_year=guess_pay_year(workbook_path.name),
    )
    _note_preview(preview, len(entries), is_roster_inside, len(duplicate_sheets))
    return preview


def _note_preview(
    preview: Preview, roster_count: int, is_roster_inside: bool, id_lookup_count: int
) -> None:
    """미리보기 결과를 개수로만 기록한다. (시트 이름·직원 이름은 남기지 않는다)"""
    match = preview.roster_match
    diagnostics.note(
        "미리보기: "
        f"직원 시트 {len(preview.sheets.employee_sheets)}개, "
        f"제외 시트 {len(preview.sheets.excluded_sheets)}개, "
        f"명부 {roster_count}명({'급여대장 안' if is_roster_inside else '별도 파일'}), "
        f"급여대장 암호 {'있음' if preview.workbook_password else '없음'}, "
        f"귀속월 {'찾음' if preview.pay_period else '못 찾음'}, "
        f"귀속연도 {'찾음' if preview.pay_year else '못 찾음'}"
    )
    diagnostics.note(
        "짝 맞춤: "
        f"맞음 {len(match.matched)}, 명부에 없음 {len(match.missing)}, "
        f"동명이인 {len(match.duplicated)}, 주민번호 형식 오류 {len(match.invalid)}, "
        f"한 사람에 여러 시트 {len(match.shared)}, 사번 읽은 시트 {id_lookup_count}, "
        f"시트 안 이름이 다름 {len(match.mismatched)}, 이름 확인 못 함 {len(match.unverified)}, "
        f"명부에만 있음 {len(match.without_sheet)}"
    )


# 진행 알림: (지금까지 끝낸 수, 전체 수, 지금 처리할 시트 이름. 모두 끝나면 None)
ProgressCallback = Callable[[int, int, str | None], None]
# 멈춤 확인: True를 돌려주면 다음 직원부터 만들지 않는다.
StopCheck = Callable[[], bool]
STOPPED_REASON = "멈춰서 만들지 않았습니다."
OLD_FILE_KEPT_NOTE = " (기존 파일은 그대로 두었습니다)"


class ExistingFileError(Exception):
    """기존 PDF를 새 PDF로 바꾸지 못했을 때 발생한다. (다른 프로그램이 열어 둔 경우 등)"""


def find_existing_payslips(
    employees: Sequence[MatchedEmployee], pay_period: int, output_dir: Path
) -> tuple[str, ...]:
    """결과 폴더에 이미 PDF가 있는 직원의 시트 이름. 만들기 전에 담당자에게 물을 때 쓴다."""
    existing: list[str] = []
    for employee in employees:
        try:
            destination = output_dir / _make_destination_name(pay_period, employee)
        except ValueError:  # 파일명을 만들 수 없는 직원은 생성할 때 실패 목록에 올린다
            continue
        if destination.is_file():
            existing.append(employee.sheet_name)
    return tuple(existing)


def generate_payslips(
    workbook_path: Path,
    employees: Sequence[MatchedEmployee],
    pay_period: int,
    output_dir: Path,
    converter: PdfConverter,
    on_progress: ProgressCallback | None = None,
    should_stop: StopCheck | None = None,
    replace_sheets: Collection[str] = (),
) -> Report:
    """직원마다 시트 → PDF 변환 → 암호화를 하고 결과를 모아 돌려준다.

    한 명이 실패해도 나머지는 계속 만든다. 암호화 전 PDF는 임시 폴더에만 두고 바로 지운다.
    만든 PDF는 다시 열어 암호를 확인하고, 확인에 실패하면 그 PDF를 지우고 실패로 올린다.
    on_progress를 주면 직원마다 처리 직전에, 그리고 모두 끝난 뒤에 한 번 더 부른다.
    should_stop을 주면 직원마다 처리 직전에 묻는다. True면 지금까지 만든 것은 두고,
    남은 직원은 만들지 않은 채 stopped=True인 실패로 올린다. (만드는 중인 직원은 끝까지 만든다)
    같은 이름의 PDF가 이미 있으면 덮어쓰지 않고 실패로 올린다. 담당자가 새로 만들겠다고 확인한
    직원의 시트 이름만 replace_sheets로 준다. 이때도 새 PDF의 암호 확인까지 끝난 뒤에 기존 PDF와
    바꾸므로, 실패하거나 멈추면 기존 PDF가 그대로 남는다.
    """
    total = len(employees)
    diagnostics.note(f"생성 시작: 직원 {total}명")
    batch_started = time.monotonic()
    output_dir.mkdir(parents=True, exist_ok=True)
    succeeded: list[Path] = []
    succeeded_sheet_names: list[str] = []
    failed: list[Failure] = []
    stopped = False
    created_names: set[str] = set()  # 이번에 만든 파일은 새로 만들기를 골랐어도 바꾸지 않는다

    converter.prepare(workbook_path, [employee.sheet_name for employee in employees])
    with tempfile.TemporaryDirectory(prefix=config.TEMP_PREFIX) as temp_dir:
        for index, employee in enumerate(employees):
            if should_stop is not None and should_stop():
                stopped = True
                diagnostics.note(f"멈춤: {index}/{total}명까지 처리, 남은 {total - index}명")
                failed += [
                    Failure(remaining.sheet_name, STOPPED_REASON, stopped=True)
                    for remaining in employees[index:]
                ]
                break
            if on_progress:
                on_progress(index, total, employee.sheet_name)
            plain_pdf = Path(temp_dir) / f"{index}.pdf"
            started = time.monotonic()
            step = f"직원 {index + 1}/{total}"
            old_file_note = ""
            try:
                destination = output_dir / _make_destination_name(pay_period, employee)
                is_replacing = False
                if destination.exists():
                    is_replacing = (
                        employee.sheet_name in replace_sheets
                        and _comparable_name(destination) not in created_names
                    )
                    if not is_replacing:
                        raise FileExistsError
                    old_file_note = OLD_FILE_KEPT_NOTE
                converter.convert(workbook_path, employee.sheet_name, plain_pdf)
                if is_replacing:
                    _replace_payslip(plain_pdf, destination, employee.password)
                else:
                    _write_payslip(plain_pdf, destination, employee.password)
            except EncryptionCheckError as error:
                diagnostics.note_error(f"{step} 암호 확인 실패", error)
                failed.append(
                    Failure(
                        employee.sheet_name,
                        f"암호 확인에 실패해 만든 PDF를 지웠습니다: {error}{old_file_note}",
                    )
                )
            except ExistingFileError as error:
                diagnostics.note_error(f"{step} 기존 파일 바꾸기 실패", error)
                failed.append(Failure(employee.sheet_name, f"{error}{old_file_note}"))
            except FileExistsError:
                diagnostics.note(f"{step} 실패: 같은 이름의 파일이 이미 있음")
                failed.append(
                    Failure(
                        employee.sheet_name, f"같은 이름의 파일이 이미 있습니다: {destination.name}"
                    )
                )
            except ConversionError as error:
                diagnostics.note_error(f"{step} 변환 실패", error)
                failed.append(
                    Failure(employee.sheet_name, f"PDF 변환에 실패했습니다: {error}{old_file_note}")
                )
            except ValueError as error:
                diagnostics.note_error(f"{step} 실패", error)
                failed.append(Failure(employee.sheet_name, f"{error}{old_file_note}"))
            except Exception as error:  # 한 명의 실패가 전체를 멈추지 않게 한다
                diagnostics.note_error(f"{step} 알 수 없는 오류", error)
                failed.append(
                    Failure(
                        employee.sheet_name,
                        f"처리 중 알 수 없는 오류가 발생했습니다({type(error).__name__})."
                        f"{old_file_note}",
                    )
                )
            else:
                diagnostics.note(f"{step} 성공 ({time.monotonic() - started:.1f}초)")
                created_names.add(_comparable_name(destination))
                succeeded.append(destination)
                succeeded_sheet_names.append(employee.sheet_name)
            finally:
                plain_pdf.unlink(missing_ok=True)

    diagnostics.note(
        f"생성 끝: 성공 {len(succeeded)}, 실패 {len(failed)}, "
        f"걸린 시간 {time.monotonic() - batch_started:.1f}초"
    )
    if on_progress and not stopped:
        on_progress(total, total, None)
    return Report(tuple(succeeded), tuple(failed), tuple(succeeded_sheet_names), stopped)


def run_generation(
    preview: Preview,
    employees: Sequence[MatchedEmployee],
    pay_period: int,
    output_dir: Path,
    converter_factory: Callable[[], PdfConverter],
    on_progress: ProgressCallback | None = None,
    should_stop: StopCheck | None = None,
    replace_sheets: Collection[str] = (),
) -> Report:
    """변환기를 만들어 generate_payslips를 돌리고, 변환기를 닫는다.

    암호가 걸린 급여대장은 임시 폴더에 푼 사본으로 변환한다.
    변환기를 먼저 닫아 사본을 놓게 한 뒤 사본을 지운다. (Windows는 열린 파일을 지울 수 없다)
    Excel 조작은 Excel을 띄운 스레드에서만 할 수 있으므로, 이 함수는 한 스레드 안에서 부른다.
    """
    with decrypted_copy(preview.workbook_path, preview.workbook_password) as source:
        converter = converter_factory()
        diagnostics.note(f"변환기: {type(converter).__name__}")
        try:
            return generate_payslips(
                source,
                employees,
                pay_period,
                output_dir,
                converter,
                on_progress,
                should_stop,
                replace_sheets,
            )
        finally:
            converter.close()


def _write_payslip(plain_pdf: Path, destination: Path, password: str) -> None:
    """암호를 걸어 destination에 쓰고 다시 열어 확인한다. 이미 있는 파일은 덮어쓰지 않는다."""
    encrypt_pdf(plain_pdf, destination, password)
    try:
        verify_encrypted_pdf(plain_pdf, destination, password)
    except EncryptionCheckError:
        destination.unlink(missing_ok=True)  # 암호를 믿을 수 없는 PDF는 남기지 않는다
        raise


def _replace_payslip(plain_pdf: Path, destination: Path, password: str) -> None:
    """새 PDF를 같은 폴더의 임시 폴더에 다 만들고 확인한 뒤 기존 destination과 바꾼다.

    임시 폴더에도 암호를 건 PDF만 둔다. 바꾸기 전에 실패하면 기존 PDF가 그대로 남는다.
    """
    with tempfile.TemporaryDirectory(
        dir=destination.parent, prefix=f".{config.TEMP_PREFIX}", ignore_cleanup_errors=True
    ) as temp_dir:
        new_pdf = Path(temp_dir) / destination.name
        _write_payslip(plain_pdf, new_pdf, password)
        try:
            os.replace(new_pdf, destination)
        except OSError as error:
            raise ExistingFileError(
                "기존 PDF를 새 PDF로 바꾸지 못했습니다. "
                "그 PDF가 열려 있으면 닫고 다시 만들어 주세요."
            ) from error


def _comparable_name(path: Path) -> str:
    """대소문자·한글 조합 방식만 다른 이름을 같은 파일로 보는 운영체제에 맞춘 비교용 이름."""
    return unicodedata.normalize("NFC", path.name).casefold()


def _make_destination_name(pay_period: int, employee: MatchedEmployee) -> str:
    """결과 PDF 파일명. 동명이인은 명부 이름에 구분값을 붙이고, 아니면 시트 이름을 쓴다."""
    if employee.needs_phone_suffix:
        raise ValueError(
            "동명이인이라 휴대폰번호 뒤 4자리가 필요합니다. 미리보기에서 입력해 주세요."
        )
    if employee.name_suffix:
        return make_payslip_filename(pay_period, employee.name, employee.name_suffix)
    return make_payslip_filename(pay_period, employee.sheet_name)

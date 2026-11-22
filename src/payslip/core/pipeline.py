"""미리보기(preview) 생성 → 일괄 변환·암호화 → 결과(report) 반환까지의 흐름을 묶는다.

화면은 build_preview로 문제를 먼저 보여 주고, 담당자가 확인한 뒤 generate_payslips를 부른다.
"""

import tempfile
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from payslip import config
from payslip.converters.base import ConversionError, PdfConverter
from payslip.core.encrypt import encrypt_pdf
from payslip.core.naming import make_payslip_filename
from payslip.core.period import guess_pay_period
from payslip.core.roster import (
    MatchedEmployee,
    RosterMatch,
    load_roster,
    match_employees,
    read_sheet_employee_ids,
    sheets_needing_employee_id,
)
from payslip.core.workbook import SheetSelection, classify_sheets, load_sheet_names


@dataclass(frozen=True)
class Preview:
    """생성 전에 화면에 보여 줄 정보."""

    workbook_path: Path
    sheets: SheetSelection
    roster_match: RosterMatch
    pay_period: int | None  # 파일명에서 추정한 귀속월. 못 찾으면 None


@dataclass(frozen=True)
class Failure:
    """PDF를 만들지 못한 직원 시트와 그 이유(담당자가 읽을 문장)."""

    sheet_name: str
    reason: str


@dataclass(frozen=True)
class Report:
    """일괄 생성 결과."""

    succeeded: tuple[Path, ...]
    failed: tuple[Failure, ...]


def build_preview(
    workbook_path: Path, roster_path: Path, roster_sheet: str | None = None
) -> Preview:
    """급여대장과 명부를 읽어 미리보기 정보를 만든다. 파일은 아무것도 만들지 않는다.

    명부가 급여대장 안의 시트라면 roster_path에 급여대장 경로를, roster_sheet에 시트 이름을 준다.
    이때 명부 시트는 직원 시트에서 자동으로 제외한다.
    명부에 같은 이름이 여러 명인 시트만 시트 안의 사번을 읽어 명부의 누구인지 찾는다.
    """
    excluded = set(config.EXCLUDED_SHEET_NAMES)
    if roster_sheet and roster_path.resolve() == workbook_path.resolve():
        excluded.add(roster_sheet)

    sheets = classify_sheets(load_sheet_names(workbook_path), excluded)
    entries = load_roster(roster_path, roster_sheet)
    duplicate_sheets = sheets_needing_employee_id(sheets.employee_sheets, entries)
    sheet_employee_ids = (
        read_sheet_employee_ids(workbook_path, duplicate_sheets) if duplicate_sheets else {}
    )
    return Preview(
        workbook_path=workbook_path,
        sheets=sheets,
        roster_match=match_employees(sheets.employee_sheets, entries, sheet_employee_ids),
        pay_period=guess_pay_period(workbook_path.name),
    )


# 진행 알림: (지금까지 끝낸 수, 전체 수, 지금 처리할 시트 이름. 모두 끝나면 None)
ProgressCallback = Callable[[int, int, str | None], None]


def generate_payslips(
    workbook_path: Path,
    employees: Sequence[MatchedEmployee],
    pay_period: int,
    output_dir: Path,
    converter: PdfConverter,
    on_progress: ProgressCallback | None = None,
) -> Report:
    """직원마다 시트 → PDF 변환 → 암호화를 하고 결과를 모아 돌려준다.

    한 명이 실패해도 나머지는 계속 만든다. 암호화 전 PDF는 임시 폴더에만 두고 바로 지운다.
    on_progress를 주면 직원마다 처리 직전에, 그리고 모두 끝난 뒤에 한 번 더 부른다.
    """
    total = len(employees)
    output_dir.mkdir(parents=True, exist_ok=True)
    succeeded: list[Path] = []
    failed: list[Failure] = []

    with tempfile.TemporaryDirectory(prefix="payslip-") as temp_dir:
        for index, employee in enumerate(employees):
            if on_progress:
                on_progress(index, total, employee.sheet_name)
            plain_pdf = Path(temp_dir) / f"{index}.pdf"
            try:
                destination = output_dir / _make_destination_name(pay_period, employee)
                if destination.exists():
                    raise FileExistsError
                converter.convert(workbook_path, employee.sheet_name, plain_pdf)
                encrypt_pdf(plain_pdf, destination, employee.password)
            except FileExistsError:
                failed.append(
                    Failure(
                        employee.sheet_name, f"같은 이름의 파일이 이미 있습니다: {destination.name}"
                    )
                )
            except ConversionError as error:
                failed.append(Failure(employee.sheet_name, f"PDF 변환에 실패했습니다: {error}"))
            except ValueError as error:
                failed.append(Failure(employee.sheet_name, str(error)))
            except Exception as error:  # 한 명의 실패가 전체를 멈추지 않게 한다
                failed.append(
                    Failure(
                        employee.sheet_name,
                        f"처리 중 알 수 없는 오류가 발생했습니다({type(error).__name__}).",
                    )
                )
            else:
                succeeded.append(destination)
            finally:
                plain_pdf.unlink(missing_ok=True)

    if on_progress:
        on_progress(total, total, None)
    return Report(tuple(succeeded), tuple(failed))


def _make_destination_name(pay_period: int, employee: MatchedEmployee) -> str:
    """결과 PDF 파일명. 동명이인은 명부 이름에 구분값을 붙이고, 아니면 시트 이름을 쓴다."""
    if employee.needs_phone_suffix:
        raise ValueError(
            "동명이인이라 휴대폰번호 뒤 4자리가 필요합니다. 미리보기에서 입력해 주세요."
        )
    if employee.name_suffix:
        return make_payslip_filename(pay_period, employee.name, employee.name_suffix)
    return make_payslip_filename(pay_period, employee.sheet_name)

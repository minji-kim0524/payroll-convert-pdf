"""② 급여대장에서 시트 이름 목록을 읽고, 직원 시트와 비직원 시트(요약·합계 등)를 구분한다."""

from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from zipfile import BadZipFile

from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException
from openpyxl.workbook.workbook import Workbook

from payslip import config


class WorkbookOpenError(Exception):
    """엑셀 파일을 열 수 없을 때 발생한다."""


@dataclass(frozen=True)
class SheetSelection:
    """시트 분류 결과. 순서는 급여대장의 탭 순서를 따른다."""

    employee_sheets: tuple[str, ...]
    excluded_sheets: tuple[str, ...]


@contextmanager
def open_workbook(path: Path) -> Iterator[Workbook]:
    """엑셀 파일을 읽기 전용으로 열고, 다 쓰면 닫는다.

    수식 셀은 계산된 값으로 읽는다(data_only).
    """
    try:
        workbook = load_workbook(path, read_only=True, data_only=True)
    except FileNotFoundError as error:
        raise WorkbookOpenError(f"파일을 찾을 수 없습니다: {path.name}") from error
    except (InvalidFileException, BadZipFile, KeyError, OSError) as error:
        raise WorkbookOpenError(
            f"엑셀 파일을 열 수 없습니다: {path.name} "
            "(.xlsx 형식인지, 암호가 걸려 있지 않은지 확인해 주세요)"
        ) from error
    try:
        yield workbook
    finally:
        workbook.close()


def load_sheet_names(workbook_path: Path) -> list[str]:
    """급여대장의 시트 이름을 탭 순서대로 돌려준다."""
    with open_workbook(workbook_path) as workbook:
        return list(workbook.sheetnames)


def is_employee_sheet(
    sheet_name: str, excluded_names: Iterable[str] = config.EXCLUDED_SHEET_NAMES
) -> bool:
    """제외 목록에 없는 시트를 직원 시트로 본다. 앞뒤 공백은 무시한다."""
    return sheet_name.strip() not in {name.strip() for name in excluded_names}


def classify_sheets(
    sheet_names: Iterable[str], excluded_names: Iterable[str] = config.EXCLUDED_SHEET_NAMES
) -> SheetSelection:
    """시트 이름을 직원 시트와 제외 시트로 나눈다."""
    excluded_set = frozenset(excluded_names)
    employee_sheets: list[str] = []
    excluded_sheets: list[str] = []
    for name in sheet_names:
        target = employee_sheets if is_employee_sheet(name, excluded_set) else excluded_sheets
        target.append(name)
    return SheetSelection(tuple(employee_sheets), tuple(excluded_sheets))


def guess_roster_sheet(sheet_names: Iterable[str]) -> str | None:
    """이름에 '명부'·'명단'이 들어간 첫 시트를 명부 시트로 추정한다. 없으면 None."""
    for name in sheet_names:
        if any(keyword in name for keyword in config.ROSTER_SHEET_KEYWORDS):
            return name
    return None

"""② 급여대장에서 시트 이름 목록을 읽고, 직원 시트와 비직원 시트(요약·합계 등)를 구분한다.

암호가 걸린 엑셀 파일은 file_password를 받아 메모리에서 풀어 읽는다.
PDF 변환처럼 파일 경로가 필요한 곳에는 decrypted_copy로 임시 폴더에 푼 사본을 쓰고 바로 지운다.
파일 암호는 repr·로그·오류 메시지에 넣지 않는다.
"""

import io
import tempfile
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, BinaryIO
from zipfile import BadZipFile

from payslip import config

if TYPE_CHECKING:
    from openpyxl.workbook.workbook import Workbook


class WorkbookOpenError(Exception):
    """엑셀 파일을 열 수 없을 때 발생한다."""


class WorkbookPasswordRequiredError(WorkbookOpenError):
    """암호가 걸린 엑셀 파일을 암호 없이 열려고 할 때 발생한다."""


class WorkbookPasswordError(WorkbookOpenError):
    """엑셀 파일의 암호가 맞지 않을 때 발생한다."""


@dataclass(frozen=True)
class SheetSelection:
    """시트 분류 결과. 순서는 급여대장의 탭 순서를 따른다."""

    employee_sheets: tuple[str, ...]
    excluded_sheets: tuple[str, ...]


@contextmanager
def open_workbook(path: Path, file_password: str | None = None) -> "Iterator[Workbook]":
    """엑셀 파일을 읽기 전용으로 열고, 다 쓰면 닫는다.

    수식 셀은 계산된 값으로 읽는다(data_only).
    암호가 걸린 파일은 file_password로 메모리에서 풀어 연다. 푼 내용은 디스크에 쓰지 않는다.
    """
    # 창을 먼저 띄우려고 쓸 때 불러온다 (core/warmup.py)
    from openpyxl import load_workbook
    from openpyxl.utils.exceptions import InvalidFileException

    source: Path | BinaryIO = path
    if is_encrypted_workbook(path):
        decrypted = io.BytesIO()
        _decrypt(path, file_password, decrypted)
        decrypted.seek(0)
        source = decrypted
    try:
        workbook = load_workbook(source, read_only=True, data_only=True)
    except FileNotFoundError as error:
        raise WorkbookOpenError(f"파일을 찾을 수 없습니다: {path.name}") from error
    except (InvalidFileException, BadZipFile, KeyError, OSError) as error:
        raise WorkbookOpenError(
            f"엑셀 파일을 열 수 없습니다: {path.name} "
            "(.xlsx 형식인지, 파일이 손상되지 않았는지 확인해 주세요)"
        ) from error
    try:
        yield workbook
    finally:
        workbook.close()


def is_encrypted_workbook(path: Path) -> bool:
    """엑셀의 '암호로 보호'가 걸린 파일인지 확인한다. 엑셀 파일이 아니거나 없으면 False."""
    import msoffcrypto

    try:
        with path.open("rb") as file:
            return bool(msoffcrypto.OfficeFile(file).is_encrypted())
    except Exception:  # 파일이 없거나, msoffcrypto가 모르는 형식이면 여러 종류의 오류가 난다
        return False


@contextmanager
def decrypted_copy(path: Path, file_password: str | None) -> Iterator[Path]:
    """PDF 변환기에 넘길 경로를 준다. 암호가 걸린 파일이면 임시 폴더에 푼 사본을 만든다.

    암호가 없는 파일은 원본 경로를 그대로 준다. 푼 사본은 with 블록이 끝나면 폴더째 지운다.
    변환기가 사본을 붙잡고 있지 않도록, 변환기는 with 블록 안에서 닫아야 한다.
    """
    if not is_encrypted_workbook(path):
        yield path
        return
    with tempfile.TemporaryDirectory(prefix=config.TEMP_PREFIX) as temp_dir:
        copy_path = Path(temp_dir) / f"급여대장{path.suffix.lower()}"
        with copy_path.open("wb") as output:
            _decrypt(path, file_password, output)
        yield copy_path


def load_sheet_names(workbook_path: Path, file_password: str | None = None) -> list[str]:
    """급여대장의 시트 이름을 탭 순서대로 돌려준다."""
    with open_workbook(workbook_path, file_password) as workbook:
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


def _decrypt(path: Path, file_password: str | None, output: BinaryIO) -> None:
    import msoffcrypto
    from msoffcrypto.exceptions import DecryptionError, FileFormatError

    if not file_password:
        raise WorkbookPasswordRequiredError(f"암호가 걸린 파일입니다: {path.name}")
    try:
        with path.open("rb") as file:
            office_file = msoffcrypto.OfficeFile(file)
            office_file.load_key(password=file_password)
            office_file.decrypt(output)
    except DecryptionError as error:
        raise WorkbookPasswordError(f"파일 암호가 맞지 않습니다: {path.name}") from error
    except (OSError, FileFormatError) as error:
        raise WorkbookOpenError(f"암호가 걸린 파일을 풀지 못했습니다: {path.name}") from error

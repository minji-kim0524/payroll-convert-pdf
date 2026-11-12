"""주민번호 명부를 읽고 시트 이름(직원 이름)과 매칭한다. 동명이인·누락을 검출한다.

명부는 급여대장 안의 시트일 수도, 별도 파일일 수도 있다. 둘 다 load_roster로 읽는다.
주민번호·비밀번호는 repr·로그·오류 메시지에 나오지 않게 한다.
"""

import re
from collections import defaultdict
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from payslip import config
from payslip.core.workbook import open_workbook

_DIGITS_ONLY = re.compile(r"[0-9]+")


class RosterFormatError(Exception):
    """명부에서 시트나 헤더(이름·주민번호 칸)를 찾지 못했을 때 발생한다."""


@dataclass(frozen=True)
class RosterEntry:
    """명부의 직원 한 명. password는 주민번호 뒷자리 7자리, 형식이 틀리면 None."""

    name: str
    password: str | None = field(repr=False)


@dataclass(frozen=True)
class MatchedEmployee:
    """비밀번호까지 찾은 직원 시트."""

    sheet_name: str
    password: str = field(repr=False)


@dataclass(frozen=True)
class RosterMatch:
    """시트 이름과 명부의 매칭 결과. 각 목록은 급여대장의 탭 순서를 따른다."""

    matched: tuple[MatchedEmployee, ...]
    missing: tuple[str, ...]  # 명부에 이름이 없는 시트
    duplicated: tuple[str, ...]  # 명부에 같은 이름이 2명 이상인 시트 (동명이인)
    invalid: tuple[str, ...]  # 명부에 있으나 주민번호 형식이 잘못된 시트

    @property
    def has_problems(self) -> bool:
        return bool(self.missing or self.duplicated or self.invalid)


def load_roster(roster_path: Path, sheet_name: str | None = None) -> list[RosterEntry]:
    """명부를 읽는다. sheet_name을 주지 않으면 첫 번째 시트를 읽는다.

    헤더 줄은 위에서부터 config.ROSTER_HEADER_SEARCH_ROWS줄 안에서 찾는다.
    이름 칸이 빈 줄은 건너뛴다.
    """
    with open_workbook(roster_path) as workbook:
        if sheet_name is None:
            sheet = workbook.worksheets[0]
        elif sheet_name in workbook.sheetnames:
            sheet = workbook[sheet_name]
        else:
            raise RosterFormatError(f"명부 시트 '{sheet_name}'을(를) 찾지 못했습니다.")

        rows = sheet.iter_rows(values_only=True)
        name_column, id_column = _find_header(rows)
        entries: list[RosterEntry] = []
        for row in rows:
            name = _normalize_name(_cell(row, name_column))
            if name:
                entries.append(RosterEntry(name, extract_password(_cell(row, id_column))))
        return entries


def extract_password(resident_number: object) -> str | None:
    """주민번호에서 뒷자리 7자리를 꺼낸다. 형식이 틀리면 None.

    허용: '000000-0000001', '0000000000001', 뒷자리만 '0000001', 숫자형 셀.
    엑셀이 숫자로 저장해 앞자리 0이 빠진 12자리도 허용한다(뒷자리는 그대로이므로).
    """
    if resident_number is None or isinstance(resident_number, bool):
        return None
    if isinstance(resident_number, float):
        if not resident_number.is_integer():
            return None
        resident_number = int(resident_number)

    digits = str(resident_number).strip().replace("-", "").replace(" ", "")
    if not _DIGITS_ONLY.fullmatch(digits):
        return None
    if len(digits) in (12, 13):
        return digits[-7:]
    if len(digits) == 7:
        return digits
    return None


def match_employees(sheet_names: Iterable[str], entries: Iterable[RosterEntry]) -> RosterMatch:
    """시트 이름과 명부의 이름을 맞춰 본다. 이름 안팎의 공백은 무시한다.

    동명이인은 어느 쪽 주민번호인지 알 수 없으므로 자동으로 매칭하지 않고 duplicated로 보낸다.
    """
    entries_by_name: defaultdict[str, list[RosterEntry]] = defaultdict(list)
    for entry in entries:
        entries_by_name[_normalize_name(entry.name)].append(entry)

    matched: list[MatchedEmployee] = []
    missing: list[str] = []
    duplicated: list[str] = []
    invalid: list[str] = []
    for sheet_name in sheet_names:
        candidates = entries_by_name.get(_normalize_name(sheet_name), [])
        if not candidates:
            missing.append(sheet_name)
        elif len(candidates) > 1:
            duplicated.append(sheet_name)
        elif candidates[0].password is None:
            invalid.append(sheet_name)
        else:
            matched.append(MatchedEmployee(sheet_name, candidates[0].password))
    return RosterMatch(tuple(matched), tuple(missing), tuple(duplicated), tuple(invalid))


def _find_header(rows: Iterator[Sequence[object]]) -> tuple[int, int]:
    """헤더 줄을 찾아 (이름 칸 번호, 주민번호 칸 번호)를 돌려준다.

    rows에서 헤더 줄까지 읽어 소비하므로, 이후 rows는 데이터 줄부터 이어진다.
    """
    # range를 앞에 둬야 제한 줄 수를 넘었을 때 rows를 한 줄 더 소비하지 않는다.
    for _, row in zip(range(config.ROSTER_HEADER_SEARCH_ROWS), rows, strict=False):
        headers = [_normalize_header(cell) for cell in row]
        name_column = _index_of_any(headers, config.ROSTER_NAME_HEADERS)
        id_column = _index_of_any(headers, config.ROSTER_ID_HEADERS)
        if name_column is not None and id_column is not None:
            return name_column, id_column
    raise RosterFormatError(
        "명부에서 이름·주민번호 칸을 찾지 못했습니다. "
        "헤더에 '이름'과 '주민등록번호' 같은 제목이 있는지 확인해 주세요."
    )


def _index_of_any(headers: Sequence[str], candidates: frozenset[str]) -> int | None:
    for index, header in enumerate(headers):
        if header in candidates:
            return index
    return None


def _cell(row: Sequence[object], column: int) -> object:
    return row[column] if column < len(row) else None


def _normalize_header(value: object) -> str:
    return "".join(str(value).split()) if value is not None else ""


def _normalize_name(value: object) -> str:
    return "".join(str(value).split()) if value is not None else ""

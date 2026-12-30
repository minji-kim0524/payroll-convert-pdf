"""주민번호 명부를 읽고 시트 이름(직원 이름)과 매칭한다. 동명이인·누락을 검출한다.

명부는 급여대장 안의 시트일 수도, 별도 파일일 수도 있다. 둘 다 load_roster로 읽는다.
주민번호·비밀번호·생년월일은 repr·로그·오류 메시지에 나오지 않게 한다.

동명이인은 이렇게 처리한다.
1. 시트 안에 적힌 사번으로 명부의 누구인지 찾는다.
2. 파일명에 생년월일을 붙여 구분한다. 예: 김민지_980101
3. 생년월일까지 같으면 담당자가 입력한 휴대폰번호 뒤 4자리를 붙인다. 예: 김민지_1234
"""

import dataclasses
import re
import unicodedata
from collections import Counter, defaultdict
from collections.abc import Collection, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from payslip import config
from payslip.core.workbook import open_workbook

_DIGITS_ONLY = re.compile(r"[0-9]+")
# 엑셀이 같은 이름의 시트를 허용하지 않아 붙이는 번호. 예: '김민지(2)', '김민지_2'
_SHEET_COPY_NUMBER = re.compile(r"^(.+?)(?:\(\d+\)|_\d+)$")
_RESIDENT_NUMBER_LENGTH = 13
_BACK_LENGTH = 7  # 주민번호 뒷자리
# 엑셀이 숫자로 저장하면 앞의 0이 사라진다. 2001~2009년생은 12자리, 2000년생은 10~11자리가 된다.
_LOST_ZERO_LENGTHS = (10, 11, 12)
_BORN_IN_2000S = ("3", "4", "7", "8")  # 2000년대생의 뒷자리 첫 숫자 (7·8은 외국인)
_PHONE_SUFFIX_LENGTH = 4
_PHONE_NUMBER_LENGTHS = (_PHONE_SUFFIX_LENGTH, 10, 11)


class RosterFormatError(Exception):
    """명부에서 시트나 헤더(이름·주민번호 칸)를 찾지 못했을 때 발생한다."""


@dataclass(frozen=True)
class RosterEntry:
    """명부의 직원 한 명.

    password는 주민번호 뒷자리 7자리, birth_date는 앞자리 6자리(YYMMDD). 형식이 틀리면 None.
    employee_id는 명부에 사번 칸이 있을 때만 채운다.
    """

    name: str
    password: str | None = field(repr=False)
    birth_date: str | None = field(default=None, repr=False)
    employee_id: str | None = None


@dataclass(frozen=True)
class MatchedEmployee:
    """비밀번호까지 찾은 직원 시트.

    동명이인이면 name_suffix(생년월일 또는 휴대폰번호 뒤 4자리)를 파일명에 붙여 구분한다.
    생년월일로 구분할 수 없으면 needs_phone_suffix가 True이고, 담당자가 휴대폰번호를 입력해
    with_phone_suffix로 채운다.
    """

    sheet_name: str
    password: str = field(repr=False)
    name: str = ""  # 명부의 이름. 동명이인일 때만 채워 파일명에 쓴다
    name_suffix: str | None = None
    needs_phone_suffix: bool = False
    employee_id: str | None = None

    @property
    def is_duplicate_name(self) -> bool:
        return self.name_suffix is not None or self.needs_phone_suffix


@dataclass(frozen=True)
class RosterMatch:
    """시트 이름과 명부의 매칭 결과. 각 목록은 급여대장의 탭 순서를 따른다."""

    matched: tuple[MatchedEmployee, ...]
    missing: tuple[str, ...]  # 명부에 이름이 없는 시트
    duplicated: tuple[str, ...]  # 명부에 같은 이름이 2명 이상인 시트 (동명이인)
    invalid: tuple[str, ...]  # 명부에 있으나 주민번호 형식이 잘못된 시트
    shared: tuple[str, ...] = ()  # 명부의 같은 사람에게 둘 이상 짝지어진 시트
    # (시트 이름, 시트 안에 적힌 이름). 시트 안의 성명이 명부의 다른 직원인 시트
    mismatched: tuple[tuple[str, str], ...] = ()
    unverified: tuple[str, ...] = ()  # matched 중 시트 안에서 그 직원의 이름을 찾지 못한 시트
    # 명부에 있으나 시트가 없는 직원 (이름, 동명이인이면 사번). 퇴사자일 수 있어 알리기만 한다
    without_sheet: tuple[tuple[str, str | None], ...] = ()

    @property
    def problem_count(self) -> int:
        """PDF를 만들 수 없어 담당자가 확인해야 하는 시트 수."""
        problems = (self.missing, self.duplicated, self.invalid, self.shared, self.mismatched)
        return sum(len(sheets) for sheets in problems)

    @property
    def has_problems(self) -> bool:
        return self.problem_count > 0


def load_roster(
    roster_path: Path, sheet_name: str | None = None, file_password: str | None = None
) -> list[RosterEntry]:
    """명부를 읽는다. sheet_name을 주지 않으면 첫 번째 시트를 읽는다.

    암호가 걸린 명부는 file_password로 연다.
    헤더 줄은 위에서부터 config.ROSTER_HEADER_SEARCH_ROWS줄 안에서 찾는다.
    이름 칸이 빈 줄은 건너뛴다.
    """
    with open_workbook(roster_path, file_password) as workbook:
        if sheet_name is None:
            sheet = workbook.worksheets[0]
        elif sheet_name in workbook.sheetnames:
            sheet = workbook[sheet_name]
        else:
            raise RosterFormatError(f"명부 시트 '{sheet_name}'을(를) 찾지 못했습니다.")

        rows = sheet.iter_rows(values_only=True)
        name_column, id_column, employee_id_column = _find_header(rows)
        entries: list[RosterEntry] = []
        for row in rows:
            name = _without_spaces(_cell(row, name_column))
            if not name:
                continue
            resident_number = _cell(row, id_column)
            employee_id = (
                normalize_employee_id(_cell(row, employee_id_column))
                if employee_id_column is not None
                else None
            )
            entries.append(
                RosterEntry(
                    name,
                    extract_password(resident_number),
                    extract_birth_date(resident_number),
                    employee_id,
                )
            )
        return entries


def extract_password(resident_number: object) -> str | None:
    """주민번호에서 뒷자리 7자리를 꺼낸다. 형식이 틀리면 None.

    허용: '000000-0000001', '0000000000001', 뒷자리만 '0000001', 숫자형 셀.
    엑셀이 숫자로 저장해 앞의 0이 사라진 값도 허용한다. (_restore_leading_zeros)
    """
    digits = _resident_digits(resident_number)
    return digits[-_BACK_LENGTH:] if digits is not None else None


def extract_birth_date(resident_number: object) -> str | None:
    """주민번호 앞자리 6자리(YYMMDD)를 생년월일로 꺼낸다.

    뒷자리만 적힌 명부이거나, 날짜가 될 수 없는 값(예: '000000')이면 None.
    """
    digits = _resident_digits(resident_number)
    if digits is None or len(digits) != _RESIDENT_NUMBER_LENGTH:
        return None
    birth_date = digits[:-_BACK_LENGTH]
    return birth_date if _is_birth_date(birth_date) else None


def normalize_employee_id(value: object) -> str | None:
    """사번 셀 값을 비교할 수 있는 문자열로 바꾼다. 숫자형 셀(1023.0)은 '1023'이 된다."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return _without_spaces(value) or None


def extract_phone_suffix(phone_number: str) -> str | None:
    """담당자가 입력한 휴대폰번호에서 뒤 4자리를 꺼낸다. 형식이 틀리면 None.

    허용: '010-1234-5678', '01012345678', 뒤 4자리만 '5678'.
    """
    digits = phone_number.strip().replace("-", "").replace(" ", "")
    if not _DIGITS_ONLY.fullmatch(digits) or len(digits) not in _PHONE_NUMBER_LENGTHS:
        return None
    return digits[-_PHONE_SUFFIX_LENGTH:]


def with_phone_suffix(employee: MatchedEmployee, phone_number: str) -> MatchedEmployee:
    """휴대폰번호 뒤 4자리를 동명이인 구분값으로 넣은 새 MatchedEmployee를 돌려준다.

    입력값은 오류 메시지에 넣지 않는다.
    """
    suffix = extract_phone_suffix(phone_number)
    if suffix is None:
        raise ValueError("휴대폰번호를 확인해 주세요. 예: 010-1234-5678 또는 뒤 4자리 5678")
    return dataclasses.replace(employee, name_suffix=suffix, needs_phone_suffix=False)


def find_employees(employees: Sequence[MatchedEmployee], query: str) -> tuple[int, ...]:
    """이름에 query가 들어간 직원의 번호(employees에서의 위치). 빈 글자면 모두.

    시트 이름과 명부의 이름에서 찾는다. 공백과 영어 대소문자는 구분하지 않는다.
    """
    wanted = _searchable(query)
    return tuple(
        index
        for index, employee in enumerate(employees)
        if wanted in _searchable(employee.sheet_name) or wanted in _searchable(employee.name)
    )


def sheets_needing_employee_id(
    sheet_names: Iterable[str], entries: Iterable[RosterEntry]
) -> list[str]:
    """명부에 같은 이름이 2명 이상이라, 시트 안의 사번을 읽어야 하는 시트 이름."""
    entries_by_name = _group_by_name(entries)
    return [
        sheet_name
        for sheet_name in sheet_names
        if len(_candidates_for_sheet(sheet_name, entries_by_name)) > 1
    ]


def read_sheet_employee_ids(
    workbook_path: Path, sheet_names: Iterable[str], file_password: str | None = None
) -> dict[str, str]:
    """시트 안에 적힌 사번을 읽는다. 사번을 찾지 못한 시트는 결과에 넣지 않는다.

    '사번' 같은 제목 셀의 오른쪽 첫 값, 또는 '사번: 1023'처럼 한 셀에 함께 적힌 값을 읽는다.
    시트마다 위에서부터 config.SHEET_EMPLOYEE_ID_SEARCH_ROWS줄까지만 살펴본다.
    """
    employee_ids: dict[str, str] = {}
    with open_workbook(workbook_path, file_password) as workbook:
        for sheet_name in sheet_names:
            if sheet_name not in workbook.sheetnames:
                continue
            rows = workbook[sheet_name].iter_rows(
                max_row=config.SHEET_EMPLOYEE_ID_SEARCH_ROWS, values_only=True
            )
            employee_id = _find_employee_id_in_rows(rows)
            if employee_id is not None:
                employee_ids[sheet_name] = employee_id
    return employee_ids


def check_names_inside_sheets(
    match: RosterMatch,
    workbook_path: Path,
    entries: Iterable[RosterEntry],
    file_password: str | None = None,
) -> RosterMatch:
    """시트 안에 적힌 이름이 시트 이름의 직원과 맞는지 확인한 새 RosterMatch를 돌려준다.

    다른 직원의 시트를 복사해 탭 이름만 바꾸면, 그 직원의 급여가 다른 사람의 암호로 만들어진다.
    '성명' 같은 칸에 명부의 다른 직원 이름이 있으면 mismatched로 옮겨 만들지 않는다.
    성명 칸이 없는 등 어느 쪽인지 알 수 없으면 막지 않고 unverified에 올려 알리기만 한다.
    """
    roster_names = {_searchable(entry.name): entry.name for entry in entries}
    matched: list[MatchedEmployee] = []
    mismatched: list[tuple[str, str]] = []
    unverified: list[str] = []
    with open_workbook(workbook_path, file_password) as workbook:
        for employee in match.matched:
            rows = list(
                workbook[employee.sheet_name].iter_rows(
                    max_row=config.SHEET_EMPLOYEE_ID_SEARCH_ROWS, values_only=True
                )
            )
            own_name = _searchable(employee.name or employee.sheet_name)
            labeled = _names_at_name_labels(rows)
            if own_name not in labeled:
                # '김민지A'처럼 구분하는 글자를 붙인 이름은 다른 사람이라고 단정하지 않는다.
                others = [
                    roster_names[name]
                    for name in labeled
                    if name in roster_names
                    and not name.startswith(own_name)
                    and not own_name.startswith(name)
                ]
                if others:
                    mismatched.append((employee.sheet_name, others[0]))
                    continue
                if not any(_name_in_cell(cell) == own_name for row in rows for cell in row):
                    unverified.append(employee.sheet_name)
            matched.append(employee)
    return dataclasses.replace(
        match,
        matched=tuple(matched),
        mismatched=tuple(mismatched),
        unverified=tuple(unverified),
    )


def match_employees(
    sheet_names: Iterable[str],
    entries: Iterable[RosterEntry],
    sheet_employee_ids: Mapping[str, str] | None = None,
) -> RosterMatch:
    """시트 이름과 명부의 이름을 맞춰 본다. 이름 안팎의 공백은 무시한다.

    명부에 같은 이름이 여러 명이면 sheet_employee_ids(시트 이름 → 시트 안의 사번)로
    명부의 누구인지 찾는다. '김민지(2)'처럼 번호가 붙은 시트도 '김민지'로 본다.
    사번으로 한 명을 정하지 못하면 어느 쪽 주민번호인지 알 수 없으므로 duplicated로 보낸다.
    명부의 한 사람에게 시트가 둘 이상 짝지어지면(예: '김민지'와 '김 민지', 같은 사번이 적힌
    동명이인 시트) 어느 시트가 그 사람 것인지 알 수 없으므로 모두 shared로 보낸다.
    거꾸로 명부에는 있는데 짝지어진 시트가 없는 사람은 without_sheet에 올려 알린다.
    """
    entries_by_name = _group_by_name(entries)
    sheet_employee_ids = sheet_employee_ids or {}

    missing: list[str] = []
    duplicated: list[str] = []
    found_entries: list[tuple[str, RosterEntry, list[RosterEntry]]] = []
    for sheet_name in sheet_names:
        candidates = _candidates_for_sheet(sheet_name, entries_by_name)
        if not candidates:
            missing.append(sheet_name)
            continue
        if len(candidates) == 1:
            found_entries.append((sheet_name, candidates[0], candidates))
            continue
        found = _pick_by_employee_id(candidates, sheet_employee_ids.get(sheet_name))
        if found is None:
            duplicated.append(sheet_name)
        else:
            found_entries.append((sheet_name, found, candidates))

    # 명부의 같은 줄(같은 객체)에 짝지어진 시트 수. 내용이 같은 두 줄은 서로 다른 사람으로 본다.
    sheet_counts = Counter(id(entry) for _, entry, _ in found_entries)
    matched: list[MatchedEmployee] = []
    invalid: list[str] = []
    shared: list[str] = []
    for sheet_name, entry, candidates in found_entries:
        if sheet_counts[id(entry)] > 1:
            shared.append(sheet_name)
        elif entry.password is None:
            invalid.append(sheet_name)
        elif len(candidates) == 1:
            matched.append(MatchedEmployee(sheet_name, entry.password))
        else:
            matched.append(_matched_duplicate(sheet_name, entry, entry.password, candidates))
    return RosterMatch(
        tuple(matched),
        tuple(missing),
        tuple(duplicated),
        tuple(invalid),
        tuple(shared),
        without_sheet=_find_without_sheet(entries_by_name, set(sheet_counts), duplicated),
    )


def _find_without_sheet(
    entries_by_name: Mapping[str, list[RosterEntry]],
    found_ids: Collection[int],
    duplicated: Iterable[str],
) -> tuple[tuple[str, str | None], ...]:
    """명부에는 있는데 급여대장에 시트가 없는 직원 (이름, 동명이인이면 사번).

    found_ids는 시트와 짝지어진 명부 줄의 id다. 누구의 시트인지 정하지 못한 동명이인은 시트가
    없다고 말할 수 없으므로 뺀다. 명부 아래의 '합계' 같은 줄도 직원이 아니므로 뺀다.
    """
    undecided = {
        id(entry)
        for sheet_name in duplicated
        for entry in _candidates_for_sheet(sheet_name, entries_by_name)
    }
    return tuple(
        (entry.name, entry.employee_id if len(same_name) > 1 else None)
        for name, same_name in entries_by_name.items()
        if name not in config.EXCLUDED_SHEET_NAMES
        for entry in same_name
        if id(entry) not in found_ids and id(entry) not in undecided
    )


def _matched_duplicate(
    sheet_name: str,
    entry: RosterEntry,
    password: str,
    same_name_entries: Sequence[RosterEntry],
) -> MatchedEmployee:
    """동명이인의 구분값을 정한다. 생년월일이 그 사람만의 것이면 생년월일, 아니면 휴대폰번호."""
    same_birth = [other for other in same_name_entries if other.birth_date == entry.birth_date]
    if entry.birth_date is not None and len(same_birth) == 1:
        return MatchedEmployee(
            sheet_name,
            password,
            name=entry.name,
            name_suffix=entry.birth_date,
            employee_id=entry.employee_id,
        )
    return MatchedEmployee(
        sheet_name,
        password,
        name=entry.name,
        needs_phone_suffix=True,
        employee_id=entry.employee_id,
    )


def _pick_by_employee_id(
    candidates: Sequence[RosterEntry], sheet_employee_id: str | None
) -> RosterEntry | None:
    if sheet_employee_id is None:
        return None
    found = [entry for entry in candidates if entry.employee_id == sheet_employee_id]
    return found[0] if len(found) == 1 else None


def _group_by_name(entries: Iterable[RosterEntry]) -> dict[str, list[RosterEntry]]:
    entries_by_name: defaultdict[str, list[RosterEntry]] = defaultdict(list)
    for entry in entries:
        entries_by_name[_without_spaces(entry.name)].append(entry)
    return dict(entries_by_name)


def _candidates_for_sheet(
    sheet_name: str, entries_by_name: Mapping[str, list[RosterEntry]]
) -> list[RosterEntry]:
    """시트 이름에 해당하는 명부 사람들.

    번호가 붙은 시트('김민지(2)')는 명부에 그 이름의 동명이인이 있을 때만 '김민지'로 본다.
    동명이인이 아닌데 번호를 떼면 두 시트가 한 사람에게 짝지어질 수 있기 때문이다.
    """
    name = _without_spaces(sheet_name)
    if name in entries_by_name:
        return entries_by_name[name]
    copy_number = _SHEET_COPY_NUMBER.match(name)
    if copy_number:
        base_candidates = entries_by_name.get(copy_number.group(1), [])
        if len(base_candidates) > 1:
            return base_candidates
    return []


def _find_employee_id_in_rows(rows: Iterable[Sequence[object]]) -> str | None:
    for row in rows:
        for column, cell in enumerate(row):
            text = _without_spaces(cell)
            for header in config.EMPLOYEE_ID_HEADERS:
                if not text.startswith(header):
                    continue
                inline_value = text[len(header) :].lstrip(":：")
                if inline_value:
                    return normalize_employee_id(inline_value)
                for neighbor in row[column + 1 :]:
                    employee_id = normalize_employee_id(neighbor)
                    if employee_id is not None:
                        return employee_id
    return None


def _names_at_name_labels(rows: Sequence[Sequence[object]]) -> list[str]:
    """'성명' 같은 제목 칸이 가리키는 값들. 비교할 수 있게 _name_in_cell로 다듬어 돌려준다.

    한 칸에 함께 적힌 값('성명: 김민지'), 오른쪽 첫 값, 바로 아래 값을 모두 본다.
    (제목이 옆으로 늘어선 표에서는 아래 칸이 값이다. 이름이 아닌 값은 부르는 쪽이 명부로 거른다)
    """
    names: list[str] = []
    for index, row in enumerate(rows):
        for column, cell in enumerate(row):
            label, _, inline_value = _without_spaces(cell).replace("：", ":").partition(":")
            if label not in config.ROSTER_NAME_HEADERS:
                continue
            if inline_value:
                names.append(_name_in_cell(inline_value))
                continue
            right = next((_name_in_cell(value) for value in row[column + 1 :] if value), "")
            below = _name_in_cell(_cell(rows[index + 1], column)) if index + 1 < len(rows) else ""
            names += [name for name in (right, below) if name]
    return names


def _name_in_cell(value: object) -> str:
    """셀 값을 이름끼리 비교할 글자로 바꾼다. '김민지 님'의 '님' 같은 말은 뗀다."""
    text = _searchable(value)
    for honorific in config.NAME_HONORIFICS:
        text = text.removesuffix(honorific)
    return text


def _resident_digits(resident_number: object) -> str | None:
    """주민번호 셀 값을 숫자 13자리 또는 뒷자리 7자리로 바꾼다. 형식이 틀리면 None."""
    if resident_number is None or isinstance(resident_number, bool):
        return None
    if isinstance(resident_number, float):
        if not resident_number.is_integer():
            return None
        resident_number = int(resident_number)
    text = _without_spaces(resident_number)
    digits = text.replace("-", "")
    if not _DIGITS_ONLY.fullmatch(digits):
        return None
    if len(digits) in (_RESIDENT_NUMBER_LENGTH, _BACK_LENGTH):
        return digits
    return _restore_leading_zeros(text)


def _restore_leading_zeros(text: str) -> str | None:
    """앞의 0이 사라진 주민번호에 0을 채워 13자리로 돌려준다. 그런 값이 아니면 None.

    숫자를 빠뜨리고 적은 번호에 0을 채우면 엉뚱한 암호가 걸린다. 그래서 0을 채운 값이
    2000년대생의 주민번호로 맞을 때(날짜, 뒷자리 첫 숫자)만 받는다.
    """
    digits = text.replace("-", "")
    if len(digits) not in _LOST_ZERO_LENGTHS or digits.startswith("0"):
        return None
    if "-" in text and len(text.rpartition("-")[2]) != _BACK_LENGTH:
        return None  # 뒷자리에서 숫자가 빠졌다
    restored = digits.zfill(_RESIDENT_NUMBER_LENGTH)
    front, back = restored[:-_BACK_LENGTH], restored[-_BACK_LENGTH:]
    return restored if _is_birth_date(front) and back.startswith(_BORN_IN_2000S) else None


def _is_birth_date(front: str) -> bool:
    """주민번호 앞자리 6자리(YYMMDD)가 날짜가 될 수 있는지 확인한다."""
    try:
        date(2000, int(front[2:4]), int(front[4:6]))  # 2000년은 윤년이라 2월 29일도 통과한다
    except ValueError:
        return False
    return True


def _find_header(rows: Iterator[Sequence[object]]) -> tuple[int, int, int | None]:
    """헤더 줄을 찾아 (이름 칸, 주민번호 칸, 사번 칸 또는 None) 번호를 돌려준다.

    rows에서 헤더 줄까지 읽어 소비하므로, 이후 rows는 데이터 줄부터 이어진다.
    """
    # range를 앞에 둬야 제한 줄 수를 넘었을 때 rows를 한 줄 더 소비하지 않는다.
    for _, row in zip(range(config.ROSTER_HEADER_SEARCH_ROWS), rows, strict=False):
        headers = [_without_spaces(cell) for cell in row]
        name_column = _index_of_any(headers, config.ROSTER_NAME_HEADERS)
        id_column = _index_of_any(headers, config.ROSTER_ID_HEADERS)
        if name_column is not None and id_column is not None:
            return name_column, id_column, _index_of_any(headers, config.EMPLOYEE_ID_HEADERS)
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


def _searchable(name: object) -> str:
    """이름 찾기와 시트 안 이름 확인에 쓰는 글자.

    Mac에서 자모로 나뉘어 저장된 한글도 같은 글자로 본다.
    """
    return unicodedata.normalize("NFC", _without_spaces(name)).casefold()


def _without_spaces(value: object) -> str:
    """셀 값을 공백을 모두 뺀 글자로 바꾼다. 이름·헤더·사번 비교에 쓴다. 빈 셀은 ''."""
    return "".join(str(value).split()) if value is not None else ""

"""급여대장 파일명에서 귀속월(pay_period)과 귀속연도(pay_year)를 추정한다.

추정값은 화면에서 담당자가 확인·수정하는 기본값으로만 쓴다.
"""

import re
from datetime import date
from pathlib import Path

# 1순위: "10월", "2026년 10월"
_MONTH_WITH_SUFFIX = re.compile(r"(?<!\d)(\d{1,2})\s*월")
# 2순위: "2026-10", "2026.10", "2026_10", "202610"
_YEAR_THEN_MONTH = re.compile(r"(?<!\d)20\d{2}\s*[-._/년]?\s*(\d{1,2})(?!\d)")
# 네 자리 연도. 뒤에 숫자가 붙으면 "202610", "20261015"처럼 월·일일 때만 연도로 본다.
_FOUR_DIGIT_YEAR = re.compile(r"(?<!\d)(20\d{2})(?=\D|$|(?:0[1-9]|1[0-2])(?:\d{2})?(?!\d))")
# 두 자리 연도: "26년 10월"
_TWO_DIGIT_YEAR = re.compile(r"(?<!\d)(\d{2})\s*년")


def is_pay_period(value: object) -> bool:
    """귀속월로 쓸 수 있는 값(1~12의 정수)인지 확인한다."""
    return isinstance(value, int) and not isinstance(value, bool) and 1 <= value <= 12


def is_pay_year(value: object) -> bool:
    """귀속연도로 쓸 수 있는 값(2000~2099의 정수)인지 확인한다."""
    return isinstance(value, int) and not isinstance(value, bool) and 2000 <= value <= 2099


def guess_pay_period(filename: str | Path) -> int | None:
    """파일명에서 귀속월(1~12)을 찾는다. 찾지 못하면 None.

    예: "2026년 10월 급여대장.xlsx" → 10, "급여대장_2026-03.xlsx" → 3
    """
    name = Path(filename).stem
    for pattern in (_MONTH_WITH_SUFFIX, _YEAR_THEN_MONTH):
        for match in pattern.finditer(name):
            month = int(match.group(1))
            if is_pay_period(month):
                return month
    return None


def parse_pay_period(text: str) -> int | None:
    """담당자가 입력한 귀속월을 숫자로 바꾼다. 1~12가 아니면 None.

    예: "10" → 10, " 3월 " → 3, "13" → None, "" → None
    """
    digits = text.strip().removesuffix("월").strip()
    if not digits.isdecimal():
        return None
    month = int(digits)
    return month if is_pay_period(month) else None


def guess_pay_year(filename: str | Path) -> int | None:
    """파일명에서 귀속연도를 찾는다. 찾지 못하면 None.

    예: "2026년 10월 급여대장.xlsx" → 2026, "26년 3월.xlsx" → 2026, "급여대장_202610.xlsx" → 2026
    """
    name = Path(filename).stem
    if match := _FOUR_DIGIT_YEAR.search(name):
        return int(match.group(1))
    if match := _TWO_DIGIT_YEAR.search(name):
        return 2000 + int(match.group(1))
    return None


def latest_pay_year(pay_period: int | None, today: date) -> int:
    """파일명에 연도가 없을 때 채울 연도: 오늘까지 가장 최근에 지난(또는 이번) 그 달의 연도.

    예: 2027년 1월에 12월분을 만들면 2026. 귀속월도 모르면 올해.
    """
    if pay_period is not None and pay_period > today.month:
        return today.year - 1
    return today.year


def parse_pay_year(text: str) -> int | None:
    """담당자가 입력한 귀속연도를 숫자로 바꾼다. 네 자리 연도가 아니면 None. 예: "2026년" → 2026"""
    digits = text.strip().removesuffix("년").strip()
    if not digits.isdecimal():
        return None
    year = int(digits)
    return year if is_pay_year(year) else None

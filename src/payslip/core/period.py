"""급여대장 파일명에서 귀속월(pay_period)을 추정한다.

추정값은 화면에서 담당자가 확인·수정하는 기본값으로만 쓴다.
"""

import re
from pathlib import Path

# 1순위: "10월", "2026년 10월"
_MONTH_WITH_SUFFIX = re.compile(r"(?<!\d)(\d{1,2})\s*월")
# 2순위: "2026-10", "2026.10", "2026_10", "202610"
_YEAR_THEN_MONTH = re.compile(r"(?<!\d)20\d{2}\s*[-._/년]?\s*(\d{1,2})(?!\d)")


def is_pay_period(value: object) -> bool:
    """귀속월로 쓸 수 있는 값(1~12의 정수)인지 확인한다."""
    return isinstance(value, int) and not isinstance(value, bool) and 1 <= value <= 12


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

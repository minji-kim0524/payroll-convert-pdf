"""출력 PDF 파일명을 만든다. 형식은 config.PDF_FILENAME_TEMPLATE을 따른다."""

from payslip import config
from payslip.core.period import is_pay_period, is_pay_year

_FORBIDDEN = frozenset(config.FORBIDDEN_FILENAME_CHARS)


def make_payslip_filename(
    pay_period: int, employee_name: str, name_suffix: str | None = None
) -> str:
    """귀속월과 직원 이름으로 PDF 파일명을 만든다.

    동명이인은 name_suffix(생년월일 또는 휴대폰번호 뒤 4자리)를 이름 뒤에 붙인다.
    예: (10, "김민지") → "10월 급여명세서(김민지).pdf"
        (10, "김민지", "980101") → "10월 급여명세서(김민지_980101).pdf"
    """
    _check_pay_period(pay_period)
    name = clean_filename_part(employee_name)
    if not name:
        raise ValueError("직원 이름이 비어 있어 파일명을 만들 수 없습니다.")
    suffix = clean_filename_part(name_suffix) if name_suffix is not None else ""
    if suffix:
        name = config.DUPLICATE_NAME_TEMPLATE.format(name=name, suffix=suffix)
    return config.PDF_FILENAME_TEMPLATE.format(month=pay_period, name=name)


def make_employee_label(employee_name: str, name_suffix: str | None = None) -> str:
    """화면에 보여 줄 직원 이름. 동명이인은 파일명과 같게 구분값을 붙인다. 예: '김민지_980101'"""
    if not name_suffix:
        return employee_name
    return config.DUPLICATE_NAME_TEMPLATE.format(name=employee_name, suffix=name_suffix)


def clean_filename_part(text: str) -> str:
    """Windows 파일명에 쓸 수 없는 문자와 제어 문자를 지우고, 앞뒤 공백·끝의 마침표를 없앤다."""
    kept = "".join(char for char in text if char not in _FORBIDDEN and char.isprintable())
    return kept.strip().rstrip(".").strip()


def make_output_dirname(pay_year: int, pay_period: int) -> str:
    """결과 PDF를 모아 둘 폴더 이름을 만든다. 예: (2026, 10) → '2026년 10월 급여명세서'."""
    if not is_pay_year(pay_year):
        raise ValueError(f"귀속연도는 네 자리 연도여야 합니다: {pay_year}")
    _check_pay_period(pay_period)
    return config.OUTPUT_DIRNAME_TEMPLATE.format(year=pay_year, month=pay_period)


def _check_pay_period(pay_period: int) -> None:
    if not is_pay_period(pay_period):
        raise ValueError(f"귀속월은 1~12 사이여야 합니다: {pay_period}")

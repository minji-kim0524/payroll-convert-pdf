"""출력 PDF 파일명을 만든다. 형식은 config.PDF_FILENAME_TEMPLATE을 따른다."""

from payslip import config

_FORBIDDEN = frozenset(config.FORBIDDEN_FILENAME_CHARS)


def make_payslip_filename(pay_period: int, employee_name: str) -> str:
    """귀속월과 직원 이름으로 PDF 파일명을 만든다.

    예: (10, "김민지") → "10월 급여명세서(김민지).pdf"
    """
    _check_pay_period(pay_period)
    name = clean_filename_part(employee_name)
    if not name:
        raise ValueError("직원 이름이 비어 있어 파일명을 만들 수 없습니다.")
    return config.PDF_FILENAME_TEMPLATE.format(month=pay_period, name=name)


def clean_filename_part(text: str) -> str:
    """Windows 파일명에 쓸 수 없는 문자와 제어 문자를 지우고, 앞뒤 공백·끝의 마침표를 없앤다."""
    kept = "".join(char for char in text if char not in _FORBIDDEN and char.isprintable())
    return kept.strip().rstrip(".").strip()


def make_output_dirname(pay_period: int) -> str:
    """결과 PDF를 모아 둘 폴더 이름을 만든다. 예: 10 → '10월 급여명세서'."""
    _check_pay_period(pay_period)
    return config.OUTPUT_DIRNAME_TEMPLATE.format(month=pay_period)


def _check_pay_period(pay_period: int) -> None:
    if isinstance(pay_period, bool) or not 1 <= pay_period <= 12:
        raise ValueError(f"귀속월은 1~12 사이여야 합니다: {pay_period}")

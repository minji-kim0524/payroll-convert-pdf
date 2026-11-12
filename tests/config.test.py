"""config.py의 기본값이 규칙대로 설정돼 있는지 확인한다."""

from payslip import config


def test_pdf_filename_template_formats_month_and_name():
    result = config.PDF_FILENAME_TEMPLATE.format(month=10, name="김민지")

    assert result == "10월 급여명세서(김민지).pdf"


def test_pdf_encryption_algorithm_is_aes_256():
    assert config.PDF_ENCRYPTION_ALGORITHM == "AES-256"

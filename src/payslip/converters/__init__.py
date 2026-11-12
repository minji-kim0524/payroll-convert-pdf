"""③ 시트 → PDF 변환기. 실행 환경에 맞는 구현을 골라 준다."""

import sys

from payslip.converters.base import ConversionError, PdfConverter

__all__ = ["ConversionError", "PdfConverter", "get_converter"]


def get_converter() -> PdfConverter:
    """Windows면 Excel 변환기를, 그 밖의 환경이면 LibreOffice 변환기를 돌려준다."""
    if sys.platform == "win32":
        from payslip.converters.excel_com import ExcelConverter

        return ExcelConverter()

    from payslip.converters.libreoffice import LibreOfficeConverter

    return LibreOfficeConverter()

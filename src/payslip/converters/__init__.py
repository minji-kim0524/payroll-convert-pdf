"""③ 시트 → PDF 변환기. 실행 환경에 맞는 구현을 골라 준다."""

import sys

from payslip.converters.base import ConversionError, PdfConverter

__all__ = ["ConversionError", "PdfConverter", "get_converter"]


def get_converter() -> PdfConverter:
    """실행 환경에 맞는 변환기를 돌려준다.

    1. Windows이고 Excel이 설치되어 있으면 Excel 변환기 (지금 급여대장의 인쇄 모양 그대로)
    2. 그 밖에 LibreOffice가 설치되어 있으면 LibreOffice 변환기
    3. 둘 다 없으면 Windows는 Excel 변환기, 그 밖은 LibreOffice 변환기
       (변환할 때 설치 안내와 함께 실패한다)
    """
    from payslip.converters.excel_com import ExcelConverter, is_excel_installed
    from payslip.converters.libreoffice import LibreOfficeConverter, find_soffice

    is_windows = sys.platform == "win32"
    if is_windows and is_excel_installed():
        return ExcelConverter()

    soffice_path = find_soffice()
    if soffice_path is not None:
        return LibreOfficeConverter(soffice_path=soffice_path)
    return ExcelConverter() if is_windows else LibreOfficeConverter()

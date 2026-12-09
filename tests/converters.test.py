"""converters/__init__.py(get_converter) 테스트.

실행 환경을 바꿔 가며 어떤 변환기를 고르는지 확인한다.
"""

from pathlib import Path

import pytest

from payslip.converters import ConversionError, excel_com, get_converter, libreoffice
from payslip.converters.base import sheet_not_found
from payslip.converters.excel_com import ExcelConverter
from payslip.converters.libreoffice import LibreOfficeConverter

SOFFICE = Path("/fake/soffice")


@pytest.fixture
def environment(monkeypatch):
    """운영체제, Excel 설치 여부, LibreOffice 위치를 정한다."""

    def set_environment(platform: str, has_excel: bool, soffice: Path | None):
        monkeypatch.setattr("payslip.converters.sys.platform", platform)
        monkeypatch.setattr(excel_com, "is_excel_installed", lambda: has_excel)
        monkeypatch.setattr(libreoffice, "find_soffice", lambda: soffice)

    return set_environment


def test_get_converter_windows_with_excel_returns_excel(environment):
    environment("win32", has_excel=True, soffice=SOFFICE)

    assert isinstance(get_converter(), ExcelConverter)


def test_get_converter_windows_without_excel_falls_back_to_libreoffice(environment):
    environment("win32", has_excel=False, soffice=SOFFICE)

    converter = get_converter()

    assert isinstance(converter, LibreOfficeConverter)
    assert converter._soffice_path == SOFFICE
    converter.close()


def test_get_converter_windows_without_both_returns_excel(environment):
    environment("win32", has_excel=False, soffice=None)

    assert isinstance(get_converter(), ExcelConverter)


def test_get_converter_mac_returns_libreoffice(environment):
    environment("darwin", has_excel=True, soffice=SOFFICE)

    converter = get_converter()

    assert isinstance(converter, LibreOfficeConverter)
    converter.close()


def test_get_converter_mac_without_libreoffice_returns_libreoffice(environment):
    environment("darwin", has_excel=False, soffice=None)

    converter = get_converter()

    assert isinstance(converter, LibreOfficeConverter)
    converter.close()


def test_sheet_not_found_message_names_the_sheet():
    error = sheet_not_found("김민지")
    assert isinstance(error, ConversionError)
    assert str(error) == "급여대장에서 '김민지' 시트를 찾지 못했습니다."

"""방안 A: pywin32로 Microsoft Excel을 조작해 시트를 PDF로 내보낸다 (Windows 전용).

담당자가 쓰는 Excel 창과 섞이지 않도록 Excel을 화면 없이 따로 하나 띄우고(DispatchEx),
급여대장은 읽기 전용으로 연다. 직원마다 Excel을 켜고 끄면 느리므로, 변환기 하나가 Excel과
급여대장을 열어 둔 채 계속 쓰고 close()에서 한꺼번에 닫는다.

Excel 조작(COM)은 Excel을 띄운 스레드에서만 할 수 있다. 그래서 convert()와 close()는
변환기를 만든 스레드(화면의 생성 스레드)에서 부른다.
"""

import importlib.util
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from payslip.converters.base import ConversionError

# Excel이 정해 둔 값 (Microsoft Excel 개체 모델의 상수)
_XL_TYPE_PDF = 0  # XlFixedFormatType.xlTypePDF
_XL_QUALITY_STANDARD = 0  # XlFixedFormatQuality.xlQualityStandard
_XL_SHEET_VISIBLE = -1  # XlSheetVisibility.xlSheetVisible
_MSO_AUTOMATION_SECURITY_FORCE_DISABLE = 3  # 급여대장 안의 매크로를 실행하지 않는다
_XL_UPDATE_LINKS_NEVER = 0  # 다른 파일과의 연결을 새로 고치지 않는다
_EXCEL_PROGRAM_ID = "Excel.Application"

# Excel 프로그램 객체를 띄워 돌려주는 함수. 테스트에서는 가짜 Excel로 바꿔 끼운다.
ExcelStarter = Callable[[], Any]


class ExcelConverter:
    """Excel의 Worksheet.ExportAsFixedFormat으로 시트를 PDF로 변환한다."""

    def __init__(self, start_excel: ExcelStarter | None = None) -> None:
        self._uses_com = start_excel is None
        self._start_excel = start_excel or _start_excel_application
        self._excel: Any = None
        self._workbook: Any = None
        self._workbook_path: Path | None = None

    def convert(self, workbook_path: Path, sheet_name: str, output_path: Path) -> None:
        """workbook_path의 sheet_name 시트만 output_path에 암호화 전 PDF로 저장한다."""
        sheet = _find_sheet(self._open_workbook(workbook_path), sheet_name)
        try:
            # 숨긴 시트는 내보낼 수 없어서 보이게 바꾼다. 읽기 전용이라 원본에는 저장되지 않는다.
            if sheet.Visible != _XL_SHEET_VISIBLE:
                sheet.Visible = _XL_SHEET_VISIBLE
            sheet.ExportAsFixedFormat(
                Type=_XL_TYPE_PDF,
                Filename=str(output_path),
                Quality=_XL_QUALITY_STANDARD,
                IncludeDocProperties=False,
                IgnorePrintAreas=False,
                OpenAfterPublish=False,
            )
        except Exception as error:  # Excel 오류(pywintypes.com_error)는 Windows에서만 import된다
            raise ConversionError(
                "Excel이 PDF로 내보내지 못했습니다. 시트의 인쇄 영역과 내용을 확인해 주세요."
            ) from error
        if not output_path.is_file():
            raise ConversionError("Excel이 PDF 파일을 만들지 않았습니다.")

    def close(self) -> None:
        """열어 둔 급여대장을 저장하지 않고 닫고, 이 변환기가 띄운 Excel을 끝낸다."""
        if self._workbook is not None:
            _quietly(lambda: self._workbook.Close(SaveChanges=False))
        if self._excel is not None:
            _quietly(self._excel.Quit)
            if self._uses_com:
                _end_com()
        self._workbook = None
        self._workbook_path = None
        self._excel = None

    def __enter__(self) -> "ExcelConverter":
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    def _open_workbook(self, workbook_path: Path) -> Any:
        path = workbook_path.resolve()
        if self._workbook is not None and self._workbook_path == path:
            return self._workbook
        if self._excel is None:
            self._excel = self._start_excel()
        if self._workbook is not None:
            _quietly(lambda: self._workbook.Close(SaveChanges=False))
            self._workbook = None
        try:
            self._workbook = self._excel.Workbooks.Open(
                str(path),
                UpdateLinks=_XL_UPDATE_LINKS_NEVER,
                ReadOnly=True,
                IgnoreReadOnlyRecommended=True,
                Notify=False,
                AddToMru=False,
            )
        except Exception as error:
            raise ConversionError(
                "Excel에서 급여대장을 열지 못했습니다. 파일이 손상되었거나 암호가 걸려 있는지 "
                "확인해 주세요."
            ) from error
        self._workbook_path = path
        return self._workbook


def is_excel_installed() -> bool:
    """Excel을 띄우지 않고, 이 PC에서 Excel 변환기를 쓸 수 있는지 확인한다.

    Windows이고, pywin32가 설치되어 있고, Excel이 COM 프로그램으로 등록되어 있어야 한다.
    """
    if sys.platform != "win32" or importlib.util.find_spec("win32com") is None:
        return False
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, rf"{_EXCEL_PROGRAM_ID}\CLSID"):
            return True
    except OSError:
        return False


def _find_sheet(workbook: Any, sheet_name: str) -> Any:
    for sheet in workbook.Worksheets:
        if sheet.Name == sheet_name:
            return sheet
    raise ConversionError(f"급여대장에서 '{sheet_name}' 시트를 찾지 못했습니다.")


def _start_excel_application() -> Any:
    """화면 없는 Excel을 새로 하나 띄우고, 알림 창·매크로·연결 새로 고침을 끈다."""
    try:
        import pythoncom
        import win32com.client
    except ImportError as error:
        raise ConversionError(
            "Excel 변환기는 pywin32가 설치된 Windows에서만 쓸 수 있습니다."
        ) from error

    pythoncom.CoInitialize()
    try:
        excel = win32com.client.DispatchEx(_EXCEL_PROGRAM_ID)
    except Exception as error:
        pythoncom.CoUninitialize()
        raise ConversionError(
            "Microsoft Excel을 실행하지 못했습니다. "
            "Excel 또는 LibreOffice가 설치되어 있는지 확인해 주세요."
        ) from error
    excel.Visible = False
    excel.DisplayAlerts = False
    excel.ScreenUpdating = False
    excel.AskToUpdateLinks = False
    excel.EnableEvents = False
    excel.AutomationSecurity = _MSO_AUTOMATION_SECURITY_FORCE_DISABLE
    return excel


def _end_com() -> None:
    import pythoncom

    pythoncom.CoUninitialize()


def _quietly(action: Callable[[], object]) -> None:
    """정리 중 오류는 무시한다. (이미 닫힌 Excel을 다시 닫는 경우 등)"""
    try:
        action()
    except Exception:
        pass

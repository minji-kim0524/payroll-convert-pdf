"""방안 A: pywin32로 Microsoft Excel을 조작해 시트를 PDF로 내보낸다 (Windows 전용).

담당자가 쓰는 Excel 창과 섞이지 않도록 Excel을 화면 없이 따로 하나 띄우고(DispatchEx),
급여대장은 읽기 전용으로 연다. 직원마다 Excel을 켜고 끄면 느리므로, 변환기 하나가 Excel과
급여대장을 열어 둔 채 계속 쓰고 close()에서 한꺼번에 닫는다.

Excel 조작(COM)은 Excel을 띄운 스레드에서만 할 수 있다. 그래서 convert()와 close()는
변환기를 만든 스레드(화면의 생성 스레드)에서 부른다.

급여대장이 시트 여러 개를 묶어(그룹으로) 선택한 채 저장되어 있으면, Excel이 묶인 시트를
한 PDF로 함께 내보낼 수 있다. 다른 직원의 명세서가 섞이지 않도록 내보내기 전에 대상 시트만
선택하고, 선택된 시트가 정말 하나뿐인지 Excel에 물어 확인한다. 둘 이상이면 내보내지 않는다.

Excel이 선택된 시트 수를 알려 주지 못할 때만, 내보낸 PDF 쪽 수가 그 시트의 인쇄 쪽 수보다
많지 않은지로 대신 확인한다. (인쇄 쪽 수는 기본 프린터 기준이라 PDF와 다를 수 있어,
묶음이 아닌데도 막는 일이 생기므로 쪽 수 검사는 마지막 수단으로만 쓴다)
"""

import importlib.util
import sys
from collections.abc import Callable, Sequence
from contextlib import suppress
from pathlib import Path
from typing import Any

from payslip.converters.base import ConversionError, sheet_not_found

# Excel이 정해 둔 값 (Microsoft Excel 개체 모델의 상수)
_XL_TYPE_PDF = 0  # XlFixedFormatType.xlTypePDF
_XL_QUALITY_STANDARD = 0  # XlFixedFormatQuality.xlQualityStandard
_XL_SHEET_VISIBLE = -1  # XlSheetVisibility.xlSheetVisible
_MSO_AUTOMATION_SECURITY_FORCE_DISABLE = 3  # 급여대장 안의 매크로를 실행하지 않는다
_XL_UPDATE_LINKS_NEVER = 0  # 다른 파일과의 연결을 새로 고치지 않는다
_EXCEL_PROGRAM_ID = "Excel.Application"

GROUPED_SHEETS_MESSAGE = (
    "다른 시트가 함께 들어간 것 같아 만들지 않았습니다. 급여대장에서 시트 묶음(그룹)을 "
    "풀고 저장한 뒤 다시 시도해 주세요."
)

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

    def prepare(self, workbook_path: Path, sheet_names: Sequence[str]) -> None:
        """할 일이 없다. Excel과 급여대장을 열어 둔 채 쓰므로 묶어서 변환할 필요가 없다."""

    def convert(self, workbook_path: Path, sheet_name: str, output_path: Path) -> None:
        """workbook_path의 sheet_name 시트만 output_path에 암호화 전 PDF로 저장한다."""
        workbook = self._open_workbook(workbook_path)
        sheet = _find_sheet(workbook, sheet_name)
        try:
            # 숨긴 시트는 내보낼 수 없어서 보이게 바꾼다. 읽기 전용이라 원본에는 저장되지 않는다.
            if sheet.Visible != _XL_SHEET_VISIBLE:
                sheet.Visible = _XL_SHEET_VISIBLE
            # 묶인 시트를 풀고 대상 시트만 선택한다. 실패하면 바로 아래 검사가 막는다.
            with suppress(Exception):
                sheet.Select(True)
            selected_count = _selected_sheet_count(workbook)
            if selected_count is not None and selected_count > 1:
                raise ConversionError(GROUPED_SHEETS_MESSAGE)  # 내보내기 전에 멈춘다
            sheet.ExportAsFixedFormat(
                Type=_XL_TYPE_PDF,
                Filename=str(output_path),
                Quality=_XL_QUALITY_STANDARD,
                IncludeDocProperties=False,
                IgnorePrintAreas=False,
                OpenAfterPublish=False,
            )
        except ConversionError:
            raise
        except Exception as error:  # Excel 오류(pywintypes.com_error)는 Windows에서만 import된다
            raise ConversionError(
                "Excel이 PDF로 내보내지 못했습니다. 시트의 인쇄 영역과 내용을 확인해 주세요."
            ) from error
        if not output_path.is_file():
            raise ConversionError("Excel이 PDF 파일을 만들지 않았습니다.")
        if selected_count is None:
            _check_only_target_sheet(sheet, output_path)

    def close(self) -> None:
        """열어 둔 급여대장을 저장하지 않고 닫고, 이 변환기가 띄운 Excel을 끝낸다."""
        if self._workbook is not None:
            with suppress(Exception):  # 이미 닫힌 Excel을 다시 닫는 경우 등
                self._workbook.Close(SaveChanges=False)
        if self._excel is not None:
            with suppress(Exception):
                self._excel.Quit()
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
            with suppress(Exception):
                self._workbook.Close(SaveChanges=False)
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


def _selected_sheet_count(workbook: Any) -> int | None:
    """급여대장 창에서 지금 선택된(묶인) 시트 수. Excel이 알려 주지 못하면 None."""
    try:
        return int(workbook.Windows(1).SelectedSheets.Count)
    except Exception:
        return None


def _check_only_target_sheet(sheet: Any, output_path: Path) -> None:
    """PDF 쪽 수가 시트의 인쇄 쪽 수보다 많으면 다른 시트가 섞인 것으로 보고 PDF를 지운다.

    선택된 시트 수를 알 수 없을 때만 쓴다.

    Excel이 인쇄 쪽 수를 알려 주지 못하면(오래된 Excel 등) 검사하지 않는다.
    """
    expected = _printed_page_count(sheet)
    if expected is None:
        return
    # 창을 먼저 띄우려고 쓸 때 불러온다 (core/warmup.py)
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    try:
        actual = len(PdfReader(output_path).pages)
    except (PdfReadError, OSError) as error:
        output_path.unlink(missing_ok=True)
        raise ConversionError("Excel이 만든 PDF를 읽지 못했습니다.") from error
    if actual > expected:
        output_path.unlink(missing_ok=True)
        raise ConversionError(GROUPED_SHEETS_MESSAGE)


def _printed_page_count(sheet: Any) -> int | None:
    try:
        count = int(sheet.PageSetup.Pages.Count)
    except Exception:  # Excel 2007 이하에는 Pages가 없다
        return None
    return count if count > 0 else None


def _find_sheet(workbook: Any, sheet_name: str) -> Any:
    for sheet in workbook.Worksheets:
        if sheet.Name == sheet_name:
            return sheet
    raise sheet_not_found(sheet_name)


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

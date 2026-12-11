"""converters/excel_com.py 테스트.

실제 Excel은 Windows에서만 돌므로, Excel 개체 모델을 흉내 낸 가짜 Excel로 조작 순서를 확인한다.
"""

import sys
import types
from pathlib import Path

import pytest
from pypdf import PdfWriter

from payslip.converters import excel_com
from payslip.converters.base import ConversionError
from payslip.converters.excel_com import ExcelConverter

XL_SHEET_HIDDEN = 0
XL_SHEET_VISIBLE = -1


class FakeSheet:
    """가짜 시트. printed_pages를 주면 PageSetup.Pages.Count로 인쇄 쪽 수를 알려 준다.

    grouped_pages는 이 시트와 묶인 다른 시트 수(각 1쪽)다. 묶인 채 내보내면 PDF에 더 들어간다.
    Select로 묶음을 풀면 더 들어가지 않는다. (can_select=False면 Select가 실패한다)
    own_pages는 이 시트만 내보냈을 때의 PDF 쪽 수다. (Excel의 인쇄 쪽 수와 다를 수 있다)
    """

    def __init__(
        self,
        name: str,
        visible: int = XL_SHEET_VISIBLE,
        fail: bool = False,
        printed_pages: int | None = None,
        grouped_pages: int = 0,
        can_select: bool = True,
        own_pages: int = 1,
    ):
        self.Name = name
        self.Visible = visible
        self.fail = fail
        self.grouped_pages = grouped_pages
        self.can_select = can_select
        self.own_pages = own_pages
        self.calls: list[str] = []
        self.exports: list[dict] = []
        if printed_pages is not None:
            self.PageSetup = types.SimpleNamespace(Pages=types.SimpleNamespace(Count=printed_pages))

    def Select(self, replace=True):
        if not self.can_select:
            raise RuntimeError("선택할 수 없음")
        self.calls.append(f"Select({replace})")
        if replace:
            self.grouped_pages = 0

    def ExportAsFixedFormat(self, **options):
        if not self.Visible == XL_SHEET_VISIBLE:
            raise RuntimeError("숨긴 시트는 내보낼 수 없음")
        if self.fail:
            raise RuntimeError("인쇄할 내용 없음")
        self.calls.append("Export")
        self.exports.append(options)
        writer = PdfWriter()
        for _ in range(self.own_pages + self.grouped_pages):
            writer.add_blank_page(width=200, height=200)
        with Path(options["Filename"]).open("wb") as output:
            writer.write(output)


class FakeWorkbook:
    """knows_selection=False면 선택된 시트 수를 알려 주지 못하는 Excel을 흉내 낸다."""

    def __init__(self, sheets: list[FakeSheet], knows_selection: bool = True):
        self.Worksheets = sheets
        self.knows_selection = knows_selection
        self.close_calls: list[dict] = []

    def Windows(self, index):
        if not self.knows_selection:
            raise RuntimeError("창 정보 없음")
        count = 1 + sum(sheet.grouped_pages for sheet in self.Worksheets)
        return types.SimpleNamespace(SelectedSheets=types.SimpleNamespace(Count=count))

    def Close(self, **options):
        self.close_calls.append(options)


class FakeWorkbooks:
    def __init__(
        self,
        sheets_by_name: dict[str, list[FakeSheet]],
        fail_open: bool = False,
        knows_selection: bool = True,
    ):
        self.sheets_by_name = sheets_by_name
        self.fail_open = fail_open
        self.knows_selection = knows_selection
        self.opened: list[tuple[str, dict]] = []
        self.workbooks: list[FakeWorkbook] = []

    def Open(self, path, **options):
        if self.fail_open:
            raise RuntimeError("파일 손상")
        self.opened.append((path, options))
        workbook = FakeWorkbook(self.sheets_by_name[Path(path).name], self.knows_selection)
        self.workbooks.append(workbook)
        return workbook


class FakeExcel:
    def __init__(
        self,
        sheets_by_name: dict[str, list[FakeSheet]],
        fail_open: bool = False,
        knows_selection: bool = True,
    ):
        self.Workbooks = FakeWorkbooks(sheets_by_name, fail_open, knows_selection)
        self.quit_count = 0

    def Quit(self):
        self.quit_count += 1


def make_sheets() -> list[FakeSheet]:
    return [FakeSheet("요약"), FakeSheet("김철수"), FakeSheet("이영희")]


@pytest.fixture
def excel() -> FakeExcel:
    return FakeExcel({"급여대장.xlsx": make_sheets(), "다른대장.xlsx": make_sheets()})


@pytest.fixture
def converter(excel) -> ExcelConverter:
    return ExcelConverter(start_excel=lambda: excel)


def sheet_of(excel: FakeExcel, name: str, workbook_index: int = 0) -> FakeSheet:
    sheets = excel.Workbooks.workbooks[workbook_index].Worksheets
    return next(sheet for sheet in sheets if sheet.Name == name)


# ── convert ──────────────────────────────────────


def test_convert_exports_only_target_sheet_as_pdf(converter, excel, tmp_path):
    output = tmp_path / "out.pdf"

    converter.convert(tmp_path / "급여대장.xlsx", "이영희", output)

    exports = sheet_of(excel, "이영희").exports
    assert len(exports) == 1
    assert exports[0]["Type"] == 0
    assert exports[0]["Filename"] == str(output)
    assert exports[0]["IgnorePrintAreas"] is False
    assert exports[0]["OpenAfterPublish"] is False
    assert sheet_of(excel, "김철수").exports == []
    assert output.is_file()


def test_convert_opens_workbook_read_only_without_updating_links(converter, excel, tmp_path):
    converter.convert(tmp_path / "급여대장.xlsx", "김철수", tmp_path / "out.pdf")

    path, options = excel.Workbooks.opened[0]
    assert Path(path) == (tmp_path / "급여대장.xlsx").resolve()
    assert options["ReadOnly"] is True
    assert options["UpdateLinks"] == 0


def test_convert_same_workbook_opens_once(converter, excel, tmp_path):
    converter.convert(tmp_path / "급여대장.xlsx", "김철수", tmp_path / "a.pdf")
    converter.convert(tmp_path / "급여대장.xlsx", "이영희", tmp_path / "b.pdf")

    assert len(excel.Workbooks.opened) == 1


def test_convert_other_workbook_closes_previous_without_saving(converter, excel, tmp_path):
    converter.convert(tmp_path / "급여대장.xlsx", "김철수", tmp_path / "a.pdf")
    converter.convert(tmp_path / "다른대장.xlsx", "김철수", tmp_path / "b.pdf")

    assert len(excel.Workbooks.opened) == 2
    assert excel.Workbooks.workbooks[0].close_calls == [{"SaveChanges": False}]


def test_convert_hidden_sheet_made_visible_before_export(tmp_path):
    excel = FakeExcel({"급여대장.xlsx": [FakeSheet("김철수", visible=XL_SHEET_HIDDEN)]})
    output = tmp_path / "out.pdf"

    ExcelConverter(start_excel=lambda: excel).convert(tmp_path / "급여대장.xlsx", "김철수", output)

    assert output.is_file()


def test_convert_selects_only_target_sheet_before_export(converter, excel, tmp_path):
    converter.convert(tmp_path / "급여대장.xlsx", "이영희", tmp_path / "out.pdf")

    assert sheet_of(excel, "이영희").calls == ["Select(True)", "Export"]


def test_convert_grouped_sheets_ungrouped_by_select(tmp_path):
    sheet = FakeSheet("김철수", printed_pages=1, grouped_pages=2)
    excel = FakeExcel({"급여대장.xlsx": [sheet, FakeSheet("이영희")]})
    output = tmp_path / "out.pdf"

    ExcelConverter(start_excel=lambda: excel).convert(tmp_path / "급여대장.xlsx", "김철수", output)

    assert output.is_file()


def test_convert_still_grouped_after_select_rejected_before_export(tmp_path):
    sheet = FakeSheet("김철수", printed_pages=1, grouped_pages=1, can_select=False)
    excel = FakeExcel({"급여대장.xlsx": [sheet, FakeSheet("이영희")]})
    output = tmp_path / "out.pdf"

    with pytest.raises(ConversionError, match="시트 묶음"):
        ExcelConverter(start_excel=lambda: excel).convert(
            tmp_path / "급여대장.xlsx", "김철수", output
        )
    assert "Export" not in sheet.calls  # 다른 직원 내용이 섞인 PDF를 아예 만들지 않는다
    assert not output.exists()


def test_convert_more_pdf_pages_than_printed_pages_allowed_when_only_sheet_selected(tmp_path):
    # 인쇄 쪽 수는 기본 프린터 기준이라 PDF가 더 길게 나올 수 있다. 묶음이 아니면 막지 않는다.
    sheet = FakeSheet("김철수", printed_pages=1, own_pages=2)
    excel = FakeExcel({"급여대장.xlsx": [sheet, FakeSheet("이영희")]})
    output = tmp_path / "out.pdf"

    ExcelConverter(start_excel=lambda: excel).convert(tmp_path / "급여대장.xlsx", "김철수", output)

    assert output.is_file()


def test_convert_unknown_selection_falls_back_to_page_check(tmp_path):
    sheet = FakeSheet("김철수", printed_pages=1, grouped_pages=1, can_select=False)
    excel = FakeExcel({"급여대장.xlsx": [sheet, FakeSheet("이영희")]}, knows_selection=False)
    output = tmp_path / "out.pdf"

    with pytest.raises(ConversionError, match="시트 묶음"):
        ExcelConverter(start_excel=lambda: excel).convert(
            tmp_path / "급여대장.xlsx", "김철수", output
        )
    assert not output.exists()  # 다른 직원 내용이 섞인 PDF를 남기지 않는다


def test_convert_unknown_selection_page_count_matches_succeeds(tmp_path):
    sheet = FakeSheet("김철수", printed_pages=1, can_select=False)
    excel = FakeExcel({"급여대장.xlsx": [sheet]}, knows_selection=False)
    output = tmp_path / "out.pdf"

    ExcelConverter(start_excel=lambda: excel).convert(tmp_path / "급여대장.xlsx", "김철수", output)

    assert output.is_file()


def test_convert_unknown_selection_and_printed_pages_skips_checks(tmp_path):
    sheet = FakeSheet("김철수", own_pages=3)  # 오래된 Excel: Pages도 창 정보도 없음
    excel = FakeExcel({"급여대장.xlsx": [sheet]}, knows_selection=False)
    output = tmp_path / "out.pdf"

    ExcelConverter(start_excel=lambda: excel).convert(tmp_path / "급여대장.xlsx", "김철수", output)

    assert output.is_file()


def test_convert_missing_sheet_raises_with_name(converter, tmp_path):
    with pytest.raises(ConversionError, match="없는직원"):
        converter.convert(tmp_path / "급여대장.xlsx", "없는직원", tmp_path / "out.pdf")


def test_convert_export_failure_raises_conversion_error(tmp_path):
    excel = FakeExcel({"급여대장.xlsx": [FakeSheet("김철수", fail=True)]})

    with pytest.raises(ConversionError, match="인쇄 영역"):
        ExcelConverter(start_excel=lambda: excel).convert(
            tmp_path / "급여대장.xlsx", "김철수", tmp_path / "out.pdf"
        )


def test_convert_open_failure_raises_conversion_error(tmp_path):
    excel = FakeExcel({}, fail_open=True)

    with pytest.raises(ConversionError, match="열지 못했습니다"):
        ExcelConverter(start_excel=lambda: excel).convert(
            tmp_path / "급여대장.xlsx", "김철수", tmp_path / "out.pdf"
        )


def test_convert_starts_excel_only_once(excel, tmp_path):
    started: list[FakeExcel] = []

    def start_excel():
        started.append(excel)
        return excel

    converter = ExcelConverter(start_excel=start_excel)
    converter.convert(tmp_path / "급여대장.xlsx", "김철수", tmp_path / "a.pdf")
    converter.convert(tmp_path / "다른대장.xlsx", "이영희", tmp_path / "b.pdf")

    assert len(started) == 1


# ── close ────────────────────────────────────────


def test_close_closes_workbook_without_saving_and_quits_excel(converter, excel, tmp_path):
    converter.convert(tmp_path / "급여대장.xlsx", "김철수", tmp_path / "out.pdf")

    converter.close()

    assert excel.Workbooks.workbooks[0].close_calls == [{"SaveChanges": False}]
    assert excel.quit_count == 1


def test_close_ignores_workbook_close_error_and_still_quits_excel(
    converter, excel, tmp_path, monkeypatch
):
    converter.convert(tmp_path / "급여대장.xlsx", "김철수", tmp_path / "out.pdf")

    def already_closed(**options):
        raise RuntimeError("이미 닫힌 급여대장")

    monkeypatch.setattr(excel.Workbooks.workbooks[0], "Close", already_closed)

    converter.close()

    assert excel.quit_count == 1


def test_close_twice_quits_once(converter, excel, tmp_path):
    converter.convert(tmp_path / "급여대장.xlsx", "김철수", tmp_path / "out.pdf")

    converter.close()
    converter.close()

    assert excel.quit_count == 1


def test_close_before_convert_does_not_start_excel():
    started: list[bool] = []

    ExcelConverter(start_excel=lambda: started.append(True)).close()

    assert started == []


def test_close_with_statement_quits_excel(excel, tmp_path):
    with ExcelConverter(start_excel=lambda: excel) as converter:
        converter.convert(tmp_path / "급여대장.xlsx", "김철수", tmp_path / "out.pdf")

    assert excel.quit_count == 1


# ── 실제 Excel 띄우기 (pywin32를 가짜 모듈로 바꿔 확인) ──


class FakeComModules:
    """pythoncom·win32com.client 대신 쓸 가짜 모듈."""

    def __init__(self, excel: object | None, fail_dispatch: bool = False):
        self.excel = excel
        self.fail_dispatch = fail_dispatch
        self.initialize_count = 0
        self.uninitialize_count = 0
        self.dispatched: list[str] = []

        self.pythoncom = types.ModuleType("pythoncom")
        self.pythoncom.CoInitialize = self._initialize
        self.pythoncom.CoUninitialize = self._uninitialize
        self.client = types.ModuleType("win32com.client")
        self.client.DispatchEx = self._dispatch
        self.win32com = types.ModuleType("win32com")
        self.win32com.client = self.client

    def _initialize(self):
        self.initialize_count += 1

    def _uninitialize(self):
        self.uninitialize_count += 1

    def _dispatch(self, program_id):
        self.dispatched.append(program_id)
        if self.fail_dispatch:
            raise RuntimeError("클래스 문자열이 잘못되었습니다")
        return self.excel

    def install(self, monkeypatch):
        monkeypatch.setitem(sys.modules, "pythoncom", self.pythoncom)
        monkeypatch.setitem(sys.modules, "win32com", self.win32com)
        monkeypatch.setitem(sys.modules, "win32com.client", self.client)


def test_start_excel_application_hides_alerts_and_disables_macros(monkeypatch, excel):
    com = FakeComModules(excel)
    com.install(monkeypatch)

    started = excel_com._start_excel_application()

    assert started is excel
    assert com.dispatched == ["Excel.Application"]
    assert com.initialize_count == 1
    assert excel.Visible is False
    assert excel.DisplayAlerts is False
    assert excel.AutomationSecurity == 3


def test_start_excel_application_excel_missing_raises_install_guide(monkeypatch):
    com = FakeComModules(None, fail_dispatch=True)
    com.install(monkeypatch)

    with pytest.raises(ConversionError, match="LibreOffice가 설치"):
        excel_com._start_excel_application()
    assert com.uninitialize_count == 1


def test_start_excel_application_without_pywin32_raises(monkeypatch):
    monkeypatch.setitem(sys.modules, "pythoncom", None)

    with pytest.raises(ConversionError, match="pywin32"):
        excel_com._start_excel_application()


def test_close_default_converter_ends_com(monkeypatch, excel, tmp_path):
    com = FakeComModules(excel)
    com.install(monkeypatch)
    converter = ExcelConverter()

    converter.convert(tmp_path / "급여대장.xlsx", "김철수", tmp_path / "out.pdf")
    converter.close()

    assert (com.initialize_count, com.uninitialize_count) == (1, 1)
    assert excel.quit_count == 1


# ── is_excel_installed ───────────────────────────


class FakeRegistryKey:
    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        return False


def install_fake_winreg(monkeypatch, registered_keys: set[str]) -> list[str]:
    """winreg 대신 쓸 가짜 모듈을 넣고, 열어 본 레지스트리 경로를 돌려준다."""
    opened: list[str] = []

    def open_key(root, path):
        opened.append(path)
        if path not in registered_keys:
            raise FileNotFoundError(path)
        return FakeRegistryKey()

    winreg = types.ModuleType("winreg")
    winreg.HKEY_CLASSES_ROOT = "HKEY_CLASSES_ROOT"
    winreg.OpenKey = open_key
    monkeypatch.setitem(sys.modules, "winreg", winreg)
    return opened


@pytest.fixture
def windows_with_pywin32(monkeypatch):
    monkeypatch.setattr(excel_com.sys, "platform", "win32")
    monkeypatch.setattr(excel_com.importlib.util, "find_spec", lambda name: object())


def test_is_excel_installed_registered_excel_returns_true(monkeypatch, windows_with_pywin32):
    opened = install_fake_winreg(monkeypatch, {"Excel.Application\\CLSID"})

    assert excel_com.is_excel_installed() is True
    assert opened == ["Excel.Application\\CLSID"]


def test_is_excel_installed_not_registered_returns_false(monkeypatch, windows_with_pywin32):
    install_fake_winreg(monkeypatch, set())

    assert excel_com.is_excel_installed() is False


def test_is_excel_installed_without_pywin32_returns_false(monkeypatch):
    monkeypatch.setattr(excel_com.sys, "platform", "win32")
    monkeypatch.setattr(excel_com.importlib.util, "find_spec", lambda name: None)
    opened = install_fake_winreg(monkeypatch, {"Excel.Application\\CLSID"})

    assert excel_com.is_excel_installed() is False
    assert opened == []


def test_is_excel_installed_not_windows_returns_false(monkeypatch):
    monkeypatch.setattr(excel_com.sys, "platform", "darwin")

    assert excel_com.is_excel_installed() is False

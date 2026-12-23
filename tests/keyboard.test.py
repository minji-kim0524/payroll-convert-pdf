"""키보드로 쓰기 테스트: Enter는 주요 버튼, Esc는 '이전', 화면이 바뀌면 첫 초점, Tab 순서.

키 입력은 app이 받는 함수(press_enter·press_escape)를 직접 불러 흉내 낸다.
(숨긴 창에는 키보드 초점이 가지 않아 진짜 키 입력을 보낼 수 없다)
화면을 띄울 수 없는 환경(디스플레이 없는 서버 등)에서는 건너뛴다.
"""

from pathlib import Path
from types import SimpleNamespace

import pytest
from make_fixtures import create_payroll_workbook, fake_roster_rows, write_blank_pdf
from tk_helpers import find_button

from payslip.core.pipeline import Failure, Preview, Report
from payslip.core.roster import MatchedEmployee, RosterMatch
from payslip.core.workbook import SheetSelection
from payslip.ui import result as result_module
from payslip.ui.app import ENTER_KEYS, App
from payslip.ui.drop_zone import FileSelectFrame, FileSelection
from payslip.ui.preview import PreviewFrame
from payslip.ui.result import ResultFrame


class NeverConverter:
    def __init__(self):
        raise AssertionError("이 테스트에서는 PDF를 만들지 않습니다.")


@pytest.fixture
def app(root):
    return App(root, converter_factory=NeverConverter)


@pytest.fixture
def workbook(tmp_path) -> Path:
    return create_payroll_workbook(
        tmp_path / "2026년 10월 급여대장.xlsx", roster_rows=fake_roster_rows()
    )


def key_on(widget):
    """그 위젯에 초점이 있을 때 누른 키처럼 보이게 한다."""
    return SimpleNamespace(widget=widget)


def show_preview(app, workbook):
    app.show_preview(FileSelection(workbook, workbook, "직원명부"))
    assert isinstance(app.current_frame, PreviewFrame)
    return app.current_frame


def test_enter_and_escape_are_bound_on_window(root, app):
    for sequence in (*ENTER_KEYS, "<Escape>"):
        assert root.bind(sequence)


def test_enter_on_file_select_goes_next_when_ready(app, workbook):
    app.current_frame.drop_workbook([workbook])

    app.press_enter()

    assert isinstance(app.current_frame, PreviewFrame)


def test_enter_on_file_select_does_nothing_before_workbook(app):
    first = app.current_frame

    app.press_enter()
    app.press_escape()

    assert app.current_frame is first


def test_escape_on_preview_goes_back(app, workbook):
    show_preview(app, workbook)

    app.press_escape()

    assert isinstance(app.current_frame, FileSelectFrame)


def test_enter_on_focused_button_presses_that_button(app, workbook):
    frame = show_preview(app, workbook)

    app.press_enter(key_on(find_button(frame, "‹ 이전")))

    assert isinstance(app.current_frame, FileSelectFrame)  # 'PDF 만들기'가 아니라 '이전'


def test_enter_on_disabled_button_does_nothing(app):
    frame = app.current_frame

    app.press_enter(key_on(find_button(frame, "다음 ›")))

    assert app.current_frame is frame


def test_enter_on_preview_starts_generation(root):
    received = []
    frame = PreviewFrame(
        root,
        _fake_preview(),
        on_back=lambda: None,
        on_generate=lambda employees, *args: received.append(employees),
    )

    frame.default_action()

    assert len(received) == 1


def test_enter_on_result_opens_output_folder(root, tmp_path, monkeypatch):
    opened = []
    monkeypatch.setattr(result_module, "open_folder", opened.append)
    frame = ResultFrame(root, Report((Path("a.pdf"),), ()), tmp_path, on_restart=lambda: None)

    frame.default_action()

    assert opened == [tmp_path]


def test_enter_on_result_without_pdf_does_nothing(root, tmp_path, monkeypatch):
    opened = []
    monkeypatch.setattr(result_module, "open_folder", opened.append)
    report = Report((), (Failure("이영희", "이유"),))
    frame = ResultFrame(root, report, tmp_path, on_restart=lambda: None)

    frame.default_action()

    assert opened == []


def test_initial_focus_follows_screen(app, workbook, tmp_path):
    assert app.current_frame.initial_focus.cget("text") == "찾아보기…"

    frame = show_preview(app, workbook)
    assert frame.initial_focus.winfo_class() == "Listbox"

    app.show_result(Report((Path("a.pdf"),), ()), tmp_path)
    assert app.current_frame.initial_focus.cget("text") == "결과 폴더 열기"

    app.show_result(Report((), (Failure("이영희", "이유"),)), tmp_path)
    assert app.current_frame.initial_focus.cget("text") == "처음으로"


def tab_order(root, start):
    """start부터 Tab을 눌렀을 때 들르는 위젯 이름. (화면에 보여야 Tab이 들르므로 잠깐 띄운다)"""
    root.deiconify()
    root.update()
    names, widget = [], start
    while True:
        names.append(
            widget.cget("text") if widget.winfo_class() == "TButton" else widget.winfo_class()
        )
        widget = widget.tk_focusNext()
        if widget is None or widget == start or len(names) > 20:
            return names


def test_tab_order_on_preview_follows_screen(root, app, workbook):
    frame = show_preview(app, workbook)

    assert tab_order(root, frame.initial_focus) == [
        "Listbox",
        "모두 고르기",
        "모두 빼기",
        "다시 읽기",
        "TSpinbox",  # 연도
        "TSpinbox",  # 월
        "바꾸기…",
        "‹ 이전",
        "PDF 만들기",
        "TEntry",  # 이름 찾기 (목록 바로 위라, 한 바퀴 돌면 목록 앞에 온다)
    ]


def test_enter_in_search_moves_to_list_instead_of_generating(root):
    received = []
    frame = PreviewFrame(
        root, _fake_preview(), on_back=lambda: None, on_generate=lambda *args: received.append(args)
    )
    root.bind("<Return>", lambda _event: frame.default_action())  # app처럼 창 전체에 건다
    root.deiconify()
    frame.pack()
    frame._search_entry.focus_force()
    root.update()

    frame._search_entry.event_generate("<Return>")
    root.update()

    assert received == []
    assert root.focus_get() is frame.initial_focus


def test_escape_while_searching_clears_search_first(app, workbook):
    frame = show_preview(app, workbook)
    frame.search("김")

    app.press_escape()
    assert app.current_frame is frame
    assert len(frame.shown_sheet_names) > 1

    app.press_escape()
    assert isinstance(app.current_frame, FileSelectFrame)


def test_tab_order_on_result_goes_left_to_right(root, app, tmp_path):
    app.show_result(Report((Path("a.pdf"),), (Failure("이영희", "이유"),)), tmp_path)

    order = tab_order(root, app.current_frame.initial_focus)
    start = order.index("처음으로")  # Tab은 한 바퀴 돌므로 맨 왼쪽 버튼부터 다시 읽는다

    assert (order[start:] + order[:start])[:4] == [
        "처음으로",
        "실패한 직원만 다시 만들기",
        "압축 파일로 저장…",
        "결과 폴더 열기",
    ]


def shrink_window(root, height):
    """Windows처럼 글꼴이 커서 내용이 창보다 큰 상태를 흉내 낸다."""
    root.minsize(1, 1)
    root.geometry(f"720x{height}")


@pytest.mark.parametrize("height", [680, 480])
def test_buttons_stay_when_window_is_shorter_than_content(root, app, workbook, tmp_path, height):
    frame = show_preview(app, workbook)
    shrink_window(root, height)
    order = tab_order(root, frame.initial_focus)
    assert "‹ 이전" in order and "PDF 만들기" in order  # 직원 목록이 줄어들고 버튼은 남는다

    app.show_result(Report((Path("a.pdf"),), (Failure("이영희", "이유"),)), tmp_path)
    shrink_window(root, height)
    assert "처음으로" in tab_order(root, app.current_frame.initial_focus)


def _fake_preview():
    employee = MatchedEmployee("이영희", "0000004")
    return Preview(
        workbook_path=Path("2026년 10월 급여대장.xlsx"),
        sheets=SheetSelection((employee.sheet_name,), ()),
        roster_match=RosterMatch((employee,), (), (), ()),
        pay_period=10,
        pay_year=2026,
    )


def test_enter_on_pdf_list_opens_selected_pdf_not_folder(root, tmp_path, monkeypatch):
    pdf = write_blank_pdf(tmp_path / "10월 급여명세서(김철수).pdf")
    opened_files, opened_folders = [], []
    monkeypatch.setattr(result_module, "open_file", opened_files.append)
    monkeypatch.setattr(result_module, "open_folder", opened_folders.append)
    frame = ResultFrame(root, Report((pdf,), (), ("김철수",)), tmp_path, on_restart=lambda: None)
    root.deiconify()
    frame.pack()
    frame.pdf_table.selection_set("0")
    frame.pdf_table.focus_force()
    root.update()

    frame.pdf_table.event_generate("<Return>")
    root.update()

    assert opened_files == [pdf]
    assert opened_folders == []


def test_enter_on_pdf_list_without_selection_opens_folder(root, tmp_path, monkeypatch):
    pdf = write_blank_pdf(tmp_path / "10월 급여명세서(김철수).pdf")
    opened_folders = []
    monkeypatch.setattr(result_module, "open_file", lambda path: None)
    monkeypatch.setattr(result_module, "open_folder", opened_folders.append)
    frame = ResultFrame(root, Report((pdf,), (), ("김철수",)), tmp_path, on_restart=lambda: None)
    root.deiconify()
    frame.pack()
    frame.pdf_table.focus_force()
    root.update()

    frame.pdf_table.event_generate("<Return>")
    root.update()

    assert opened_folders == [tmp_path]

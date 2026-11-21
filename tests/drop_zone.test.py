"""ui/drop_zone.py 테스트. 파일 선택 화면의 끌어다 놓기를 확인한다.

실제 마우스 끌기는 흉내 낼 수 없어서, 놓였을 때 불리는 함수를 직접 불러 확인한다.
화면을 띄울 수 없는 환경(디스플레이 없는 서버 등)에서는 창이 필요한 테스트를 건너뛴다.
"""

import sys
import tkinter as tk
from pathlib import Path

import pytest
from make_fixtures import create_payroll_workbook, fake_roster_rows

from payslip.ui import drop_zone
from payslip.ui.app import create_root
from payslip.ui.drop_zone import (
    NO_FILE_DROP_TEXT,
    NO_FILE_TEXT,
    ROSTER_SEPARATE,
    FileSelectFrame,
    is_file_drop_available,
    parse_dropped_paths,
    pick_excel_file,
)


def _make_root(factory):
    try:
        window = factory()
    except tk.TclError:
        pytest.skip("화면을 띄울 수 없는 환경입니다.")
    window.withdraw()
    return window


@pytest.fixture
def plain_root():
    window = _make_root(tk.Tk)
    yield window
    window.destroy()


@pytest.fixture
def dnd_root():
    window = _make_root(create_root)
    if not is_file_drop_available(window):
        window.destroy()
        pytest.skip("이 PC에서는 tkdnd를 불러오지 못합니다.")
    yield window
    window.destroy()


@pytest.fixture
def workbook(tmp_path) -> Path:
    return create_payroll_workbook(tmp_path / "급여대장.xlsx", roster_rows=fake_roster_rows())


@pytest.fixture
def shown_errors(monkeypatch) -> list[str]:
    errors: list[str] = []
    monkeypatch.setattr(
        drop_zone.messagebox, "showerror", lambda title, message, **kwargs: errors.append(title)
    )
    return errors


def _next_enabled(frame: FileSelectFrame) -> bool:
    return frame._next_button.instate(["!disabled"])


# ── pick_excel_file ──────────────────────────────


def test_pick_excel_file_first_excel_returned():
    paths = [Path("메모.txt"), Path("급여대장.xlsx"), Path("명부.xlsx")]

    assert pick_excel_file(paths) == Path("급여대장.xlsx")


def test_pick_excel_file_suffix_case_ignored():
    assert pick_excel_file([Path("급여대장.XLSM")]) == Path("급여대장.XLSM")


def test_pick_excel_file_no_excel_returns_none():
    assert pick_excel_file([Path("급여대장.xls"), Path("사진.png")]) is None


# ── parse_dropped_paths ──────────────────────────


def test_parse_dropped_paths_braced_path_with_spaces_kept_whole(plain_root):
    data = "{/Users/담당자/급여 자료/10월 급여대장.xlsx} /Users/담당자/명부.xlsx"

    assert parse_dropped_paths(plain_root, data) == [
        Path("/Users/담당자/급여 자료/10월 급여대장.xlsx"),
        Path("/Users/담당자/명부.xlsx"),
    ]


def test_parse_dropped_paths_empty_returns_empty(plain_root):
    assert parse_dropped_paths(plain_root, "") == []


# ── 끌어다 놓기 켜기 ─────────────────────────────


def test_create_root_loads_tkdnd(dnd_root):
    assert is_file_drop_available(dnd_root)


def test_create_root_without_tkinterdnd2_still_opens(monkeypatch):
    monkeypatch.setitem(sys.modules, "tkinterdnd2", None)  # import하면 ImportError가 나게 한다

    window = _make_root(create_root)
    try:
        assert not is_file_drop_available(window)
    finally:
        window.destroy()


def test_file_select_frame_with_tkdnd_shows_drop_hint(dnd_root):
    frame = FileSelectFrame(dnd_root, on_next=lambda *args: None)

    assert frame.drop_enabled
    assert frame._workbook_text.get() == NO_FILE_DROP_TEXT
    assert frame._roster_text.get() == NO_FILE_DROP_TEXT


def test_file_select_frame_with_tkdnd_registers_drop_on_both_boxes(dnd_root):
    frame = FileSelectFrame(dnd_root, on_next=lambda *args: None)

    boxes = [child for child in frame.winfo_children() if isinstance(child, tk.ttk.LabelFrame)]
    assert len(boxes) == 2
    assert all("<<Drop>>" in box.bind() for box in boxes)


def test_file_select_frame_without_tkdnd_buttons_only(plain_root):
    frame = FileSelectFrame(plain_root, on_next=lambda *args: None)

    assert not frame.drop_enabled
    assert frame._workbook_text.get() == NO_FILE_TEXT


# ── 놓인 파일 처리 ───────────────────────────────


def test_drop_workbook_selects_workbook_and_roster_sheet(plain_root, workbook):
    frame = FileSelectFrame(plain_root, on_next=lambda *args: None)

    frame.drop_workbook([workbook])

    assert frame._workbook_text.get() == "급여대장.xlsx"
    assert frame._roster_sheet.get() == "직원명부"
    assert _next_enabled(frame)


def test_drop_workbook_then_next_passes_paths(plain_root, workbook):
    received = []
    frame = FileSelectFrame(plain_root, on_next=lambda *args: received.append(args))

    frame.drop_workbook([workbook])
    frame._go_next()

    assert received == [(workbook, workbook, "직원명부")]


def test_drop_roster_switches_to_separate_file(plain_root, workbook, tmp_path):
    roster = create_payroll_workbook(tmp_path / "명부.xlsx", roster_rows=fake_roster_rows())
    received = []
    frame = FileSelectFrame(plain_root, on_next=lambda *args: received.append(args))
    frame.drop_workbook([workbook])

    frame.drop_roster([roster])
    frame._go_next()

    assert frame._roster_location.get() == ROSTER_SEPARATE
    assert received == [(workbook, roster, None)]


def test_drop_workbook_not_excel_shows_error_and_keeps_state(plain_root, tmp_path, shown_errors):
    frame = FileSelectFrame(plain_root, on_next=lambda *args: None)

    frame.drop_workbook([tmp_path / "메모.txt"])

    assert shown_errors == ["엑셀 파일이 아닙니다"]
    assert frame._workbook_text.get() == NO_FILE_TEXT
    assert not _next_enabled(frame)


def test_drop_workbook_broken_file_shows_error(plain_root, tmp_path, shown_errors):
    broken = tmp_path / "급여대장.xlsx"
    broken.write_bytes(b"not a zip file")
    frame = FileSelectFrame(plain_root, on_next=lambda *args: None)

    frame.drop_workbook([broken])

    assert shown_errors == ["파일을 열 수 없습니다"]
    assert not _next_enabled(frame)

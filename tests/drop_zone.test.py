"""ui/drop_zone.py 테스트. 파일 선택 화면의 끌어다 놓기를 확인한다.

실제 마우스 끌기는 흉내 낼 수 없어서, 놓였을 때 불리는 함수를 직접 불러 확인한다.
화면을 띄울 수 없는 환경(디스플레이 없는 서버 등)에서는 창이 필요한 테스트를 건너뛴다.
"""

import sys
import tkinter as tk
from pathlib import Path

import pytest
from make_fixtures import (
    FAKE_FILE_PASSWORD,
    create_payroll_workbook,
    create_roster_workbook,
    encrypt_workbook,
    fake_roster_rows,
)
from tk_helpers import make_hidden_root

from payslip.core.settings import LastSettings
from payslip.ui import drop_zone
from payslip.ui.app import create_root
from payslip.ui.drop_zone import (
    NO_FILE_DROP_TEXT,
    NO_FILE_TEXT,
    PASSWORD_MASK,
    ROSTER_SEPARATE,
    FileSelectFrame,
    FileSelection,
    is_file_drop_available,
    parse_dropped_paths,
    pick_excel_file,
)


def _make_root(factory):
    return make_hidden_root(factory)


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


@pytest.fixture
def shown_warnings(monkeypatch) -> list[str]:
    warnings: list[str] = []
    monkeypatch.setattr(
        drop_zone.messagebox, "showwarning", lambda title, message, **kwargs: warnings.append(title)
    )
    return warnings


def _answer_passwords(monkeypatch, answers: list[str | None]) -> list[dict]:
    """암호 입력 창에 answers를 차례로 입력한 것처럼 한다. 각 창의 옵션을 돌려준다."""
    asked: list[dict] = []
    remaining = iter(answers)

    def fake_askstring(title, prompt, **kwargs):
        asked.append({"prompt": prompt, **kwargs})
        return next(remaining)

    monkeypatch.setattr(drop_zone.simpledialog, "askstring", fake_askstring)
    return asked


@pytest.fixture
def encrypted_workbook(workbook, tmp_path) -> Path:
    return encrypt_workbook(workbook, tmp_path / "암호 급여대장.xlsx")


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
    frame = FileSelectFrame(plain_root, on_next=received.append)

    frame.drop_workbook([workbook])
    frame._go_next()

    assert received == [FileSelection(workbook, workbook, "직원명부")]


def test_drop_roster_switches_to_separate_file(plain_root, workbook, tmp_path):
    roster = create_payroll_workbook(tmp_path / "명부.xlsx", roster_rows=fake_roster_rows())
    received = []
    frame = FileSelectFrame(plain_root, on_next=received.append)
    frame.drop_workbook([workbook])

    frame.drop_roster([roster])
    frame._go_next()

    assert frame._roster_location.get() == ROSTER_SEPARATE
    assert received == [FileSelection(workbook, roster, None)]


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


# ── 암호가 걸린 파일 ─────────────────────────────


def test_drop_encrypted_workbook_asks_password_and_passes_it(
    plain_root, encrypted_workbook, monkeypatch
):
    asked = _answer_passwords(monkeypatch, [FAKE_FILE_PASSWORD])
    received = []
    frame = FileSelectFrame(plain_root, on_next=received.append)

    frame.drop_workbook([encrypted_workbook])
    frame._go_next()

    assert len(asked) == 1
    assert asked[0]["show"] == PASSWORD_MASK
    assert "암호 급여대장.xlsx" in asked[0]["prompt"]
    assert frame._roster_sheet.get() == "직원명부"
    assert received == [
        FileSelection(
            encrypted_workbook,
            encrypted_workbook,
            "직원명부",
            workbook_password=FAKE_FILE_PASSWORD,
            roster_password=FAKE_FILE_PASSWORD,
        )
    ]


def test_drop_encrypted_workbook_wrong_password_asks_again(
    plain_root, encrypted_workbook, monkeypatch, shown_warnings
):
    asked = _answer_passwords(monkeypatch, ["wrong", FAKE_FILE_PASSWORD])
    frame = FileSelectFrame(plain_root, on_next=lambda selection: None)

    frame.drop_workbook([encrypted_workbook])

    assert len(asked) == 2
    assert shown_warnings == ["암호가 맞지 않습니다"]
    assert _next_enabled(frame)


def test_drop_encrypted_workbook_cancel_keeps_state(plain_root, encrypted_workbook, monkeypatch):
    _answer_passwords(monkeypatch, [None])
    frame = FileSelectFrame(plain_root, on_next=lambda selection: None)

    frame.drop_workbook([encrypted_workbook])

    assert frame._workbook_text.get() == NO_FILE_TEXT
    assert not _next_enabled(frame)


def test_drop_encrypted_roster_asks_its_own_password(plain_root, workbook, tmp_path, monkeypatch):
    plain_roster = create_roster_workbook(tmp_path / "원본 명부.xlsx", fake_roster_rows())
    roster = encrypt_workbook(plain_roster, tmp_path / "명부.xlsx", password="roster-pass")
    _answer_passwords(monkeypatch, ["roster-pass"])
    received = []
    frame = FileSelectFrame(plain_root, on_next=received.append)
    frame.drop_workbook([workbook])

    frame.drop_roster([roster])
    frame._go_next()

    assert received[0].workbook_password is None
    assert received[0].roster_password == "roster-pass"


def test_drop_plain_workbook_does_not_ask_password(plain_root, workbook, monkeypatch):
    asked = _answer_passwords(monkeypatch, [])
    frame = FileSelectFrame(plain_root, on_next=lambda selection: None)

    frame.drop_workbook([workbook])

    assert asked == []


def test_file_selection_repr_hides_passwords(workbook):
    selection = FileSelection(workbook, workbook, None, "secret-1", "secret-2")

    assert "secret" not in repr(selection)


# ── '다음' 버튼 옆 안내 ───────────────────────────


def test_next_hint_asks_for_workbook_first(plain_root):
    frame = FileSelectFrame(plain_root, on_next=lambda *args: None)

    assert frame.next_hint == drop_zone.NEED_WORKBOOK_HINT


def test_next_hint_ready_after_workbook_with_roster_sheet(plain_root, workbook):
    frame = FileSelectFrame(plain_root, on_next=lambda *args: None)

    frame.drop_workbook([workbook])

    assert frame.next_hint == drop_zone.READY_HINT


def test_next_hint_asks_for_roster_file_when_separate(plain_root, workbook):
    frame = FileSelectFrame(plain_root, on_next=lambda *args: None)
    frame.drop_workbook([workbook])

    frame._roster_location.set(ROSTER_SEPARATE)
    frame._refresh_roster_widgets()

    assert frame.next_hint == drop_zone.NEED_ROSTER_FILE_HINT
    assert not _next_enabled(frame)


def test_choosing_roster_sheet_enables_next(plain_root, workbook):
    frame = FileSelectFrame(plain_root, on_next=lambda *args: None)
    frame.drop_workbook([workbook])
    frame._roster_sheet.set("")
    frame._refresh_roster_widgets()
    assert not _next_enabled(frame)

    frame._roster_sheet.set("직원명부")
    frame._sheet_combobox.event_generate("<<ComboboxSelected>>")

    assert _next_enabled(frame)
    assert frame.next_hint == drop_zone.READY_HINT


# ── 기억한 설정 ──────────────────────────────────


@pytest.fixture
def roster(tmp_path) -> Path:
    return create_roster_workbook(tmp_path / "주민번호 명부.xlsx", fake_roster_rows())


def test_remembered_separate_roster_is_prefilled(plain_root, workbook, roster):
    received = []
    last = LastSettings(is_roster_separate=True, roster_path=roster)
    frame = FileSelectFrame(plain_root, on_next=received.append, last=last)
    plain_root.update()

    assert frame.is_showing_remembered
    assert frame._roster_location.get() == ROSTER_SEPARATE
    assert frame._roster_text.get() == roster.name

    frame.drop_workbook([workbook])
    frame._go_next()

    assert received[0].roster_path == roster
    assert received[0].roster_sheet is None


def test_remembered_encrypted_roster_asks_password_on_next(
    plain_root, workbook, tmp_path, monkeypatch
):
    plain_roster = create_roster_workbook(tmp_path / "원본 명부.xlsx", fake_roster_rows())
    roster = encrypt_workbook(plain_roster, tmp_path / "명부.xlsx", password="roster-pass")
    asked = _answer_passwords(monkeypatch, ["roster-pass"])
    received = []
    last = LastSettings(is_roster_separate=True, roster_path=roster)
    frame = FileSelectFrame(plain_root, on_next=received.append, last=last)
    frame.drop_workbook([workbook])
    assert asked == []  # 화면을 열 때는 묻지 않는다

    frame._go_next()

    assert len(asked) == 1
    assert received[0].roster_password == "roster-pass"


def test_remembered_encrypted_roster_cancel_stays(plain_root, workbook, tmp_path, monkeypatch):
    plain_roster = create_roster_workbook(tmp_path / "원본 명부.xlsx", fake_roster_rows())
    roster = encrypt_workbook(plain_roster, tmp_path / "명부.xlsx", password="roster-pass")
    _answer_passwords(monkeypatch, [None])
    received = []
    last = LastSettings(is_roster_separate=True, roster_path=roster)
    frame = FileSelectFrame(plain_root, on_next=received.append, last=last)
    frame.drop_workbook([workbook])

    frame._go_next()

    assert received == []


def test_remembered_roster_that_no_longer_exists_is_not_prefilled(plain_root, tmp_path):
    last = LastSettings(is_roster_separate=True, roster_path=tmp_path / "옮긴 명부.xlsx")
    frame = FileSelectFrame(plain_root, on_next=lambda *args: None, last=last)
    plain_root.update()

    assert frame._roster_location.get() == drop_zone.ROSTER_INSIDE
    assert frame._roster_text.get() == NO_FILE_TEXT


def test_remembered_roster_sheet_chosen_when_present(plain_root, workbook):
    last = LastSettings(roster_sheet="김철수")  # 이름으로 짐작하는 '직원명부' 대신
    frame = FileSelectFrame(plain_root, on_next=lambda *args: None, last=last)

    frame.drop_workbook([workbook])

    assert frame._roster_sheet.get() == "김철수"


def test_remembered_roster_sheet_missing_falls_back_to_guess(plain_root, workbook):
    last = LastSettings(roster_sheet="없는 시트")
    frame = FileSelectFrame(plain_root, on_next=lambda *args: None, last=last)

    frame.drop_workbook([workbook])

    assert frame._roster_sheet.get() == "직원명부"


def test_no_remembered_settings_hides_note(plain_root):
    frame = FileSelectFrame(plain_root, on_next=lambda *args: None, last=LastSettings())
    plain_root.update()

    assert not frame.is_showing_remembered


def test_forget_clears_prefilled_roster_and_calls_back(plain_root, roster):
    forgotten = []
    last = LastSettings(is_roster_separate=True, roster_path=roster, workbook_dir=roster.parent)
    frame = FileSelectFrame(
        plain_root, on_next=lambda *args: None, last=last, on_forget=lambda: forgotten.append(1)
    )

    frame.forget_remembered()
    plain_root.update()

    assert forgotten == [1]
    assert not frame.is_showing_remembered
    assert frame._roster_location.get() == drop_zone.ROSTER_INSIDE
    assert frame._roster_text.get() == NO_FILE_TEXT
    assert frame._workbook_dir is None


def test_forget_keeps_roster_chosen_on_this_screen(plain_root, roster, tmp_path):
    other = create_roster_workbook(tmp_path / "새 명부.xlsx", fake_roster_rows())
    last = LastSettings(is_roster_separate=True, roster_path=roster)
    frame = FileSelectFrame(plain_root, on_next=lambda *args: None, last=last)
    frame.drop_roster([other])

    frame.forget_remembered()

    assert frame._roster_text.get() == other.name


def test_browse_opens_in_remembered_folder(plain_root, roster, monkeypatch):
    opened = []
    monkeypatch.setattr(
        drop_zone.filedialog, "askopenfilename", lambda **kwargs: opened.append(kwargs) or ""
    )
    last = LastSettings(workbook_dir=roster.parent)
    frame = FileSelectFrame(plain_root, on_next=lambda *args: None, last=last)

    frame._choose_workbook()
    frame._choose_roster()

    assert [kwargs["initialdir"] for kwargs in opened] == [str(roster.parent)] * 2


def test_browse_without_memory_uses_system_default_folder(plain_root, monkeypatch):
    opened = []
    monkeypatch.setattr(
        drop_zone.filedialog, "askopenfilename", lambda **kwargs: opened.append(kwargs) or ""
    )
    frame = FileSelectFrame(plain_root, on_next=lambda *args: None)

    frame._choose_workbook()

    assert "initialdir" not in opened[0]


# ── 미리보기에서 돌아오기 ────────────────────────


def _restore_and_go_next(root, selection, last=None):
    received = []
    frame = FileSelectFrame(root, on_next=received.append, last=last, selection=selection)
    frame._go_next()
    return frame, received


def test_restored_selection_goes_next_unchanged(plain_root, workbook):
    selection = FileSelection(workbook, workbook, "김철수")  # 짐작하는 '직원명부'가 아닌 시트

    frame, received = _restore_and_go_next(plain_root, selection)

    assert received == [selection]
    assert frame.initial_focus is frame._next_button


def test_restored_encrypted_files_do_not_ask_password_again(
    plain_root, encrypted_workbook, tmp_path, monkeypatch
):
    asked = _answer_passwords(monkeypatch, [])
    plain_roster = create_roster_workbook(tmp_path / "원본 명부.xlsx", fake_roster_rows())
    roster = encrypt_workbook(plain_roster, tmp_path / "명부.xlsx", password="roster-pass")
    selection = FileSelection(encrypted_workbook, roster, None, FAKE_FILE_PASSWORD, "roster-pass")
    last = LastSettings(is_roster_separate=True, roster_path=roster)

    _, received = _restore_and_go_next(plain_root, selection, last)

    assert asked == []
    assert received == [selection]


def test_restore_workbook_gone_leaves_it_empty_without_dialog(plain_root, tmp_path, shown_errors):
    missing = tmp_path / "옮긴 급여대장.xlsx"

    frame, received = _restore_and_go_next(plain_root, FileSelection(missing, missing, "직원명부"))

    assert shown_errors == []
    assert received == []
    assert frame.next_hint == drop_zone.NEED_WORKBOOK_HINT
    assert frame.initial_focus is frame._workbook_button


def test_restore_roster_sheet_renamed_falls_back_to_guess(plain_root, workbook):
    frame, _ = _restore_and_go_next(plain_root, FileSelection(workbook, workbook, "바꾼 이름"))

    assert frame._roster_sheet.get() == "직원명부"

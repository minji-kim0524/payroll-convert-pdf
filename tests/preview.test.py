"""ui/preview.py 테스트. 동명이인 휴대폰번호 입력을 확인한다.

입력 창은 가짜 함수로 바꿔 끼워, 담당자가 입력한 값을 흉내 낸다.
화면을 띄울 수 없는 환경(디스플레이 없는 서버 등)에서는 건너뛴다.
"""

import tkinter as tk
from pathlib import Path

import pytest

from payslip.core.pipeline import Preview
from payslip.core.roster import MatchedEmployee, RosterMatch
from payslip.core.workbook import SheetSelection
from payslip.ui import preview as preview_module
from payslip.ui.preview import PreviewFrame

KIM_1 = MatchedEmployee("김민지", "0000001", name="김민지", needs_phone_suffix=True)
KIM_2 = MatchedEmployee("김민지(2)", "0000002", name="김민지", needs_phone_suffix=True)
KIM_3 = MatchedEmployee("김민지(3)", "0000003", name="김민지", name_suffix="980101")
LEE = MatchedEmployee("이영희", "0000004")


@pytest.fixture
def root():
    try:
        window = tk.Tk()
    except tk.TclError:
        pytest.skip("화면을 띄울 수 없는 환경입니다.")
    window.withdraw()
    yield window
    window.destroy()


@pytest.fixture
def warnings(monkeypatch) -> list[str]:
    shown: list[str] = []
    monkeypatch.setattr(
        preview_module.messagebox,
        "showwarning",
        lambda title, message, **kwargs: shown.append(message),
    )
    return shown


def _answer_with(monkeypatch, answers: list[str | None]) -> list[str]:
    """입력 창에 answers를 차례로 입력한 것처럼 한다. 물어본 안내 문구를 돌려준다."""
    prompts: list[str] = []
    remaining = iter(answers)

    def fake_askstring(title, prompt, **kwargs):
        prompts.append(prompt)
        return next(remaining)

    monkeypatch.setattr(preview_module.simpledialog, "askstring", fake_askstring)
    return prompts


def _make_frame(root, employees, received) -> PreviewFrame:
    preview = Preview(
        workbook_path=Path("2026년 10월 급여대장.xlsx"),
        sheets=SheetSelection(tuple(e.sheet_name for e in employees), ()),
        roster_match=RosterMatch(tuple(employees), (), (), ()),
        pay_period=10,
    )
    return PreviewFrame(
        root,
        preview,
        on_back=lambda: None,
        on_generate=lambda employees, *args: received.append(employees),
    )


def test_start_duplicate_names_asks_phone_and_passes_suffix(root, monkeypatch):
    prompts = _answer_with(monkeypatch, ["010-1111-2222", "01033334444"])
    received: list[list[MatchedEmployee]] = []
    frame = _make_frame(root, [KIM_1, KIM_2, KIM_3, LEE], received)

    frame._start()

    assert len(prompts) == 2
    assert [(e.sheet_name, e.name_suffix) for e in received[0]] == [
        ("김민지", "2222"),
        ("김민지(2)", "4444"),
        ("김민지(3)", "980101"),
        ("이영희", None),
    ]
    assert not any(e.needs_phone_suffix for e in received[0])


def test_start_list_shows_duplicate_name_labels(root):
    frame = _make_frame(root, [KIM_3, LEE], [])

    assert frame._employee_list.get(0, "end") == ("김민지(3)  → 김민지_980101", "이영희")


def test_start_phone_cancelled_does_not_generate(root, monkeypatch):
    _answer_with(monkeypatch, [None])
    received: list[list[MatchedEmployee]] = []

    _make_frame(root, [KIM_1, LEE], received)._start()

    assert received == []


def test_start_invalid_phone_asks_again(root, monkeypatch, warnings):
    prompts = _answer_with(monkeypatch, ["12", "5678"])
    received: list[list[MatchedEmployee]] = []

    _make_frame(root, [KIM_1], received)._start()

    assert len(prompts) == 2
    assert len(warnings) == 1
    assert received[0][0].name_suffix == "5678"


def test_start_same_last_four_digits_asks_again(root, monkeypatch, warnings):
    prompts = _answer_with(monkeypatch, ["010-1111-2222", "010-9999-2222", "010-9999-3333"])
    received: list[list[MatchedEmployee]] = []

    _make_frame(root, [KIM_1, KIM_2], received)._start()

    assert len(prompts) == 3
    assert "뒤 4자리가 같습니다" in warnings[0]
    assert [e.name_suffix for e in received[0]] == ["2222", "3333"]


def test_start_unselected_duplicate_is_not_asked(root, monkeypatch):
    prompts = _answer_with(monkeypatch, [])
    received: list[list[MatchedEmployee]] = []
    frame = _make_frame(root, [KIM_1, LEE], received)
    frame._employee_list.selection_clear(0)

    frame._start()

    assert prompts == []
    assert received[0] == [LEE]

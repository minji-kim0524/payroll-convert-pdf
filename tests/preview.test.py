"""ui/preview.py 테스트. 동명이인 휴대폰번호 입력을 확인한다.

입력 창은 가짜 함수로 바꿔 끼워, 담당자가 입력한 값을 흉내 낸다.
화면을 띄울 수 없는 환경(디스플레이 없는 서버 등)에서는 건너뛴다.
"""

from pathlib import Path

import pytest
from tk_helpers import make_hidden_root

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
    window = make_hidden_root()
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


def _make_frame(root, employees, received, **options) -> PreviewFrame:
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
        **options,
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


def test_selected_sheets_preselects_only_those_employees(root):
    frame = _make_frame(root, [KIM_3, LEE], [], selected_sheets={"이영희"})

    assert frame.selected_sheet_names == ["이영희"]


def test_no_selected_sheets_preselects_everyone(root):
    frame = _make_frame(root, [KIM_3, LEE], [])

    assert frame.selected_sheet_names == ["김민지(3)", "이영희"]


def test_pay_period_and_base_dir_override_defaults(root, tmp_path):
    frame = _make_frame(root, [LEE], [], pay_period=9, base_dir=tmp_path)

    assert frame.output_dir == tmp_path / "9월 급여명세서"


# ── 고른 직원 수·한꺼번에 고르기 ─────────────────


def test_selected_text_counts_selected_employees(root):
    frame = _make_frame(root, [KIM_3, LEE], [], selected_sheets={"이영희"})

    assert frame.selected_text == "2명 중 1명 고름"


def test_clear_all_then_select_all(root):
    frame = _make_frame(root, [KIM_3, LEE], [])

    frame.clear_all()
    assert frame.selected_sheet_names == []
    assert frame.selected_text == "2명 중 0명 고름"

    frame.select_all()
    assert frame.selected_sheet_names == ["김민지(3)", "이영희"]
    assert frame.selected_text == "2명 중 2명 고름"


# ── 지난번 저장 위치 ─────────────────────────────


def test_remembered_base_dir_used_and_noted(root, tmp_path):
    frame = _make_frame(root, [LEE], [], remembered_base_dir=tmp_path)

    assert frame.output_dir == tmp_path / "10월 급여명세서"
    assert frame.base_dir_note == preview_module.REMEMBERED_BASE_DIR_NOTE


def test_retry_base_dir_wins_over_remembered_without_note(root, tmp_path):
    frame = _make_frame(
        root, [LEE], [], base_dir=tmp_path / "지난 결과", remembered_base_dir=tmp_path
    )

    assert frame.output_dir == tmp_path / "지난 결과" / "10월 급여명세서"
    assert frame.base_dir_note == ""


def test_changing_base_dir_hides_remembered_note(root, tmp_path, monkeypatch):
    monkeypatch.setattr(
        preview_module.filedialog, "askdirectory", lambda **kwargs: str(tmp_path / "새 위치")
    )
    frame = _make_frame(root, [LEE], [], remembered_base_dir=tmp_path)

    frame._choose_base_dir()

    assert frame.output_dir == tmp_path / "새 위치" / "10월 급여명세서"
    assert frame.base_dir_note == ""


def test_no_remembered_base_dir_uses_workbook_folder(root):
    frame = _make_frame(root, [LEE], [])

    assert frame.output_dir == Path("10월 급여명세서")
    assert frame.base_dir_note == ""

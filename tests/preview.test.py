"""ui/preview.py 테스트. 동명이인 휴대폰번호 입력을 확인한다.

입력 창은 가짜 함수로 바꿔 끼워, 담당자가 입력한 값을 흉내 낸다.
화면을 띄울 수 없는 환경(디스플레이 없는 서버 등)에서는 건너뛴다.
"""

from pathlib import Path

import pytest
from tk_helpers import find_button

from payslip.core.pipeline import Preview
from payslip.core.roster import MatchedEmployee, RosterMatch
from payslip.core.workbook import SheetSelection
from payslip.ui import preview as preview_module
from payslip.ui.existing import ExistingChoice
from payslip.ui.preview import PreviewFrame

KIM_1 = MatchedEmployee("김민지", "0000001", name="김민지", needs_phone_suffix=True)
KIM_2 = MatchedEmployee("김민지(2)", "0000002", name="김민지", needs_phone_suffix=True)
KIM_3 = MatchedEmployee("김민지(3)", "0000003", name="김민지", name_suffix="980101")
LEE = MatchedEmployee("이영희", "0000004")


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
        pay_year=2026,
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

    assert frame.output_dir == tmp_path / "2026년 9월 급여명세서"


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


# ── 이름 찾기 ────────────────────────────────────


def test_search_shows_only_matching_and_keeps_selection(root):
    frame = _make_frame(root, [KIM_3, LEE], [])

    frame.search("이영")
    assert frame.shown_sheet_names == ["이영희"]
    assert frame.selected_sheet_names == ["김민지(3)", "이영희"]
    assert frame.selected_text == "2명 중 2명 고름 (안 보이는 1명 포함)"

    frame.search("")
    assert frame.shown_sheet_names == ["김민지(3)", "이영희"]
    assert frame.selected_sheet_names == ["김민지(3)", "이영희"]
    assert frame.selected_text == "2명 중 2명 고름"


def test_search_then_deselect_removes_that_employee_only(root):
    frame = _make_frame(root, [KIM_3, LEE], [])

    frame.search("이영희")
    frame._employee_list.selection_clear(0)
    frame.search("")

    assert frame.selected_sheet_names == ["김민지(3)"]


def test_search_buttons_change_only_found_employees(root):
    frame = _make_frame(root, [KIM_3, LEE], [])
    find_button(frame, "모두 빼기").invoke()

    frame.search("이영희")
    find_button(frame, "찾은 직원 고르기").invoke()
    frame.search("김")
    find_button(frame, "찾은 직원 빼기").invoke()

    assert frame.selected_sheet_names == ["이영희"]


def test_search_picks_from_several_searches_generate_in_sheet_order(root):
    received: list[list[MatchedEmployee]] = []
    frame = _make_frame(root, [KIM_3, LEE], received)
    frame.clear_all()

    for name in ("이영희", "김민지"):
        frame.search(name)
        frame.select_all()
    frame._start()

    assert received == [[KIM_3, LEE]]


def test_search_without_match_points_to_problem_list(root):
    frame = _make_frame(root, [LEE], [])

    frame.search("없는사람")
    assert frame.shown_sheet_names == []
    assert frame.list_hint == preview_module.NOT_FOUND_TEXT

    frame.search("")
    assert frame.list_hint == preview_module.EMPLOYEE_LIST_HINT


# ── 지난번 저장 위치 ─────────────────────────────


def test_remembered_base_dir_used_and_noted(root, tmp_path):
    frame = _make_frame(root, [LEE], [], remembered_base_dir=tmp_path)

    assert frame.output_dir == tmp_path / "2026년 10월 급여명세서"
    assert frame.base_dir_note == preview_module.REMEMBERED_BASE_DIR_NOTE


def test_retry_base_dir_wins_over_remembered_without_note(root, tmp_path):
    frame = _make_frame(
        root, [LEE], [], base_dir=tmp_path / "지난 결과", remembered_base_dir=tmp_path
    )

    assert frame.output_dir == tmp_path / "지난 결과" / "2026년 10월 급여명세서"
    assert frame.base_dir_note == ""


def test_changing_base_dir_hides_remembered_note(root, tmp_path, monkeypatch):
    monkeypatch.setattr(
        preview_module.filedialog, "askdirectory", lambda **kwargs: str(tmp_path / "새 위치")
    )
    frame = _make_frame(root, [LEE], [], remembered_base_dir=tmp_path)

    frame._choose_base_dir()

    assert frame.output_dir == tmp_path / "새 위치" / "2026년 10월 급여명세서"
    assert frame.base_dir_note == ""


def test_no_remembered_base_dir_uses_workbook_folder(root):
    frame = _make_frame(root, [LEE], [])

    assert frame.output_dir == Path("2026년 10월 급여명세서")
    assert frame.base_dir_note == ""


# ── 이미 만들어진 PDF ────────────────────────────

PARK = MatchedEmployee("박민수", "0000005")


def _start_with_existing(root, tmp_path, monkeypatch, existing_names, choice):
    """existing_names의 PDF가 이미 있는 폴더에서 시작한다. (물은 개수들, 생성에 넘긴 값들)"""
    output_dir = tmp_path / "2026년 10월 급여명세서"
    output_dir.mkdir()
    for name in existing_names:
        (output_dir / f"10월 급여명세서({name}).pdf").write_bytes(b"old")
    asked: list[tuple[int, int]] = []
    generated: list[tuple] = []

    def fake_ask(parent, existing_count, new_count):
        asked.append((existing_count, new_count))
        return choice

    monkeypatch.setattr(preview_module, "ask_existing_payslips", fake_ask)
    frame = _make_frame(root, [LEE, PARK], [], base_dir=tmp_path)
    frame._on_generate = lambda employees, month, folder, *rest: generated.append(
        ([e.sheet_name for e in employees], *rest)
    )
    frame._start()
    return asked, generated


def test_start_without_existing_pdf_does_not_ask(root, tmp_path, monkeypatch):
    asked, generated = _start_with_existing(root, tmp_path, monkeypatch, [], None)

    assert asked == []
    assert generated == [(["이영희", "박민수"], frozenset(), 0)]


def test_start_keep_existing_skips_those_employees(root, tmp_path, monkeypatch):
    asked, generated = _start_with_existing(
        root, tmp_path, monkeypatch, ["이영희"], ExistingChoice.KEEP
    )

    assert asked == [(1, 1)]
    assert generated == [(["박민수"], frozenset(), 1)]


def test_start_replace_existing_makes_everyone(root, tmp_path, monkeypatch):
    _, generated = _start_with_existing(
        root, tmp_path, monkeypatch, ["이영희"], ExistingChoice.REPLACE
    )

    assert generated == [(["이영희", "박민수"], frozenset({"이영희"}), 0)]


def test_start_cancel_existing_question_does_not_generate(root, tmp_path, monkeypatch):
    _, generated = _start_with_existing(root, tmp_path, monkeypatch, ["이영희"], None)

    assert generated == []


def test_start_keep_when_everyone_exists_explains_and_stays(root, tmp_path, monkeypatch):
    shown: list[str] = []
    monkeypatch.setattr(
        preview_module.messagebox,
        "showinfo",
        lambda title, message, **kwargs: shown.append(message),
    )

    asked, generated = _start_with_existing(
        root, tmp_path, monkeypatch, ["이영희", "박민수"], ExistingChoice.KEEP
    )

    assert asked == [(2, 0)]
    assert generated == []
    assert shown == [preview_module.NOTHING_TO_MAKE_TEXT]


# ── 귀속연도 ─────────────────────────────────────


def test_year_from_filename_has_no_note(root):
    frame = _make_frame(root, [LEE], [])

    assert frame.pay_year == 2026
    assert frame.period_note == ""


def test_year_missing_in_filename_is_filled_and_noted(root, monkeypatch):
    monkeypatch.setattr(preview_module, "latest_pay_year", lambda month, today: 2031)
    preview = Preview(
        workbook_path=Path("10월 급여대장.xlsx"),
        sheets=SheetSelection(("이영희",), ()),
        roster_match=RosterMatch((LEE,), (), (), ()),
        pay_period=10,
    )
    frame = PreviewFrame(root, preview, on_back=lambda: None, on_generate=lambda *args: None)

    assert frame.output_dir == Path("2031년 10월 급여명세서")
    assert "2031년으로 채웠습니다" in frame.period_note


def test_changing_year_changes_output_dir(root, tmp_path):
    frame = _make_frame(root, [LEE], [], base_dir=tmp_path)

    frame._pay_year_text.set("2027")

    assert frame.output_dir == tmp_path / "2027년 10월 급여명세서"


def test_start_invalid_year_warns_and_does_not_generate(root, warnings):
    received: list[list[MatchedEmployee]] = []
    frame = _make_frame(root, [LEE], received)
    frame._pay_year_text.set("26")

    frame._start()

    assert received == []
    assert "네 자리" in warnings[0]


def test_next_year_same_month_does_not_ask_about_last_year_pdf(root, tmp_path, monkeypatch):
    """올해 10월 PDF가 있어도 다음 해 10월은 다른 폴더라 묻지도 바꾸지도 않는다."""
    old = tmp_path / "2026년 10월 급여명세서" / "10월 급여명세서(이영희).pdf"
    old.parent.mkdir()
    old.write_bytes(b"old")
    asked: list[tuple] = []
    monkeypatch.setattr(preview_module, "ask_existing_payslips", lambda *args: asked.append(args))
    received: list[list[MatchedEmployee]] = []
    frame = _make_frame(root, [LEE], received, base_dir=tmp_path, pay_year=2027)

    frame._start()

    assert asked == []
    assert received == [[LEE]]

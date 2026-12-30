"""ui/messages.py 테스트. 화면 없이 문구만 확인한다."""

from pathlib import Path

import pytest

from payslip.core.pipeline import Failure, Preview, Report
from payslip.core.roster import MatchedEmployee, RosterMatch
from payslip.core.workbook import SheetSelection
from payslip.ui.messages import (
    estimate_seconds_left,
    format_done_title,
    format_employee_line,
    format_existing_choices,
    format_existing_question,
    format_phone_prompt,
    format_preview_summary,
    format_problem_lines,
    format_progress,
    format_progress_title,
    format_reload_note,
    format_report_summary,
    format_time_left,
)


def make_preview(
    matched=("김철수",), missing=(), duplicated=(), invalid=(), excluded=("요약",)
) -> Preview:
    employee_sheets = tuple(matched) + tuple(missing) + tuple(duplicated) + tuple(invalid)
    return Preview(
        workbook_path=Path("급여대장.xlsx"),
        sheets=SheetSelection(employee_sheets, tuple(excluded)),
        roster_match=RosterMatch(
            tuple(MatchedEmployee(name, "0000001") for name in matched),
            tuple(missing),
            tuple(duplicated),
            tuple(invalid),
        ),
        pay_period=10,
        pay_year=2026,
    )


def test_format_preview_summary_no_problems_omits_problem_count():
    summary = format_preview_summary(make_preview(matched=("김철수", "이영희")))

    assert summary == "직원 시트 2개 · 명부와 일치 2명"


def test_format_preview_summary_with_problems_shows_problem_count():
    preview = make_preview(missing=("박민수",), duplicated=("최지우",), invalid=("정우성",))

    assert format_preview_summary(preview).endswith("확인 필요 3명")


def test_format_problem_lines_each_problem_has_reason():
    preview = make_preview(missing=("박민수",), duplicated=("최지우",), invalid=("정우성",))

    assert format_problem_lines(preview) == [
        "명부에 없음: 박민수",
        "명부에 같은 이름이 여러 명인데 시트의 사번으로 구분하지 못함: 최지우",
        "주민번호 형식 확인 필요: 정우성",
        "직원이 아니라서 제외한 시트: 요약",
    ]


def test_format_problem_lines_shared_sheets_listed_and_counted():
    base = make_preview(matched=(), excluded=())
    preview = Preview(
        base.workbook_path,
        SheetSelection(("김민지", "김 민지"), ()),
        RosterMatch((), (), (), (), ("김민지", "김 민지")),
        10,
    )

    assert format_problem_lines(preview) == [
        "명부의 같은 사람에게 시트가 여러 개 짝지어짐(시트 이름·사번 확인 필요): 김민지",
        "명부의 같은 사람에게 시트가 여러 개 짝지어짐(시트 이름·사번 확인 필요): 김 민지",
    ]
    assert format_preview_summary(preview).endswith("확인 필요 2명")


def test_format_problem_lines_nothing_to_report_returns_empty():
    assert format_problem_lines(make_preview(excluded=())) == []


def test_format_problem_lines_never_contains_password():
    lines = format_problem_lines(make_preview(missing=("박민수",)))

    assert not any("0000001" in line for line in lines)


def test_format_problem_lines_phone_needed_lists_sheets():
    preview = make_preview(matched=())
    phone_needed = MatchedEmployee("김민지(2)", "0000002", name="김민지", needs_phone_suffix=True)
    preview = Preview(
        preview.workbook_path,
        preview.sheets,
        RosterMatch((phone_needed,), (), (), ()),
        10,
    )

    lines = format_problem_lines(preview)

    assert any("휴대폰번호 뒤 4자리" in line and "김민지(2)" in line for line in lines)


def test_format_employee_line_by_kind():
    assert format_employee_line(MatchedEmployee("김철수", "0000001")) == "김철수"
    assert (
        format_employee_line(
            MatchedEmployee("김민지(2)", "0000001", name="김민지", name_suffix="980101")
        )
        == "김민지(2)  → 김민지_980101"
    )
    assert format_employee_line(
        MatchedEmployee("김민지", "0000001", name="김민지", needs_phone_suffix=True)
    ).endswith("휴대폰번호 뒤 4자리 입력 필요")


def test_format_phone_prompt_shows_employee_id_but_not_password():
    employee = MatchedEmployee(
        "김민지", "0000001", name="김민지", needs_phone_suffix=True, employee_id="1023"
    )

    prompt = format_phone_prompt(employee)

    assert "김민지 (사번 1023)" in prompt
    assert "0000001" not in prompt


def test_format_progress_running_shows_position_and_name():
    assert format_progress(0, 3, "김철수") == "1/3  김철수 급여명세서를 만드는 중…"


def test_format_progress_finished_shows_total():
    assert format_progress(3, 3, None) == "3명 모두 처리했습니다."


def test_format_report_summary_with_failures_shows_both_counts():
    report = Report((Path("a.pdf"),), (Failure("박민수", "이유"),))

    assert format_report_summary(report) == (
        "1명의 급여명세서를 만들었습니다.  1명은 만들지 못했습니다."
    )


def test_format_report_summary_all_succeeded_shows_success_only():
    assert format_report_summary(Report((Path("a.pdf"),), ())) == "1명의 급여명세서를 만들었습니다."


def test_format_report_summary_stopped_counts_not_started_separately():
    report = Report(
        (Path("a.pdf"),),
        (
            Failure("박민수", "이유"),
            Failure("이영희", "멈춰서 만들지 않았습니다.", stopped=True),
            Failure("최지우", "멈춰서 만들지 않았습니다.", stopped=True),
        ),
        stopped=True,
    )

    assert format_report_summary(report) == (
        "1명의 급여명세서를 만들었습니다.  1명은 만들지 못했습니다."
        "  멈춰서 2명은 만들지 않았습니다."
    )


def test_format_report_summary_stopped_without_failures():
    report = Report(
        (), (Failure("이영희", "멈춰서 만들지 않았습니다.", stopped=True),), stopped=True
    )

    assert format_report_summary(report) == (
        "0명의 급여명세서를 만들었습니다.  멈춰서 1명은 만들지 않았습니다."
    )


# ── 남은 시간 ─────────────────────────────────────


def test_estimate_seconds_left_needs_one_finished_employee():
    assert estimate_seconds_left([], 5) is None
    assert estimate_seconds_left([0.0], 5) is None


def test_estimate_seconds_left_after_first_uses_its_time():
    assert estimate_seconds_left([0.0, 10.0], 5) == 40.0


def test_estimate_seconds_left_skips_first_employee_startup_time():
    # 첫 직원은 Excel을 띄우느라 30초, 그 뒤로는 한 명에 4초
    assert estimate_seconds_left([0.0, 30.0, 34.0, 38.0], 10) == 4.0 * 7


def test_estimate_seconds_left_batches_count_first_employee():
    # 8명씩 묶으면 묶음의 첫 직원에 16초가 몰리고 나머지는 거의 바로 끝난다
    first_batch = [0.0] + [16.0 + 0.01 * i for i in range(8)]
    second_batch = [32.0 + 0.01 * i for i in range(8)]

    assert estimate_seconds_left(first_batch, 24) == pytest.approx(32, abs=1)
    assert estimate_seconds_left(first_batch + second_batch, 24) == pytest.approx(16, abs=1)


def test_estimate_seconds_left_finished_is_none():
    assert estimate_seconds_left([0.0, 1.0, 2.0], 2) is None


@pytest.mark.parametrize(
    ("seconds", "text"),
    [
        (0, "1분 안에 끝납니다."),
        (59.9, "1분 안에 끝납니다."),
        (60, "약 1분 남았습니다."),
        (61, "약 2분 남았습니다."),
        (3540, "약 59분 남았습니다."),
        (3599, "약 1시간 남았습니다."),
        (3600, "약 1시간 남았습니다."),
        (3601, "약 1시간 1분 남았습니다."),
        (2 * 3600 + 30 * 60, "약 2시간 30분 남았습니다."),
    ],
)
def test_format_time_left_rounds_up_to_minutes(seconds, text):
    assert format_time_left(seconds) == text


def test_format_report_summary_counts_kept_files():
    summary = format_report_summary(Report((Path("a.pdf"),), (), kept_count=3))

    assert summary == "1명의 급여명세서를 만들었습니다.  이미 있던 3명은 건너뛰었습니다."


def test_format_existing_question_and_choices():
    assert "PDF 파일이 3개 있습니다" in format_existing_question(3)
    keep, replace = format_existing_choices(3, 2)
    assert "나머지 2명만" in keep
    assert "되돌릴 수 없습니다" in replace
    assert "새로 만들지 않습니다" in format_existing_choices(3, 0)[0]


def test_format_progress_title_puts_count_first():
    assert format_progress_title(3, 50, "급여명세서") == "3/50 만드는 중 - 급여명세서"


@pytest.mark.parametrize(
    ("report", "expected"),
    [
        (Report((Path("a.pdf"),), ()), "완료 - 제목"),
        (Report((), (Failure("이영희", "이유"),)), "확인 필요 - 제목"),
        (Report((), (Failure("이영희", "이유", stopped=True),), stopped=True), "멈춤 - 제목"),
        (None, "확인 필요 - 제목"),  # 오류로 끝내지 못함
    ],
)
def test_format_done_title_tells_result(report, expected):
    assert format_done_title(report, "제목") == expected


@pytest.mark.parametrize(
    ("before", "after", "expected"),
    [(3, 1, "3명에서 1명으로"), (2, 2, "저장했는지 확인"), (0, 0, "다시 읽었습니다.")],
)
def test_format_reload_note_tells_what_changed(before, after, expected):
    assert expected in format_reload_note(before, after)


def _preview_with(match: RosterMatch) -> Preview:
    return Preview(
        workbook_path=Path("10월.xlsx"),
        sheets=SheetSelection((), ()),
        roster_match=match,
        pay_period=10,
    )


def test_format_problem_lines_other_name_inside_sheet_comes_first():
    match = RosterMatch((), ("박민수",), (), (), mismatched=(("이영희", "김철수"),))

    assert format_problem_lines(_preview_with(match)) == [
        "시트 안의 이름이 다름(다른 직원의 내용일 수 있음): 이영희 시트에 '김철수'",
        "명부에 없음: 박민수",
    ]


@pytest.mark.parametrize(
    ("matched_count", "unverified_count", "expected"),
    [
        (3, 3, "확인해 주세요: 모든 직원"),
        (3, 1, "확인해 주세요: 직원0"),
        (20, 12, "직원9 외 2명"),
    ],
)
def test_format_problem_lines_unverified_names_are_shortened(
    matched_count, unverified_count, expected
):
    names = tuple(f"직원{index}" for index in range(matched_count))
    match = RosterMatch(
        tuple(MatchedEmployee(name, "0000001") for name in names),
        (),
        (),
        (),
        unverified=names[:unverified_count],
    )

    (line,) = format_problem_lines(_preview_with(match))

    assert line.endswith(expected)


def test_format_problem_lines_employees_without_sheet_are_all_listed_last():
    names = tuple((f"직원{index}", None) for index in range(12))
    match = RosterMatch((), ("박민수",), (), (), without_sheet=(*names, ("김민지", "2048")))
    preview = _preview_with(match)

    first, last = format_problem_lines(preview)

    assert first == "명부에 없음: 박민수"
    assert last.startswith("명부에는 있지만 급여대장에 시트가 없는 직원 13명")
    assert all(name in last for name, _ in names)
    assert last.endswith("김민지 (사번 2048)")
    assert format_preview_summary(preview).endswith("확인 필요 1명")  # 막는 문제로 세지 않는다

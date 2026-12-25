"""ui/app.py 테스트. 실제 창을 숨긴 채로 화면 전환과 백그라운드 생성을 끝까지 돌려 본다.

화면을 띄울 수 없는 환경(디스플레이 없는 서버 등)에서는 건너뛴다.
"""

import gc
import threading
import time

import pytest
from make_fixtures import (
    FAKE_FILE_PASSWORD,
    create_payroll_workbook,
    create_roster_workbook,
    encrypt_workbook,
    fake_roster_rows,
    write_blank_pdf,
)
from tk_helpers import find_button, make_hidden_root

from payslip.converters.base import ConversionError
from payslip.core import diagnostics
from payslip.core.pipeline import Report
from payslip.core.roster import MatchedEmployee
from payslip.core.settings import LastSettings, save_settings
from payslip.ui import app as app_module
from payslip.ui.app import App
from payslip.ui.drop_zone import FileSelectFrame, FileSelection
from payslip.ui.preview import PreviewFrame
from payslip.ui.result import ResultFrame
from payslip.ui.theme import CURRENT_STEP, STEP


class BlankPdfConverter:
    created: list["BlankPdfConverter"] = []

    def __init__(self):
        self.closed = False
        self.workbook_paths = []
        BlankPdfConverter.created.append(self)

    def prepare(self, workbook_path, sheet_names):
        pass

    def convert(self, workbook_path, sheet_name, output_path):
        self.workbook_paths.append(workbook_path)
        write_blank_pdf(output_path)

    def close(self):
        self.closed = True


class FailOnceConverter(BlankPdfConverter):
    """처음 만든 변환기만 fail_on 시트에서 실패한다. (담당자가 급여대장을 고친 뒤를 흉내 낸다)"""

    fail_on = {"이영희"}

    def convert(self, workbook_path, sheet_name, output_path):
        if sheet_name in self.fail_on and len(BlankPdfConverter.created) == 1:
            raise ConversionError("인쇄 영역이 비어 있습니다")
        super().convert(workbook_path, sheet_name, output_path)


@pytest.fixture
def root():
    window = make_hidden_root()
    # 테스트는 mainloop 없이 update()로 화면을 돌린다. 이때 생성 스레드에서 가비지 수집이 일어나
    # 지워진 화면의 tkinter 변수를 정리하면, 그 스레드가 화면 스레드를 기다리며 몇 초씩 멈춘다.
    # 그래서 테스트 동안에는 자동 가비지 수집을 끄고, 끝난 뒤 화면 스레드에서 정리한다.
    gc.disable()
    yield window
    window.destroy()
    gc.enable()
    gc.collect()


def wait_until(root, condition, timeout=5.0):
    deadline = time.monotonic() + timeout
    while not condition():
        if time.monotonic() > deadline:
            raise AssertionError("시간 안에 화면이 바뀌지 않았습니다.")
        root.update()
        time.sleep(0.01)


def test_app_starts_on_file_select_screen(root):
    app = App(root, converter_factory=BlankPdfConverter)

    assert isinstance(app.current_frame, FileSelectFrame)


def test_app_masthead_marks_current_step(root, tmp_path):
    app = App(root, converter_factory=BlankPdfConverter)
    assert app.current_step == 0
    assert app._step_labels[0].cget("style") == CURRENT_STEP

    app.show_result(Report((), ()), tmp_path)

    assert app.current_step == 3
    styles = [str(label.cget("style")) for label in app._step_labels]
    assert styles == [STEP, STEP, STEP, CURRENT_STEP]


def test_app_full_flow_creates_payslips_and_shows_result(root, tmp_path):
    workbook = create_payroll_workbook(
        tmp_path / "2026년 10월 급여대장.xlsx", roster_rows=fake_roster_rows()
    )
    output_dir = tmp_path / "2026년 10월 급여명세서"
    app = App(root, converter_factory=BlankPdfConverter)

    app.show_preview(FileSelection(workbook, workbook, "직원명부"))
    assert isinstance(app.current_frame, PreviewFrame)

    app.start_generate([MatchedEmployee("김철수", "0000001")], 10, output_dir)
    wait_until(root, lambda: isinstance(app.current_frame, ResultFrame))

    assert [path.name for path in output_dir.iterdir()] == ["10월 급여명세서(김철수).pdf"]
    assert BlankPdfConverter.created[-1].closed


def test_app_encrypted_workbook_converts_from_deleted_temp_copy(root, tmp_path):
    plain = create_payroll_workbook(tmp_path / "원본.xlsx", roster_rows=fake_roster_rows())
    workbook = encrypt_workbook(plain, tmp_path / "2026년 10월 급여대장.xlsx")
    output_dir = tmp_path / "2026년 10월 급여명세서"
    app = App(root, converter_factory=BlankPdfConverter)

    app.show_preview(
        FileSelection(workbook, workbook, "직원명부", workbook_password=FAKE_FILE_PASSWORD)
    )
    assert isinstance(app.current_frame, PreviewFrame)
    app.start_generate([MatchedEmployee("김철수", "0000001")], 10, output_dir)
    wait_until(root, lambda: isinstance(app.current_frame, ResultFrame))

    converter = BlankPdfConverter.created[-1]
    used_copy = converter.workbook_paths[0]
    assert used_copy != workbook  # 원본이 아니라 푼 사본으로 변환했다
    assert not used_copy.exists()  # 끝난 뒤 사본은 지웠다
    assert converter.closed
    assert [path.name for path in output_dir.iterdir()] == ["10월 급여명세서(김철수).pdf"]


def test_app_close_blocked_while_generating_then_allowed(root, tmp_path, monkeypatch):
    workbook = create_payroll_workbook(
        tmp_path / "2026년 10월 급여대장.xlsx", roster_rows=fake_roster_rows()
    )
    shown: list[str] = []
    monkeypatch.setattr(
        app_module.messagebox, "showinfo", lambda title, *args, **kwargs: shown.append(title)
    )
    destroyed: list[bool] = []
    app = App(root, converter_factory=BlankPdfConverter)
    monkeypatch.setattr(root, "destroy", lambda: destroyed.append(True))

    app.show_preview(FileSelection(workbook, workbook, "직원명부"))
    app.start_generate([MatchedEmployee("김철수", "0000001")], 10, tmp_path / "out")
    app.request_close()  # 만드는 중

    assert shown == ["아직 만드는 중입니다"]
    assert destroyed == []

    wait_until(root, lambda: isinstance(app.current_frame, ResultFrame))
    app.request_close()  # 끝난 뒤

    assert not app.is_generating
    assert destroyed == [True]


def test_app_retry_failed_preselects_failed_employees_and_keeps_output_dir(root, tmp_path):
    workbook = create_payroll_workbook(
        tmp_path / "2026년 10월 급여대장.xlsx", roster_rows=fake_roster_rows()
    )
    output_dir = tmp_path / "다른 위치" / "2026년 9월 급여명세서"
    BlankPdfConverter.created.clear()
    app = App(root, converter_factory=FailOnceConverter)

    app.show_preview(FileSelection(workbook, workbook, "직원명부"))
    employees = list(app.current_frame.preview.roster_match.matched)
    app.start_generate(employees, 9, output_dir)
    wait_until(root, lambda: isinstance(app.current_frame, ResultFrame))

    app.retry_failed(app.current_frame.report)

    frame = app.current_frame
    assert isinstance(frame, PreviewFrame)
    assert frame.selected_sheet_names == ["이영희"]
    assert frame.output_dir == output_dir  # 귀속월·저장 위치를 이어 쓴다

    frame._start()
    wait_until(root, lambda: isinstance(app.current_frame, ResultFrame))
    assert app.current_frame.report.failed == ()
    assert sorted(path.name for path in output_dir.iterdir()) == [
        "9월 급여명세서(김철수).pdf",
        "9월 급여명세서(박민수).pdf",
        "9월 급여명세서(이영희).pdf",
    ]


class WaitingConverter(BlankPdfConverter):
    """첫 직원을 변환하다가 release가 켜질 때까지 기다린다. (멈추기를 누를 틈을 만든다)"""

    started = threading.Event()
    release = threading.Event()

    def convert(self, workbook_path, sheet_name, output_path):
        WaitingConverter.started.set()
        WaitingConverter.release.wait(timeout=5)
        super().convert(workbook_path, sheet_name, output_path)


def test_app_stop_finishes_current_employee_then_resume_makes_the_rest(root, tmp_path):
    workbook = create_payroll_workbook(
        tmp_path / "2026년 10월 급여대장.xlsx", roster_rows=fake_roster_rows()
    )
    output_dir = (
        tmp_path / "2026년 10월 급여명세서"
    )  # 이어서 만들 때 귀속월로 같은 폴더를 다시 만든다
    WaitingConverter.started.clear()
    WaitingConverter.release.clear()
    app = App(root, converter_factory=WaitingConverter)

    app.show_preview(FileSelection(workbook, workbook, "직원명부"))
    employees = list(app.current_frame.preview.roster_match.matched)
    app.start_generate(employees, 10, output_dir)
    wait_until(root, WaitingConverter.started.is_set)
    app.request_stop()  # 첫 직원을 만드는 중에 멈춘다
    WaitingConverter.release.set()
    wait_until(root, lambda: isinstance(app.current_frame, ResultFrame))

    report = app.current_frame.report
    assert report.stopped
    assert not app.is_generating
    assert len(report.succeeded) == 1  # 만들던 직원은 끝까지 만든다
    assert all(failure.stopped for failure in report.failed)
    assert len(report.failed) == len(employees) - 1

    app.retry_failed(report)  # '남은 직원 이어서 만들기'
    frame = app.current_frame
    assert isinstance(frame, PreviewFrame)
    assert sorted(frame.selected_sheet_names) == sorted(f.sheet_name for f in report.failed)
    frame._start()
    wait_until(root, lambda: isinstance(app.current_frame, ResultFrame))
    assert not app.current_frame.report.stopped
    assert app.current_frame.report.failed == ()
    assert len(list(output_dir.iterdir())) == len(employees)


def test_app_request_stop_outside_generation_does_nothing(root):
    app = App(root, converter_factory=BlankPdfConverter)

    app.request_stop()

    assert isinstance(app.current_frame, FileSelectFrame)


# ── 지난번에 고른 위치 기억 ──────────────────────


def test_app_without_settings_path_remembers_nothing_on_disk(root, tmp_path):
    workbook = create_payroll_workbook(tmp_path / "급여대장.xlsx", roster_rows=fake_roster_rows())
    app = App(root, converter_factory=BlankPdfConverter)

    app.show_preview(FileSelection(workbook, workbook, "직원명부"))

    assert app.settings.roster_sheet == "직원명부"  # 이번 실행 동안만 기억한다
    assert sorted(p.name for p in tmp_path.iterdir()) == ["급여대장.xlsx"]


def test_app_saves_locations_and_next_run_prefills_them(root, tmp_path):
    settings_path = tmp_path / "설정" / "settings.json"
    workbook = encrypt_workbook(
        create_payroll_workbook(tmp_path / "원본.xlsx", roster_rows=fake_roster_rows()),
        tmp_path / "2026년 10월 급여대장.xlsx",
    )
    output_base = tmp_path / "결과"
    output_base.mkdir()
    app = App(root, converter_factory=BlankPdfConverter, settings_path=settings_path)

    app.show_preview(
        FileSelection(
            workbook,
            workbook,
            "직원명부",
            workbook_password=FAKE_FILE_PASSWORD,
            roster_password=FAKE_FILE_PASSWORD,
        )
    )
    app.start_generate(
        [MatchedEmployee("김철수", "0000001")], 10, output_base / "2026년 10월 급여명세서"
    )
    wait_until(root, lambda: isinstance(app.current_frame, ResultFrame))

    saved = settings_path.read_text(encoding="utf-8")
    assert FAKE_FILE_PASSWORD not in saved
    assert "0000001" not in saved
    assert "김철수" not in saved

    again = App(root, converter_factory=BlankPdfConverter, settings_path=settings_path)
    assert again.settings.workbook_dir == tmp_path
    assert again.settings.roster_sheet == "직원명부"
    assert not again.settings.is_roster_separate
    assert again.settings.output_base_dir == output_base
    assert again.current_frame.is_showing_remembered

    again.show_preview(
        FileSelection(
            workbook,
            workbook,
            "직원명부",
            workbook_password=FAKE_FILE_PASSWORD,
            roster_password=FAKE_FILE_PASSWORD,
        )
    )
    assert again.current_frame.output_dir == output_base / "2026년 10월 급여명세서"


def test_app_separate_roster_remembered_and_inside_sheet_kept(root, tmp_path):
    settings_path = tmp_path / "settings.json"
    workbook = create_payroll_workbook(tmp_path / "급여대장.xlsx", roster_rows=fake_roster_rows())
    roster = tmp_path / "명부.xlsx"
    create_roster_workbook(roster, fake_roster_rows())
    app = App(root, converter_factory=BlankPdfConverter, settings_path=settings_path)
    app.show_preview(FileSelection(workbook, workbook, "직원명부"))

    app.show_file_select()
    app.show_preview(FileSelection(workbook, roster, None))

    assert app.settings.is_roster_separate
    assert app.settings.roster_path == roster
    assert app.settings.roster_sheet == "직원명부"  # 다시 급여대장 안 명부로 돌아갈 때 쓴다


def test_app_forget_settings_deletes_file(root, tmp_path):
    settings_path = tmp_path / "settings.json"
    workbook = create_payroll_workbook(tmp_path / "급여대장.xlsx", roster_rows=fake_roster_rows())
    app = App(root, converter_factory=BlankPdfConverter, settings_path=settings_path)
    app.show_preview(FileSelection(workbook, workbook, "직원명부"))
    app.show_file_select()

    app.current_frame.forget_remembered()

    assert app.settings.is_empty
    assert not settings_path.exists()


def test_app_remembered_output_dir_that_vanished_falls_back_to_workbook_folder(root, tmp_path):
    settings_path = tmp_path / "settings.json"
    save_settings(settings_path, LastSettings(output_base_dir=tmp_path / "지운 폴더"))
    workbook = create_payroll_workbook(
        tmp_path / "2026년 10월 급여대장.xlsx", roster_rows=fake_roster_rows()
    )
    app = App(root, converter_factory=BlankPdfConverter, settings_path=settings_path)

    app.show_preview(FileSelection(workbook, workbook, "직원명부"))

    assert app.current_frame.output_dir == tmp_path / "2026년 10월 급여명세서"
    assert app.current_frame.base_dir_note == ""


def test_set_window_icon_keeps_program_icons(root):
    icons = app_module._set_window_icon(root)

    assert [(icon.width(), icon.height()) for icon in icons] == [(32, 32), (64, 64)]


def test_set_window_icon_failure_keeps_program_running(root, monkeypatch):
    def fail(*args):
        raise app_module.tk.TclError("아이콘을 지원하지 않음")

    monkeypatch.setattr(root, "iconphoto", fail)

    assert app_module._set_window_icon(root) == []


def test_unexpected_ui_error_is_logged_and_offers_log(root, tmp_path, monkeypatch):
    log = diagnostics.DiagnosticLog()
    previous = diagnostics.current_log()
    diagnostics._set_current(log)
    offered: list[str] = []
    monkeypatch.setattr(
        app_module, "show_error_and_offer_log", lambda parent, title, message: offered.append(title)
    )
    app = App(root, settings_path=tmp_path / "settings.json")
    try:
        raise KeyError("김철수")
    except KeyError as error:
        try:
            app.report_unexpected_error(KeyError, error, error.__traceback__)
        finally:
            diagnostics._set_current(previous)

    assert offered == ["문제가 생겼습니다"]
    assert "화면 처리 중 오류: KeyError" in log.text()
    assert "김철수" not in log.text()
    assert "화면: 파일 선택" in log.text()


@pytest.mark.parametrize("is_replacing", [True, False])
def test_app_same_month_again_replaces_or_keeps_existing(root, tmp_path, monkeypatch, is_replacing):
    from payslip.ui import preview as preview_module
    from payslip.ui.existing import ExistingChoice

    workbook = create_payroll_workbook(
        tmp_path / "2026년 10월 급여대장.xlsx", roster_rows=fake_roster_rows()
    )
    output_dir = tmp_path / "2026년 10월 급여명세서"
    output_dir.mkdir()
    old = output_dir / "10월 급여명세서(김철수).pdf"
    old.write_bytes(b"old")
    choice = ExistingChoice.REPLACE if is_replacing else ExistingChoice.KEEP
    monkeypatch.setattr(preview_module, "ask_existing_payslips", lambda *args: choice)
    app = App(root, converter_factory=BlankPdfConverter)
    app.show_preview(FileSelection(workbook, workbook, "직원명부"))

    app.current_frame.default_action()
    wait_until(root, lambda: isinstance(app.current_frame, ResultFrame))

    report = app.current_frame.report
    assert report.failed == ()
    assert len(report.succeeded) == (3 if is_replacing else 2)
    assert report.kept_count == (0 if is_replacing else 1)
    assert (old.read_bytes() == b"old") is not is_replacing


def test_app_retry_keeps_corrected_year(root, tmp_path):
    """담당자가 고친 연도를 '실패한 직원만 다시 만들기'에서도 이어 쓴다."""
    workbook = create_payroll_workbook(
        tmp_path / "2026년 10월 급여대장.xlsx", roster_rows=fake_roster_rows()
    )
    BlankPdfConverter.created.clear()
    app = App(root, converter_factory=FailOnceConverter)
    app.show_preview(FileSelection(workbook, workbook, "직원명부"))
    app.current_frame._pay_year_text.set("2025")
    app.current_frame.default_action()
    wait_until(root, lambda: isinstance(app.current_frame, ResultFrame))

    app.retry_failed(app.current_frame.report)

    assert app.current_frame.output_dir == tmp_path / "2025년 10월 급여명세서"


# ── 완료 알림 ────────────────────────────────────


def _start_everyone(app, tmp_path):
    workbook = create_payroll_workbook(
        tmp_path / "2026년 10월 급여대장.xlsx", roster_rows=fake_roster_rows()
    )
    app.show_preview(FileSelection(workbook, workbook, "직원명부"))
    app.current_frame._start()


def test_app_finish_calls_attention_and_titles_until_next_screen(root, tmp_path, attention_calls):
    app = App(root, converter_factory=BlankPdfConverter)
    titles = []
    real_title = root.title
    root.title = lambda *args: titles.extend(args) or real_title(*args)

    _start_everyone(app, tmp_path)
    assert attention_calls == []
    wait_until(root, lambda: isinstance(app.current_frame, ResultFrame))

    assert attention_calls == [root]
    assert any(title.startswith("0/3 만드는 중") for title in titles)
    assert not any("김철수" in title for title in titles)  # 직원 이름은 제목에 넣지 않는다
    assert real_title() == f"완료 - {app_module.WINDOW_TITLE}"

    app.show_file_select()
    assert real_title() == app_module.WINDOW_TITLE


def test_app_generation_error_calls_attention_before_dialog(
    root, tmp_path, monkeypatch, attention_calls
):
    seen = []
    monkeypatch.setattr(
        app_module,
        "show_error_and_offer_log",
        lambda *args: seen.append((len(attention_calls), root.title())),
    )

    def broken_factory():
        raise RuntimeError("변환기 없음")

    app = App(root, converter_factory=broken_factory)
    _start_everyone(app, tmp_path)
    wait_until(root, lambda: isinstance(app.current_frame, FileSelectFrame))

    assert seen == [(1, f"확인 필요 - {app_module.WINDOW_TITLE}")]
    assert root.title() == app_module.WINDOW_TITLE


# ── 파일 선택 유지·다시 읽기 ─────────────────────


def test_app_back_keeps_files_but_restart_clears_them(root, tmp_path):
    workbook = create_payroll_workbook(tmp_path / "급여대장.xlsx", roster_rows=fake_roster_rows())
    app = App(root, converter_factory=BlankPdfConverter)
    app.show_preview(FileSelection(workbook, workbook, "직원명부"))

    app.press_escape()
    assert isinstance(app.current_frame, FileSelectFrame)
    app.press_enter()
    assert isinstance(app.current_frame, PreviewFrame)

    app.show_result(Report((), ()), tmp_path)
    find_button(app.current_frame, "처음으로").invoke()
    app.press_enter()
    assert isinstance(app.current_frame, FileSelectFrame)  # 급여대장이 비어 있어 넘어가지 않는다


def test_app_reload_reads_fixed_roster_and_keeps_choices(root, tmp_path):
    workbook = tmp_path / "2026년 10월 급여대장.xlsx"
    rows = fake_roster_rows()
    create_payroll_workbook(workbook, roster_rows=[row for row in rows if "박민수" not in row])
    app = App(root, converter_factory=BlankPdfConverter)
    app.show_preview(FileSelection(workbook, workbook, "직원명부"))
    frame = app.current_frame
    assert frame.selected_sheet_names == ["김철수", "이영희"]
    frame.search("김철수")
    frame.clear_all()  # 김철수는 뺀다
    frame._pay_period_text.set("9")
    frame._base_dir = tmp_path / "다른 위치"

    create_payroll_workbook(workbook, roster_rows=rows)  # 명부에 박민수를 넣어 저장했다
    find_button(frame, "다시 읽기").invoke()

    frame = app.current_frame
    assert frame.selected_sheet_names == ["이영희", "박민수"]
    assert frame.output_dir == tmp_path / "다른 위치" / "2026년 9월 급여명세서"
    assert "1명에서 0명으로" in frame.top_note


def test_app_reload_failure_keeps_current_preview(root, tmp_path, monkeypatch):
    errors = []
    monkeypatch.setattr(
        app_module.messagebox, "showerror", lambda title, *args, **kwargs: errors.append(title)
    )
    workbook = create_payroll_workbook(tmp_path / "급여대장.xlsx", roster_rows=fake_roster_rows())
    app = App(root, converter_factory=BlankPdfConverter)
    app.show_preview(FileSelection(workbook, workbook, "직원명부"))
    frame = app.current_frame
    workbook.unlink()

    app.reload_preview()

    assert app.current_frame is frame
    assert errors == ["파일을 읽을 수 없습니다"]

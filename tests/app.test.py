"""ui/app.py 테스트. 실제 창을 숨긴 채로 화면 전환과 백그라운드 생성을 끝까지 돌려 본다.

화면을 띄울 수 없는 환경(디스플레이 없는 서버 등)에서는 건너뛴다.
"""

import time
import tkinter as tk

import pytest
from make_fixtures import create_payroll_workbook, fake_roster_rows, write_blank_pdf

from payslip.core.roster import MatchedEmployee
from payslip.ui.app import App
from payslip.ui.drop_zone import FileSelectFrame
from payslip.ui.preview import PreviewFrame
from payslip.ui.result import ResultFrame


class BlankPdfConverter:
    def convert(self, workbook_path, sheet_name, output_path):
        write_blank_pdf(output_path)


@pytest.fixture
def root():
    try:
        window = tk.Tk()
    except tk.TclError:
        pytest.skip("화면을 띄울 수 없는 환경입니다.")
    window.withdraw()
    yield window
    window.destroy()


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


def test_app_full_flow_creates_payslips_and_shows_result(root, tmp_path):
    workbook = create_payroll_workbook(
        tmp_path / "2026년 10월 급여대장.xlsx", roster_rows=fake_roster_rows()
    )
    output_dir = tmp_path / "10월 급여명세서"
    app = App(root, converter_factory=BlankPdfConverter)

    app.show_preview(workbook, workbook, "직원명부")
    assert isinstance(app.current_frame, PreviewFrame)

    app.start_generate([MatchedEmployee("김철수", "0000001")], 10, output_dir)
    wait_until(root, lambda: isinstance(app.current_frame, ResultFrame))

    assert [path.name for path in output_dir.iterdir()] == ["10월 급여명세서(김철수).pdf"]

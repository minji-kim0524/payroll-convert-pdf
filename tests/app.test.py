"""ui/app.py 테스트. 실제 창을 숨긴 채로 화면 전환과 백그라운드 생성을 끝까지 돌려 본다.

화면을 띄울 수 없는 환경(디스플레이 없는 서버 등)에서는 건너뛴다.
"""

import gc
import time
import tkinter as tk

import pytest
from make_fixtures import (
    FAKE_FILE_PASSWORD,
    create_payroll_workbook,
    encrypt_workbook,
    fake_roster_rows,
    write_blank_pdf,
)

from payslip.core.roster import MatchedEmployee
from payslip.ui.app import App
from payslip.ui.drop_zone import FileSelectFrame, FileSelection
from payslip.ui.preview import PreviewFrame
from payslip.ui.result import ResultFrame


class BlankPdfConverter:
    created: list["BlankPdfConverter"] = []

    def __init__(self):
        self.closed = False
        self.workbook_paths = []
        BlankPdfConverter.created.append(self)

    def convert(self, workbook_path, sheet_name, output_path):
        self.workbook_paths.append(workbook_path)
        write_blank_pdf(output_path)

    def close(self):
        self.closed = True


@pytest.fixture
def root():
    try:
        window = tk.Tk()
    except tk.TclError:
        pytest.skip("화면을 띄울 수 없는 환경입니다.")
    window.withdraw()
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


def test_app_full_flow_creates_payslips_and_shows_result(root, tmp_path):
    workbook = create_payroll_workbook(
        tmp_path / "2026년 10월 급여대장.xlsx", roster_rows=fake_roster_rows()
    )
    output_dir = tmp_path / "10월 급여명세서"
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
    output_dir = tmp_path / "10월 급여명세서"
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

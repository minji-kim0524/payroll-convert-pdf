"""ui/progress.py 테스트. 진행 화면의 '멈추기' 버튼을 확인한다.

화면을 띄울 수 없는 환경(디스플레이 없는 서버 등)에서는 건너뛴다.
"""

import pytest
from tk_helpers import make_hidden_root

from payslip.ui.messages import STOPPING_TEXT
from payslip.ui.progress import STOP_BUTTON_TEXT, ProgressFrame


@pytest.fixture
def root():
    window = make_hidden_root()
    yield window
    window.destroy()


def _status(frame: ProgressFrame) -> str:
    return frame._status_text.get()


def test_progress_stop_button_calls_once_and_disables(root):
    calls: list[bool] = []
    frame = ProgressFrame(root, total=3, on_stop=lambda: calls.append(True))

    assert frame.stop_button is not None
    assert frame.stop_button.cget("text") == STOP_BUTTON_TEXT
    frame.stop_button.invoke()
    frame.request_stop()  # 두 번 눌러도 한 번만 알린다

    assert calls == [True]
    assert frame.is_stopping
    assert frame.stop_button.instate(["disabled"])
    assert _status(frame) == STOPPING_TEXT


def test_progress_keeps_stopping_text_when_progress_arrives(root):
    frame = ProgressFrame(root, total=3, on_stop=lambda: None)

    frame.request_stop()
    frame.update_progress(1, 3, "이영희")

    assert _status(frame) == STOPPING_TEXT
    assert frame._progress_bar.cget("value") == 1


def test_progress_without_on_stop_has_no_button(root):
    frame = ProgressFrame(root, total=3)

    assert frame.stop_button is None
    frame.request_stop()
    assert not frame.is_stopping


def test_progress_has_no_initial_focus_so_enter_does_not_stop(root):
    frame = ProgressFrame(root, total=3, on_stop=lambda: None)

    assert getattr(frame, "initial_focus", None) is None
    assert not hasattr(frame, "default_action")


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


def test_progress_shows_time_left_after_first_employee(root):
    clock = FakeClock()
    frame = ProgressFrame(root, total=4, clock=clock)

    frame.update_progress(0, 4, "김철수")
    assert frame.time_left_text == ""  # 한 명도 끝나지 않아 아직 모른다

    clock.now = 30.0
    frame.update_progress(1, 4, "이영희")
    assert frame.time_left_text == "약 2분 남았습니다."  # 30초 × 3명

    clock.now = 35.0
    frame.update_progress(2, 4, "박민수")
    assert frame.time_left_text == "1분 안에 끝납니다."  # 첫 직원을 빼고 5초 × 2명

    frame.update_progress(4, 4, None)
    assert frame.time_left_text == ""


def test_progress_stop_hides_time_left(root):
    clock = FakeClock()
    frame = ProgressFrame(root, total=4, on_stop=lambda: None, clock=clock)
    frame.update_progress(0, 4, "김철수")
    clock.now = 300.0
    frame.update_progress(1, 4, "이영희")
    assert frame.time_left_text != ""

    frame.request_stop()
    frame.update_progress(2, 4, "박민수")

    assert frame.time_left_text == ""

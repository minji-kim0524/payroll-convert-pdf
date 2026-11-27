"""ui/result.py 테스트. 완료 화면의 버튼을 확인한다.

화면을 띄울 수 없는 환경(디스플레이 없는 서버 등)에서는 건너뛴다.
"""

from pathlib import Path

import pytest
from tk_helpers import make_hidden_root

from payslip.core.pipeline import Failure, Report
from payslip.ui.result import ResultFrame

RETRY_TEXT = "실패한 직원만 다시 만들기"


@pytest.fixture
def root():
    window = make_hidden_root()
    yield window
    window.destroy()


def _button_texts(frame: ResultFrame) -> list[str]:
    texts = []
    stack = list(frame.winfo_children())
    while stack:
        widget = stack.pop()
        stack.extend(widget.winfo_children())
        if widget.winfo_class() == "TButton":
            texts.append(widget.cget("text"))
    return texts


def test_result_with_failures_shows_retry_button_and_calls_it(root, tmp_path):
    calls: list[bool] = []
    report = Report((Path("a.pdf"),), (Failure("이영희", "이유"),))

    frame = ResultFrame(
        root, report, tmp_path, on_restart=lambda: None, on_retry_failed=lambda: calls.append(True)
    )
    button = next(
        widget
        for widget in frame.winfo_children()[-1].winfo_children()
        if widget.cget("text") == RETRY_TEXT
    )
    button.invoke()

    assert calls == [True]


def test_result_all_succeeded_has_no_retry_button(root, tmp_path):
    frame = ResultFrame(
        root,
        Report((Path("a.pdf"),), ()),
        tmp_path,
        on_restart=lambda: None,
        on_retry_failed=lambda: None,
    )

    assert RETRY_TEXT not in _button_texts(frame)


def test_result_without_retry_handler_has_no_retry_button(root, tmp_path):
    frame = ResultFrame(
        root, Report((), (Failure("이영희", "이유"),)), tmp_path, on_restart=lambda: None
    )

    assert RETRY_TEXT not in _button_texts(frame)

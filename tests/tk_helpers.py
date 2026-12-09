"""화면 테스트에서 쓰는 Tk 창 만들기.

Windows CI 러너에서는 한 프로세스에서 창을 여러 번 만들다 보면 가끔 TclError가 난다.
몇 번 다시 시도하고, 그래도 안 되면 그 테스트를 건너뛰며 이유를 남긴다.
"""

import time
import tkinter as tk
from collections.abc import Callable

import pytest

CREATE_ATTEMPTS = 3
RETRY_DELAY_SECONDS = 0.2


def make_hidden_root(factory: Callable[[], tk.Tk] = tk.Tk) -> tk.Tk:
    """숨긴 Tk 창을 만든다. 끝까지 실패하면 pytest.skip으로 건너뛴다."""
    last_error: tk.TclError | None = None
    for attempt in range(CREATE_ATTEMPTS):
        try:
            window = factory()
        except tk.TclError as error:
            last_error = error
            if attempt + 1 < CREATE_ATTEMPTS:
                time.sleep(RETRY_DELAY_SECONDS)
            continue
        window.withdraw()
        return window
    pytest.skip(f"화면을 띄울 수 없는 환경입니다. ({last_error})")


def _descendants(widget: tk.Misc) -> list[tk.Misc]:
    found: list[tk.Misc] = []
    stack = list(widget.winfo_children())
    while stack:
        child = stack.pop()
        stack.extend(child.winfo_children())
        found.append(child)
    return found


def button_texts(frame: tk.Misc) -> list[str]:
    """frame 안 모든 ttk 버튼의 글자."""
    return [w.cget("text") for w in _descendants(frame) if w.winfo_class() == "TButton"]


def find_button(frame: tk.Misc, text: str):
    """frame 안에서 글자가 text인 ttk 버튼. 없으면 AssertionError."""
    for widget in _descendants(frame):
        if widget.winfo_class() == "TButton" and widget.cget("text") == text:
            return widget
    raise AssertionError(f"'{text}' 버튼이 없습니다.")

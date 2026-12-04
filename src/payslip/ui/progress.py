"""③ 진행 화면: 지금 몇 번째 직원을 만들고 있는지 보여 주고, 중간에 멈출 수 있게 한다."""

import tkinter as tk
from collections.abc import Callable
from tkinter import ttk

from payslip.ui.messages import STOPPING_TEXT, format_progress
from payslip.ui.theme import HINT, STRONG, TITLE

STOP_BUTTON_TEXT = "멈추기"


class ProgressFrame(ttk.Frame):
    """진행 막대와 안내 문구. 값은 app이 update로 넘겨준다."""

    def __init__(
        self, master: tk.Misc, total: int, on_stop: Callable[[], None] | None = None
    ) -> None:
        """on_stop을 주면 '멈추기' 버튼을 둔다. 누르면 한 번만 부르고 버튼을 끈다."""
        super().__init__(master, padding=(28, 20, 28, 24))
        self._status_text = tk.StringVar(value="준비 중…")
        self._on_stop = on_stop
        self._is_stopping = False

        ttk.Label(self, text="급여명세서를 만드는 중입니다", style=TITLE).pack(anchor="w")
        ttk.Label(
            self,
            text=(
                "끝날 때까지 엑셀 파일을 닫지 말고 기다려 주세요. 다 만들면 창을 닫을 수 있습니다."
            ),
            style=HINT,
        ).pack(anchor="w", pady=(6, 28))
        self._progress_bar = ttk.Progressbar(self, maximum=max(total, 1), mode="determinate")
        self._progress_bar.pack(fill="x")
        ttk.Label(self, textvariable=self._status_text, style=STRONG).pack(anchor="w", pady=(10, 0))

        self.stop_button: ttk.Button | None = None
        if on_stop is not None:
            buttons = ttk.Frame(self)
            # 창이 작아도 버튼 줄이 잘리지 않게 먼저 자리를 잡는다.
            buttons.pack(fill="x", side="bottom", pady=(20, 0), before=self.pack_slaves()[0])
            # 초점은 미리 두지 않는다. Enter를 잘못 눌러 멈추지 않게, Tab으로 옮겨야 누를 수 있다.
            self.stop_button = ttk.Button(buttons, text=STOP_BUTTON_TEXT, command=self.request_stop)
            self.stop_button.pack(side="left")

    @property
    def is_stopping(self) -> bool:
        return self._is_stopping

    def request_stop(self) -> None:
        """'멈추기': 지금 만드는 직원까지만 만들고 멈추도록 app에 알린다."""
        if self._is_stopping or self._on_stop is None:
            return
        self._is_stopping = True
        if self.stop_button is not None:
            self.stop_button.configure(state="disabled")
        self._status_text.set(STOPPING_TEXT)
        self._on_stop()

    def update_progress(self, done: int, total: int, sheet_name: str | None) -> None:
        self._progress_bar.configure(value=done)
        if self._is_stopping:  # 멈추는 중이라는 안내를 진행 문구로 덮지 않는다
            return
        self._status_text.set(format_progress(done, total, sheet_name))

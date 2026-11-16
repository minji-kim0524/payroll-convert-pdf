"""③ 진행 화면: 지금 몇 번째 직원을 만들고 있는지 보여 준다."""

import tkinter as tk
from tkinter import ttk

from payslip.ui.messages import format_progress


class ProgressFrame(ttk.Frame):
    """진행 막대와 안내 문구. 값은 app이 update로 넘겨준다."""

    def __init__(self, master: tk.Misc, total: int) -> None:
        super().__init__(master, padding=24)
        self._status_text = tk.StringVar(value="준비 중…")

        ttk.Label(self, text="급여명세서를 만드는 중입니다", style="Title.TLabel").pack(anchor="w")
        ttk.Label(self, text="끝날 때까지 엑셀 파일을 닫지 말고 기다려 주세요.").pack(
            anchor="w", pady=(4, 24)
        )
        self._progress_bar = ttk.Progressbar(self, maximum=max(total, 1), mode="determinate")
        self._progress_bar.pack(fill="x")
        ttk.Label(self, textvariable=self._status_text).pack(anchor="w", pady=(8, 0))

    def update_progress(self, done: int, total: int, sheet_name: str | None) -> None:
        self._progress_bar.configure(value=done)
        self._status_text.set(format_progress(done, total, sheet_name))

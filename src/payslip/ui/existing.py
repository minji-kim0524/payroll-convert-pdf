"""이미 만들어진 PDF가 있을 때, 그대로 둘지 새로 만들지 묻는 창."""

import tkinter as tk
from enum import Enum
from tkinter import ttk

from payslip.ui.dpi import scaled
from payslip.ui.keys import ENTER_KEYS
from payslip.ui.messages import format_existing_choices, format_existing_question
from payslip.ui.theme import HINT, PAPER, PRIMARY, STRONG

DIALOG_TITLE = "이미 만들어진 PDF가 있습니다"
KEEP_TEXT = "기존 파일 유지"
REPLACE_TEXT = "새로 만들기"
CANCEL_TEXT = "취소"


class ExistingChoice(Enum):
    """이미 PDF가 있는 직원을 어떻게 할지."""

    KEEP = "keep"  # 건너뛴다
    REPLACE = "replace"  # 기존 PDF를 새 PDF로 바꾼다


class ExistingPayslipsDialog(tk.Toplevel):
    """고른 값은 choice에 담긴다. 취소하거나 창을 닫으면 None.

    지운 파일은 되돌릴 수 없으므로, 처음 초점(Enter)은 '기존 파일 유지'에 둔다.
    """

    def __init__(self, parent: tk.Misc, existing_count: int, new_count: int) -> None:
        super().__init__(parent, background=PAPER)
        self.choice: ExistingChoice | None = None
        self.title(DIALOG_TITLE)
        self.resizable(False, False)

        body = ttk.Frame(self, padding=(24, 20))
        body.pack(fill="both", expand=True)
        ttk.Label(body, text=format_existing_question(existing_count), style=STRONG).pack(
            anchor="w", pady=(0, 14)
        )
        keep_note, replace_note = format_existing_choices(existing_count, new_count)
        for name, note in ((KEEP_TEXT, keep_note), (REPLACE_TEXT, replace_note)):
            ttk.Label(body, text=f"{name}: {note}", style=HINT, wraplength=scaled(self, 420)).pack(
                anchor="w", pady=(0, 6)
            )

        buttons = ttk.Frame(body)
        buttons.pack(fill="x", pady=(14, 0))
        ttk.Button(buttons, text=CANCEL_TEXT, command=self.destroy).pack(side="left")
        self.keep_button = ttk.Button(
            buttons,
            text=KEEP_TEXT,
            style=PRIMARY,
            command=lambda: self._choose(ExistingChoice.KEEP),
        )
        self.replace_button = ttk.Button(
            buttons, text=REPLACE_TEXT, command=lambda: self._choose(ExistingChoice.REPLACE)
        )
        self.replace_button.pack(side="right")
        self.keep_button.pack(side="right", padx=(24, 8))

        for button in buttons.winfo_children():
            for sequence in ENTER_KEYS:
                button.bind(sequence, _press_focused)
        self.bind("<Escape>", lambda _event: self.destroy())
        self.protocol("WM_DELETE_WINDOW", self.destroy)
        self.keep_button.focus_set()

    def _choose(self, choice: ExistingChoice) -> None:
        self.choice = choice
        self.destroy()


def ask_existing_payslips(
    parent: tk.Misc, existing_count: int, new_count: int
) -> ExistingChoice | None:
    """창을 띄우고 담당자가 고를 때까지 기다린다. 취소하면 None."""
    dialog = ExistingPayslipsDialog(parent, existing_count, new_count)
    window = parent.winfo_toplevel()
    if window.winfo_viewable():
        dialog.transient(window)
    dialog.update_idletasks()
    left = window.winfo_rootx() + (window.winfo_width() - dialog.winfo_reqwidth()) // 2
    top = window.winfo_rooty() + (window.winfo_height() - dialog.winfo_reqheight()) // 3
    dialog.geometry(f"+{max(left, 0)}+{max(top, 0)}")
    dialog.wait_visibility()
    dialog.grab_set()
    dialog.wait_window()
    return dialog.choice


def _press_focused(event: tk.Event) -> str:
    event.widget.invoke()
    return "break"

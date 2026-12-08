"""'문제 기록 저장…': 이번 실행의 문제 해결용 기록을 담당자가 고른 곳에 저장한다.

기록에는 개인정보가 없다. (core/diagnostics.py 참고) 담당자는 저장한 파일을 개발자에게 보낸다.
"""

import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox

from payslip.core.diagnostics import current_log, export_filename

SAVE_LOG_TEXT = "문제 기록 저장…"
SAVE_LOG_HINT = "결과가 이상하면 문제 기록을 저장해 담당 개발자에게 보내 주세요."
ASK_SAVE_LOG = (
    "문제 기록을 저장해 담당 개발자에게 보낼까요? (이름·주민번호·암호는 들어가지 않습니다)"
)


def _initial_dir() -> Path:
    desktop = Path.home() / "Desktop"
    return desktop if desktop.is_dir() else Path.home()


def save_log(parent: tk.Misc) -> Path | None:
    """저장할 곳을 물어 기록을 저장한다. 저장한 경로, 취소했거나 실패하면 None."""
    selected = filedialog.asksaveasfilename(
        parent=parent,
        title=SAVE_LOG_TEXT,
        initialdir=_initial_dir(),
        initialfile=export_filename(),
        defaultextension=".txt",
        filetypes=[("텍스트 파일", "*.txt")],
    )
    if not selected:
        return None
    try:
        destination = current_log().save_copy(Path(selected))
    except OSError:
        messagebox.showerror(
            "문제 기록을 저장하지 못했습니다",
            "다른 위치(예: 바탕화면)를 골라 다시 저장해 주세요.",
            parent=parent,
        )
        return None
    messagebox.showinfo(
        "저장했습니다",
        f"{destination}\n\n이 파일을 담당 개발자에게 보내 주세요.",
        parent=parent,
    )
    return destination


def show_error_and_offer_log(parent: tk.Misc, title: str, message: str) -> None:
    """오류를 알리고, 문제 기록을 저장할지 묻는다."""
    if messagebox.askyesno(title, f"{message}\n\n{ASK_SAVE_LOG}", icon="error", parent=parent):
        save_log(parent)

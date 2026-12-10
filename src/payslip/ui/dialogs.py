"""여러 화면에서 함께 쓰는 '…로 저장' 대화 상자."""

import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox

SAVED_TITLE = "저장했습니다"


def ask_save_path(
    parent: tk.Misc,
    title: str,
    initial_dir: Path,
    initial_name: str,
    file_type: tuple[str, str],
) -> Path | None:
    """저장할 곳을 묻는다. file_type은 (보여 줄 이름, 확장자) 예: ('압축 파일', '.zip').

    담당자가 확장자를 빼고 적으면 붙여 준다. 취소하면 None.
    """
    label, extension = file_type
    selected = filedialog.asksaveasfilename(
        parent=parent,
        title=title,
        initialdir=initial_dir,
        initialfile=initial_name,
        defaultextension=extension,
        filetypes=[(label, f"*{extension}")],
    )
    return Path(selected) if selected else None


def show_saved(parent: tk.Misc, destination: Path, note: str) -> None:
    """저장한 위치와 안내 한 줄을 알려 준다."""
    messagebox.showinfo(SAVED_TITLE, f"{destination}\n\n{note}", parent=parent)

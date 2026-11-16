"""① 급여대장과 주민번호 명부를 고르는 화면.

tkinter에는 파일 끌어다 놓기 기능이 없어 지금은 '찾아보기' 버튼으로만 고른다.
"""

import tkinter as tk
from collections.abc import Callable
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from payslip.core.workbook import WorkbookOpenError, guess_roster_sheet, load_sheet_names

EXCEL_FILE_TYPES = [("엑셀 파일", "*.xlsx *.xlsm"), ("모든 파일", "*.*")]
ROSTER_INSIDE = "inside"
ROSTER_SEPARATE = "separate"

# 다음 단계로 넘길 값: (급여대장 경로, 명부 경로, 명부 시트 이름 또는 None)
SelectHandler = Callable[[Path, Path, str | None], None]


class FileSelectFrame(ttk.Frame):
    """급여대장 파일과 명부 위치를 고른다."""

    def __init__(self, master: tk.Misc, on_next: SelectHandler) -> None:
        super().__init__(master, padding=24)
        self._on_next = on_next
        self._workbook_path: Path | None = None
        self._roster_path: Path | None = None

        self._workbook_text = tk.StringVar(value="선택한 파일이 없습니다.")
        self._roster_text = tk.StringVar(value="선택한 파일이 없습니다.")
        self._roster_location = tk.StringVar(value=ROSTER_INSIDE)
        self._roster_sheet = tk.StringVar()

        ttk.Label(self, text="급여명세서 PDF 만들기", style="Title.TLabel").pack(anchor="w")
        ttk.Label(
            self,
            text=(
                "급여대장 엑셀 파일의 직원별 시트를 PDF로 만들고, 주민번호 뒷자리로 암호를 겁니다."
            ),
            wraplength=560,
        ).pack(anchor="w", pady=(4, 20))

        workbook_box = ttk.LabelFrame(self, text="1. 급여대장", padding=12)
        workbook_box.pack(fill="x")
        ttk.Label(workbook_box, textvariable=self._workbook_text, wraplength=420).pack(
            side="left", fill="x", expand=True
        )
        ttk.Button(workbook_box, text="찾아보기…", command=self._choose_workbook).pack(side="right")

        roster_box = ttk.LabelFrame(self, text="2. 주민번호 명부", padding=12)
        roster_box.pack(fill="x", pady=(16, 0))
        ttk.Radiobutton(
            roster_box,
            text="급여대장 안의 시트",
            value=ROSTER_INSIDE,
            variable=self._roster_location,
            command=self._refresh_roster_widgets,
        ).grid(row=0, column=0, sticky="w")
        self._sheet_combobox = ttk.Combobox(
            roster_box, textvariable=self._roster_sheet, state="readonly", width=24
        )
        self._sheet_combobox.grid(row=0, column=1, sticky="w", padx=(12, 0))
        ttk.Radiobutton(
            roster_box,
            text="별도 엑셀 파일 (첫 번째 시트)",
            value=ROSTER_SEPARATE,
            variable=self._roster_location,
            command=self._refresh_roster_widgets,
        ).grid(row=1, column=0, sticky="w", pady=(8, 0))
        self._roster_button = ttk.Button(roster_box, text="찾아보기…", command=self._choose_roster)
        self._roster_button.grid(row=1, column=1, sticky="w", padx=(12, 0), pady=(8, 0))
        ttk.Label(roster_box, textvariable=self._roster_text, wraplength=520).grid(
            row=2, column=0, columnspan=2, sticky="w", pady=(4, 0)
        )

        self._next_button = ttk.Button(self, text="다음 ›", command=self._go_next)
        self._next_button.pack(anchor="e", pady=(24, 0))
        self._refresh_roster_widgets()

    def _choose_workbook(self) -> None:
        selected = filedialog.askopenfilename(
            parent=self, title="급여대장 선택", filetypes=EXCEL_FILE_TYPES
        )
        if not selected:
            return
        path = Path(selected)
        try:
            sheet_names = load_sheet_names(path)
        except WorkbookOpenError as error:
            messagebox.showerror("파일을 열 수 없습니다", str(error), parent=self)
            return
        self._workbook_path = path
        self._workbook_text.set(path.name)
        self._sheet_combobox["values"] = sheet_names
        self._roster_sheet.set(guess_roster_sheet(sheet_names) or "")
        self._refresh_roster_widgets()

    def _choose_roster(self) -> None:
        selected = filedialog.askopenfilename(
            parent=self, title="주민번호 명부 선택", filetypes=EXCEL_FILE_TYPES
        )
        if selected:
            self._roster_path = Path(selected)
            self._roster_text.set(self._roster_path.name)
            self._refresh_roster_widgets()

    def _refresh_roster_widgets(self) -> None:
        is_inside = self._roster_location.get() == ROSTER_INSIDE
        self._sheet_combobox.configure(state="readonly" if is_inside else "disabled")
        self._roster_button.configure(state="disabled" if is_inside else "normal")
        self._next_button.configure(state="normal" if self._can_go_next() else "disabled")

    def _can_go_next(self) -> bool:
        if self._workbook_path is None:
            return False
        if self._roster_location.get() == ROSTER_INSIDE:
            return bool(self._roster_sheet.get())
        return self._roster_path is not None

    def _go_next(self) -> None:
        if not self._can_go_next() or self._workbook_path is None:
            return
        if self._roster_location.get() == ROSTER_INSIDE:
            self._on_next(self._workbook_path, self._workbook_path, self._roster_sheet.get())
        elif self._roster_path is not None:
            self._on_next(self._workbook_path, self._roster_path, None)

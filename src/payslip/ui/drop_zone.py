"""① 급여대장과 주민번호 명부를 고르는 화면.

파일은 '찾아보기' 버튼으로 고르거나, 탐색기·Finder에서 각 칸으로 끌어다 놓는다.
끌어다 놓기는 tkinterdnd2(tkdnd)가 필요하다. 불러오지 못한 PC에서는 버튼만 쓴다.
암호가 걸린 파일을 고르면 파일 암호를 묻는다. 암호는 화면에 '*'로만 보인다.
지난번에 고른 명부 위치와 폴더를 미리 채워 두고, 담당자가 확인한 뒤 바꾸거나 지울 수 있다.
(암호는 기억하지 않으므로, 기억한 명부 파일에 암호가 걸려 있으면 '다음'을 누를 때 묻는다)
"""

import tkinter as tk
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk
from typing import TypeVar

from payslip.core.settings import LastSettings
from payslip.core.workbook import (
    WorkbookOpenError,
    WorkbookPasswordError,
    WorkbookPasswordRequiredError,
    guess_roster_sheet,
    load_sheet_names,
)
from payslip.ui.dpi import scaled
from payslip.ui.theme import HINT, PRIMARY, SCREEN_PADDING, TITLE, pin_to_bottom

EXCEL_FILE_TYPES = [("엑셀 파일", "*.xlsx *.xlsm"), ("모든 파일", "*.*")]
EXCEL_SUFFIXES = (".xlsx", ".xlsm")
ROSTER_INSIDE = "inside"
ROSTER_SEPARATE = "separate"

NO_FILE_TEXT = "선택한 파일이 없습니다."
NO_FILE_DROP_TEXT = "파일을 여기에 끌어다 놓거나 '찾아보기'를 누르세요."
WORKBOOK_TITLE = "1. 급여대장"
ROSTER_TITLE = "2. 주민번호 명부"
DROP_HERE_SUFFIX = " — 여기에 놓으세요"
NEED_WORKBOOK_HINT = "급여대장을 먼저 골라 주세요."
NEED_ROSTER_SHEET_HINT = "명부 시트를 골라 주세요."
NEED_ROSTER_FILE_HINT = "명부 파일을 골라 주세요."
READY_HINT = "준비되었습니다. 다음 화면에서 직원을 확인합니다."
REMEMBERED_NOTE = "지난번에 고른 명부와 폴더를 불러왔습니다. 다르면 '찾아보기'로 바꿔 주세요."
RESTORED_NOTE = "고른 파일을 그대로 두었습니다. '다음'을 누르면 파일을 다시 읽습니다."
FORGET_BUTTON_TEXT = "기억 지우기"

# tkdnd가 정한 값
_DND_FILES = "DND_Files"
_DND_ACTION_COPY = "copy"

PASSWORD_MASK = "*"

_Result = TypeVar("_Result")


@dataclass(frozen=True)
class FileSelection:
    """다음 단계(미리보기)로 넘길 값. 명부가 급여대장 안에 있으면 roster_path는 급여대장 경로."""

    workbook_path: Path
    roster_path: Path
    roster_sheet: str | None  # 별도 명부 파일이면 None (첫 번째 시트를 읽는다)
    workbook_password: str | None = field(default=None, repr=False)
    roster_password: str | None = field(default=None, repr=False)


SelectHandler = Callable[[FileSelection], None]
DropHandler = Callable[[list[Path]], None]


class FileSelectFrame(ttk.Frame):
    """급여대장 파일과 명부 위치를 고른다."""

    def __init__(
        self,
        master: tk.Misc,
        on_next: SelectHandler,
        last: LastSettings | None = None,
        on_forget: Callable[[], None] | None = None,
        selection: FileSelection | None = None,
    ) -> None:
        """last를 주면 지난번 명부 위치·폴더를 미리 채운다.

        미리보기에서 돌아올 때는 selection(방금 고른 파일)을 주어 고른 그대로 보여 준다.
        '기억 지우기'를 누르면 on_forget을 부른다.
        """
        super().__init__(master, padding=SCREEN_PADDING)
        self._on_next = on_next
        self._on_forget = on_forget
        self._workbook_path: Path | None = None
        self._roster_path: Path | None = None
        self._workbook_password: str | None = None
        self._roster_password: str | None = None
        # 기억해 둔 명부 파일은 아직 열어 보지 않았다. '다음'을 누를 때 열고 필요하면 암호를 묻는다.
        self._is_roster_unchecked = False
        last = _existing_only(last or LastSettings())
        self._workbook_dir = last.workbook_dir
        self._remembered_roster_sheet = last.roster_sheet

        self._workbook_text = tk.StringVar(value=NO_FILE_TEXT)
        self._roster_text = tk.StringVar(value=NO_FILE_TEXT)
        self._roster_location = tk.StringVar(value=ROSTER_INSIDE)
        self._roster_sheet = tk.StringVar()
        self._next_hint = tk.StringVar()

        ttk.Label(self, text="급여대장과 명부를 골라 주세요", style=TITLE).pack(anchor="w")
        ttk.Label(
            self,
            text=(
                "직원별 시트를 PDF로 만들고, 주민번호 뒷자리로 암호를 겁니다. "
                "파일은 이 PC 밖으로 나가지 않습니다."
            ),
            style=HINT,
            wraplength=scaled(self, 620),
        ).pack(anchor="w", pady=(6, 20))

        self._remembered_row = ttk.Frame(self)
        self._remembered_text = tk.StringVar(value=REMEMBERED_NOTE)
        ttk.Label(
            self._remembered_row,
            textvariable=self._remembered_text,
            style=HINT,
            wraplength=scaled(self, 500),
        ).pack(side="left", fill="x", expand=True)
        self._forget_button = ttk.Button(
            self._remembered_row, text=FORGET_BUTTON_TEXT, command=self.forget_remembered
        )
        self._forget_button.pack(side="right")
        if not last.is_empty:
            self._remembered_row.pack(fill="x", pady=(0, 16))

        workbook_box = ttk.LabelFrame(self, text=WORKBOOK_TITLE, padding=(16, 12))
        workbook_box.pack(fill="x")
        ttk.Label(
            workbook_box, textvariable=self._workbook_text, wraplength=scaled(self, 420)
        ).pack(side="left", fill="x", expand=True)
        self._workbook_button = ttk.Button(
            workbook_box, text="찾아보기…", command=self._choose_workbook
        )
        self._workbook_button.pack(side="right")

        roster_box = ttk.LabelFrame(self, text=ROSTER_TITLE, padding=(16, 12))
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
        self._sheet_combobox.bind(
            "<<ComboboxSelected>>", lambda _event: self._refresh_roster_widgets()
        )
        ttk.Radiobutton(
            roster_box,
            text="별도 엑셀 파일 (첫 번째 시트)",
            value=ROSTER_SEPARATE,
            variable=self._roster_location,
            command=self._refresh_roster_widgets,
        ).grid(row=1, column=0, sticky="w", pady=(8, 0))
        self._roster_button = ttk.Button(roster_box, text="찾아보기…", command=self._choose_roster)
        self._roster_button.grid(row=1, column=1, sticky="w", padx=(12, 0), pady=(8, 0))
        ttk.Label(roster_box, textvariable=self._roster_text, wraplength=scaled(self, 560)).grid(
            row=2, column=0, columnspan=2, sticky="w", pady=(6, 0)
        )

        footer = ttk.Frame(self)
        pin_to_bottom(footer, gap=24)
        self._next_button = ttk.Button(footer, text="다음 ›", style=PRIMARY, command=self._go_next)
        self._next_button.pack(side="right")
        # '다음'을 왜 누를 수 없는지 버튼 옆에 알려 준다.
        ttk.Label(footer, textvariable=self._next_hint, style=HINT).pack(side="right", padx=(0, 12))

        self.drop_enabled = enable_file_drop(
            workbook_box, self.drop_workbook, title=WORKBOOK_TITLE
        ) and enable_file_drop(roster_box, self.drop_roster, title=ROSTER_TITLE)
        if self.drop_enabled:
            self._workbook_text.set(NO_FILE_DROP_TEXT)
            self._roster_text.set(NO_FILE_DROP_TEXT)
        if last.is_roster_separate and last.roster_path is not None:
            self._roster_location.set(ROSTER_SEPARATE)
            self._roster_path = last.roster_path
            self._roster_text.set(last.roster_path.name)
            self._is_roster_unchecked = True
        self._is_restored = selection is not None and self._restore(selection)
        if self._is_restored:
            self._remembered_text.set(RESTORED_NOTE)
        self._refresh_roster_widgets()

    def _restore(self, selection: FileSelection) -> bool:
        """방금 고른 파일을 다시 채운다. 그사이 급여대장을 열 수 없게 되었으면 False.

        화면을 여는 중이라 묻거나 알리지 않는다. 열 수 없는 파일은 비워 두어 다시 고르게 한다.
        """
        path = selection.workbook_path
        try:
            sheet_names = load_sheet_names(path, selection.workbook_password)
        except WorkbookOpenError:
            return False
        self._apply_workbook(path, sheet_names, selection.workbook_password)
        if selection.roster_sheet is not None:
            self._roster_location.set(ROSTER_INSIDE)
            if selection.roster_sheet in sheet_names:
                self._roster_sheet.set(selection.roster_sheet)
        elif selection.roster_path.is_file():
            self._roster_location.set(ROSTER_SEPARATE)
            self._roster_path = selection.roster_path
            self._roster_password = selection.roster_password
            self._roster_text.set(selection.roster_path.name)
            self._is_roster_unchecked = False
        return True

    # ── 기억한 설정 ──
    @property
    def is_showing_remembered(self) -> bool:
        """'지난번에 고른 … 불러왔습니다' 안내가 보이는지."""
        return bool(self._remembered_row.winfo_manager())

    def forget_remembered(self) -> None:
        """'기억 지우기': 기억한 설정을 지우고, 미리 채운 명부 파일도 비운다.

        담당자가 이 화면에서 직접 고른 파일은 그대로 둔다.
        """
        if self._on_forget is not None:
            self._on_forget()
        self._workbook_dir = None
        self._remembered_roster_sheet = None
        if self._is_roster_unchecked:
            self._is_roster_unchecked = False
            self._roster_path = None
            self._roster_text.set(NO_FILE_DROP_TEXT if self.drop_enabled else NO_FILE_TEXT)
            self._roster_location.set(ROSTER_INSIDE)
        self._remembered_row.pack_forget()
        self._refresh_roster_widgets()

    # ── 키보드 (app이 Enter를 받으면 부른다) ──
    @property
    def initial_focus(self) -> tk.Misc:
        # 돌아온 화면에서는 Enter가 '찾아보기'가 아니라 '다음'이 되게 한다.
        can_continue = self._is_restored and self._can_go_next()
        return self._next_button if can_continue else self._workbook_button

    def default_action(self) -> None:
        """Enter: 준비가 되었으면 '다음'. 아니면 아무것도 하지 않는다.

        (왜 넘어갈 수 없는지는 버튼 옆 안내가 보여 준다)
        """
        self._go_next()

    # ── 찾아보기 버튼 ──
    def _choose_workbook(self) -> None:
        selected = filedialog.askopenfilename(
            parent=self,
            title="급여대장 선택",
            filetypes=EXCEL_FILE_TYPES,
            **_initial_dir(self._workbook_dir),
        )
        if selected:
            self._set_workbook(Path(selected))

    def _choose_roster(self) -> None:
        roster_dir = self._roster_path.parent if self._roster_path else self._workbook_dir
        selected = filedialog.askopenfilename(
            parent=self,
            title="주민번호 명부 선택",
            filetypes=EXCEL_FILE_TYPES,
            **_initial_dir(roster_dir),
        )
        if selected:
            self._set_roster(Path(selected))

    # ── 끌어다 놓기 ──
    def drop_workbook(self, paths: list[Path]) -> None:
        """급여대장 칸에 놓인 파일 중 첫 엑셀 파일을 급여대장으로 고른다."""
        path = self._pick_dropped_excel(paths)
        if path is not None:
            self._set_workbook(path)

    def drop_roster(self, paths: list[Path]) -> None:
        """명부 칸에 놓인 파일 중 첫 엑셀 파일을 별도 명부 파일로 고른다."""
        path = self._pick_dropped_excel(paths)
        if path is not None:
            self._roster_location.set(ROSTER_SEPARATE)
            self._set_roster(path)

    def _pick_dropped_excel(self, paths: list[Path]) -> Path | None:
        path = pick_excel_file(paths)
        if path is None:
            messagebox.showerror(
                "엑셀 파일이 아닙니다",
                ".xlsx 또는 .xlsm 파일을 끌어다 놓아 주세요.",
                parent=self,
            )
        return path

    # ── 선택한 파일 반영 ──
    def _set_workbook(self, path: Path) -> None:
        opened = self._open_with_password(path, load_sheet_names)
        if opened is None:
            return
        self._apply_workbook(path, *opened)
        self._refresh_roster_widgets()

    def _apply_workbook(self, path: Path, sheet_names: list[str], password: str | None) -> None:
        self._workbook_password = password
        self._workbook_path = path
        self._workbook_text.set(path.name)
        self._sheet_combobox["values"] = sheet_names
        # 지난번에 쓴 명부 시트가 이 급여대장에도 있으면 그 시트를, 없으면 이름으로 짐작한다.
        if self._remembered_roster_sheet in sheet_names:
            self._roster_sheet.set(self._remembered_roster_sheet)
        else:
            self._roster_sheet.set(guess_roster_sheet(sheet_names) or "")

    def _set_roster(self, path: Path) -> None:
        opened = self._open_with_password(path, load_sheet_names)
        if opened is None:
            return
        self._roster_password = opened[1]
        self._roster_path = path
        self._is_roster_unchecked = False
        self._roster_text.set(path.name)
        self._refresh_roster_widgets()

    def _open_with_password(
        self, path: Path, read: Callable[[Path, str | None], _Result]
    ) -> tuple[_Result, str | None] | None:
        """파일을 읽어 본다. 암호가 걸려 있으면 맞을 때까지 묻는다.

        (읽은 결과, 파일 암호 또는 None)을 돌려준다. 담당자가 취소하거나 열 수 없으면 None.
        """
        password: str | None = None
        while True:
            try:
                return read(path, password), password
            except WorkbookPasswordError:
                messagebox.showwarning(
                    "암호가 맞지 않습니다", "파일 암호를 다시 입력해 주세요.", parent=self
                )
            except WorkbookPasswordRequiredError:
                pass
            except WorkbookOpenError as error:
                messagebox.showerror("파일을 열 수 없습니다", str(error), parent=self)
                return None
            password = simpledialog.askstring(
                "파일 암호 입력",
                f"{path.name} 파일에 암호가 걸려 있습니다.\n"
                "엑셀에서 이 파일을 열 때 쓰는 암호를 입력해 주세요.",
                show=PASSWORD_MASK,
                parent=self,
            )
            if password is None:
                return None

    def _refresh_roster_widgets(self) -> None:
        is_inside = self._roster_location.get() == ROSTER_INSIDE
        self._sheet_combobox.configure(state="readonly" if is_inside else "disabled")
        self._roster_button.configure(state="disabled" if is_inside else "normal")
        self._next_button.configure(state="normal" if self._can_go_next() else "disabled")
        self._next_hint.set(self.next_hint)

    @property
    def next_hint(self) -> str:
        """'다음' 버튼 옆 안내. 누를 수 없으면 무엇이 빠졌는지 알려 준다."""
        if self._workbook_path is None:
            return NEED_WORKBOOK_HINT
        if self._roster_location.get() == ROSTER_INSIDE:
            return READY_HINT if self._roster_sheet.get() else NEED_ROSTER_SHEET_HINT
        return READY_HINT if self._roster_path is not None else NEED_ROSTER_FILE_HINT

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
            self._on_next(
                FileSelection(
                    self._workbook_path,
                    self._workbook_path,
                    self._roster_sheet.get(),
                    workbook_password=self._workbook_password,
                    roster_password=self._workbook_password,
                )
            )
        elif self._roster_path is not None:
            if self._is_roster_unchecked and not self._check_remembered_roster():
                return
            self._on_next(
                FileSelection(
                    self._workbook_path,
                    self._roster_path,
                    None,
                    workbook_password=self._workbook_password,
                    roster_password=self._roster_password,
                )
            )

    def _check_remembered_roster(self) -> bool:
        """기억해 둔 명부 파일을 열어 본다. 암호가 걸려 있으면 묻는다. 열지 못하면 False."""
        if self._roster_path is None:
            return False
        opened = self._open_with_password(self._roster_path, load_sheet_names)
        if opened is None:
            return False
        self._roster_password = opened[1]
        self._is_roster_unchecked = False
        return True


def _existing_only(last: LastSettings) -> LastSettings:
    """그사이 옮기거나 지운 폴더·파일은 채우지 않는다."""
    roster_path = last.roster_path if last.roster_path and last.roster_path.is_file() else None
    workbook_dir = last.workbook_dir if last.workbook_dir and last.workbook_dir.is_dir() else None
    return replace(
        last,
        workbook_dir=workbook_dir,
        roster_path=roster_path,
        is_roster_separate=last.is_roster_separate and roster_path is not None,
    )


def _initial_dir(folder: Path | None) -> dict[str, str]:
    """파일 대화 상자를 열 폴더. 모르면 운영체제 기본 폴더에서 연다."""
    return {"initialdir": str(folder)} if folder is not None else {}


def pick_excel_file(paths: Iterable[Path]) -> Path | None:
    """놓인 파일 중 급여대장으로 읽을 수 있는 첫 엑셀 파일. 없으면 None."""
    for path in paths:
        if path.suffix.lower() in EXCEL_SUFFIXES:
            return path
    return None


def parse_dropped_paths(widget: tk.Misc, data: str) -> list[Path]:
    """tkdnd가 넘긴 파일 목록 문자열을 경로 목록으로 바꾼다.

    공백이 든 경로는 '{C:/급여 자료/10월.xlsx}'처럼 중괄호로 묶여 오므로 Tcl 목록으로 나눈다.
    """
    return [Path(item) for item in widget.tk.splitlist(data) if item]


def is_file_drop_available(widget: tk.Misc) -> bool:
    """이 창에 tkdnd가 불러와져 있어 끌어다 놓기를 쓸 수 있는지 확인한다."""
    try:
        widget.tk.call("package", "present", "tkdnd")
    except tk.TclError:
        return False
    # tkinterdnd2는 import될 때 일반 위젯(BaseWidget)에 끌어다 놓기 메서드를 붙인다. (루트 창 제외)
    return hasattr(tk.BaseWidget, "drop_target_register")


def enable_file_drop(box: ttk.LabelFrame, on_drop: DropHandler, title: str) -> bool:
    """box와 그 안의 위젯에 파일을 놓을 수 있게 한다. 쓸 수 없는 환경이면 False.

    파일을 box 위로 끌고 오는 동안에는 제목 끝에 '여기에 놓으세요'를 붙여 알려 준다.
    """
    if not is_file_drop_available(box):
        return False

    def on_enter(_event: object) -> str:
        box.configure(text=title + DROP_HERE_SUFFIX)
        return _DND_ACTION_COPY

    def on_leave(_event: object) -> str:
        box.configure(text=title)
        return _DND_ACTION_COPY

    def on_files_dropped(event: object) -> str:
        box.configure(text=title)
        paths = parse_dropped_paths(box, getattr(event, "data", ""))
        # 끌어다 놓기가 끝난 뒤에 처리한다.
        # 놓는 도중에 오류 창을 띄우면 Finder·탐색기가 멈출 수 있다.
        box.after_idle(lambda: on_drop(paths))
        return _DND_ACTION_COPY

    for widget in (box, *_descendants(box)):
        widget.drop_target_register(_DND_FILES)  # type: ignore[attr-defined]
        widget.dnd_bind("<<DropEnter>>", on_enter)  # type: ignore[attr-defined]
        widget.dnd_bind("<<DropLeave>>", on_leave)  # type: ignore[attr-defined]
        widget.dnd_bind("<<Drop>>", on_files_dropped)  # type: ignore[attr-defined]
    return True


def _descendants(widget: tk.Misc) -> list[tk.Misc]:
    children = widget.winfo_children()
    return [*children, *(grandchild for child in children for grandchild in _descendants(child))]

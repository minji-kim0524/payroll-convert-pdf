"""② 미리보기 화면: 일치한 직원 목록(만들 직원 선택), 확인이 필요한 직원, 귀속월, 저장 위치.

이름과 생년월일이 같은 동명이인은 'PDF 만들기'를 누를 때 휴대폰번호를 입력받는다.
'실패한 직원만 다시 만들기'로 돌아오면 그 직원만 골라 두고, 지난번 귀속월·저장 위치를 이어 쓴다.
"""

import tkinter as tk
from collections.abc import Callable, Collection
from datetime import date
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

from payslip.core.naming import make_output_dirname
from payslip.core.period import latest_pay_year, parse_pay_period, parse_pay_year
from payslip.core.pipeline import Preview, find_existing_payslips
from payslip.core.roster import MatchedEmployee, with_phone_suffix
from payslip.ui.dpi import scaled
from payslip.ui.existing import ExistingChoice, ask_existing_payslips
from payslip.ui.messages import (
    format_employee_line,
    format_period_note,
    format_phone_prompt,
    format_preview_summary,
    format_problem_lines,
)
from payslip.ui.theme import (
    HINT,
    KICKER,
    PRIMARY,
    SCREEN_PADDING,
    STRONG,
    TITLE,
    pin_to_bottom,
)

RETRY_NOTE = "지난번에 만들지 못한 직원만 골라 두었습니다. 다른 직원도 고를 수 있습니다."
NO_PROBLEM_TEXT = "없습니다. 모든 직원이 명부와 맞습니다."
REMEMBERED_BASE_DIR_NOTE = "지난번에 저장한 위치입니다. 다르면 '바꾸기…'를 눌러 주세요."

NOTHING_TO_MAKE_TEXT = "고른 직원의 PDF가 모두 이미 있어 새로 만들지 않았습니다."

# 생성 시작에 넘길 값:
# (만들 직원 목록, 귀속월, 결과 폴더, 기존 PDF를 새로 만들 시트 이름, 건너뛴 직원 수)
GenerateHandler = Callable[[list[MatchedEmployee], int, Path, frozenset[str], int], None]


class PreviewFrame(ttk.Frame):
    """build_preview 결과를 보여 주고, 담당자가 확인한 뒤 생성을 시작한다."""

    def __init__(
        self,
        master: tk.Misc,
        preview: Preview,
        on_back: Callable[[], None],
        on_generate: GenerateHandler,
        selected_sheets: Collection[str] | None = None,
        pay_period: int | None = None,
        base_dir: Path | None = None,
        remembered_base_dir: Path | None = None,
        pay_year: int | None = None,
    ) -> None:
        """selected_sheets를 주면 그 시트의 직원만 골라 둔다. 주지 않으면 모두 골라 둔다.

        pay_year·pay_period·base_dir를 주면 파일명에서 추정한 귀속연월·급여대장 폴더 대신 쓴다.
        base_dir가 없고 remembered_base_dir(지난번 저장 위치)가 있으면 그 위치를 쓰고 알려 준다.
        """
        super().__init__(master, padding=SCREEN_PADDING)
        self._preview = preview
        self._on_back = on_back
        self._on_generate = on_generate
        self._employees = list(preview.roster_match.matched)
        self._remembered_base_dir = None if base_dir else remembered_base_dir
        self._base_dir = base_dir or remembered_base_dir or preview.workbook_path.parent

        guessed = pay_period or preview.pay_period
        guessed_year = pay_year or preview.pay_year
        shown_year = guessed_year or latest_pay_year(guessed, date.today())
        self._pay_year_text = tk.StringVar(value=str(shown_year))
        self._pay_period_text = tk.StringVar(value=str(guessed) if guessed else "")
        self._period_note = format_period_note(guessed_year, guessed, shown_year)
        self._output_text = tk.StringVar()
        self._selected_text = tk.StringVar()
        self._base_dir_note = tk.StringVar()

        ttk.Label(self, text=preview.workbook_path.name, style=TITLE).pack(anchor="w")
        ttk.Label(self, text=format_preview_summary(preview), style=HINT).pack(
            anchor="w", pady=(6, 0)
        )
        if selected_sheets is not None:
            ttk.Label(self, text=RETRY_NOTE, style=KICKER).pack(anchor="w", pady=(4, 0))
        ttk.Frame(self, height=16).pack()

        body = ttk.Frame(self)
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, weight=1)
        body.columnconfigure(1, weight=1)
        body.rowconfigure(0, weight=1)

        employee_box = ttk.LabelFrame(body, text="만들 직원", padding=(12, 8))
        employee_box.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        # 목록 아래: 몇 명을 골랐는지, 한꺼번에 고르기·빼기
        employee_footer = ttk.Frame(employee_box)
        employee_footer.pack(side="bottom", fill="x", pady=(8, 0))
        ttk.Label(employee_footer, textvariable=self._selected_text, style=STRONG).pack(
            anchor="w", pady=(0, 6)
        )
        ttk.Button(employee_footer, text="모두 고르기", command=self.select_all).pack(side="left")
        ttk.Button(employee_footer, text="모두 빼기", command=self.clear_all).pack(
            side="left", padx=(6, 0)
        )
        ttk.Label(
            employee_box,
            text="누르면 고르거나 뺍니다. 뺀 직원은 만들지 않습니다.",
            style=HINT,
            wraplength=scaled(self, 260),
        ).pack(side="top", anchor="w", pady=(0, 6))
        self._employee_list = tk.Listbox(
            employee_box, selectmode="multiple", exportselection=False, height=8, width=24
        )
        for index, employee in enumerate(self._employees):
            self._employee_list.insert("end", format_employee_line(employee))
            if selected_sheets is None or employee.sheet_name in selected_sheets:
                self._employee_list.selection_set(index)
        self._employee_list.bind("<<ListboxSelect>>", lambda _event: self._refresh_selected_text())
        _add_scrollbar(employee_box, self._employee_list)
        # 화면에는 목록 아래에 있으므로 Tab도 목록 다음에 오게 한다.
        employee_footer.lift()

        problem_lines = format_problem_lines(preview)
        problem_title = (
            f"확인이 필요한 항목 {len(problem_lines)}건"
            if problem_lines
            else ("확인이 필요한 항목")
        )
        problem_box = ttk.LabelFrame(body, text=problem_title, padding=(12, 8))
        problem_box.grid(row=0, column=1, sticky="nsew")
        if problem_lines:
            ttk.Label(
                problem_box,
                text="아래 직원은 만들지 않습니다. 고친 뒤 다시 불러오세요.",
                style=HINT,
                wraplength=scaled(self, 240),
            ).pack(side="top", anchor="w", pady=(0, 6))
        problem_lines = problem_lines or [NO_PROBLEM_TEXT]
        problem_text = tk.Text(
            problem_box,
            height=8,
            width=30,
            wrap="word",
            relief="flat",
            padx=8,
            pady=6,
            spacing3=4,
            takefocus=0,  # 읽기만 하는 칸이라 Tab으로 들르지 않는다
        )
        problem_text.insert("1.0", "\n".join(problem_lines))
        problem_text.configure(state="disabled")
        _add_scrollbar(problem_box, problem_text)

        options = ttk.Frame(self)
        ttk.Label(options, text="귀속연월").grid(row=0, column=0, sticky="w")
        period_row = ttk.Frame(options)
        period_row.grid(row=0, column=1, columnspan=4, sticky="w", padx=(8, 0))
        for variable, first, last, width, unit in (
            (self._pay_year_text, 2000, 2099, 6, "년"),
            (self._pay_period_text, 1, 12, 4, "월"),
        ):
            spinbox = ttk.Spinbox(
                period_row,
                from_=first,
                to=last,
                width=width,
                textvariable=variable,
                command=self._refresh_output_text,
            )
            spinbox.pack(side="left")
            spinbox.bind("<KeyRelease>", lambda _event: self._refresh_output_text())
            ttk.Label(period_row, text=unit).pack(side="left", padx=(4, 10))
        if self._period_note:
            ttk.Label(
                period_row, text=self._period_note, style=KICKER, wraplength=scaled(self, 400)
            ).pack(side="left")

        ttk.Label(options, text="저장 위치").grid(row=1, column=0, sticky="w", pady=(8, 0))
        ttk.Label(
            options, textvariable=self._output_text, style=HINT, wraplength=scaled(self, 400)
        ).grid(row=1, column=1, columnspan=3, sticky="w", padx=(8, 0), pady=(8, 0))
        ttk.Button(options, text="바꾸기…", command=self._choose_base_dir).grid(
            row=1, column=4, sticky="e", pady=(8, 0)
        )
        ttk.Label(options, textvariable=self._base_dir_note, style=HINT).grid(
            row=2, column=1, columnspan=4, sticky="w", padx=(8, 0)
        )
        options.columnconfigure(3, weight=1)

        buttons = ttk.Frame(self)
        # 버튼 줄과 옵션 칸이 먼저 자리를 잡게 한다. 창이 작으면 직원 목록이 줄어든다.
        pin_to_bottom(buttons)
        pin_to_bottom(options, gap=18, position=1)
        ttk.Button(buttons, text="‹ 이전", command=on_back).pack(side="left")
        ttk.Button(buttons, text="PDF 만들기", style=PRIMARY, command=self._start).pack(
            side="right"
        )
        self._refresh_output_text()
        self._refresh_selected_text()

    @property
    def preview(self) -> Preview:
        return self._preview

    @property
    def workbook_path(self) -> Path:
        return self._preview.workbook_path

    @property
    def selected_sheet_names(self) -> list[str]:
        """지금 골라 둔 직원의 시트 이름."""
        return [self._employees[index].sheet_name for index in self._employee_list.curselection()]

    @property
    def pay_year(self) -> int | None:
        """지금 입력된 귀속연도. 네 자리 연도가 아니면 None."""
        return parse_pay_year(self._pay_year_text.get())

    @property
    def period_note(self) -> str:
        """귀속연월 옆 안내. 파일명에서 연도와 월을 모두 찾았으면 빈 글자."""
        return self._period_note

    @property
    def output_dir(self) -> Path | None:
        """지금 귀속연월·저장 위치로 정해지는 결과 폴더. 귀속연월이 틀리면 None."""
        return self._output_dir()

    @property
    def initial_focus(self) -> tk.Misc:
        return self._employee_list

    def default_action(self) -> None:
        """Enter: 'PDF 만들기'."""
        self._start()

    def back_action(self) -> None:
        """Esc: '이전'."""
        self._on_back()

    @property
    def selected_text(self) -> str:
        return self._selected_text.get()

    def select_all(self) -> None:
        self._employee_list.selection_set(0, "end")
        self._refresh_selected_text()

    def clear_all(self) -> None:
        self._employee_list.selection_clear(0, "end")
        self._refresh_selected_text()

    def _refresh_selected_text(self) -> None:
        selected = len(self._employee_list.curselection())
        self._selected_text.set(f"{len(self._employees)}명 중 {selected}명 고름")

    def _output_dir(self) -> Path | None:
        pay_year = self.pay_year
        pay_period = parse_pay_period(self._pay_period_text.get())
        if pay_year is None or pay_period is None:
            return None
        return self._base_dir / make_output_dirname(pay_year, pay_period)

    @property
    def base_dir_note(self) -> str:
        """저장 위치 아래 안내. 지난번 저장 위치를 그대로 쓰고 있을 때만 보인다."""
        return self._base_dir_note.get()

    def _refresh_output_text(self) -> None:
        output_dir = self._output_dir()
        self._output_text.set(str(output_dir) if output_dir else "귀속연월을 먼저 입력해 주세요.")
        is_remembered = self._remembered_base_dir is not None
        is_remembered = is_remembered and self._base_dir == self._remembered_base_dir
        self._base_dir_note.set(REMEMBERED_BASE_DIR_NOTE if is_remembered else "")

    def _choose_base_dir(self) -> None:
        selected = filedialog.askdirectory(
            parent=self, title="결과를 저장할 위치", initialdir=self._base_dir
        )
        if selected:
            self._base_dir = Path(selected)
            self._refresh_output_text()

    def _start(self) -> None:
        pay_period = parse_pay_period(self._pay_period_text.get())
        output_dir = self._output_dir()
        if pay_period is None or output_dir is None:
            messagebox.showwarning(
                "귀속연월 확인",
                "연도는 2026처럼 네 자리로, 월은 1~12 사이 숫자로 입력해 주세요.",
                parent=self,
            )
            return
        selected = [self._employees[index] for index in self._employee_list.curselection()]
        if not selected:
            messagebox.showwarning(
                "직원 선택", "PDF를 만들 직원을 한 명 이상 골라 주세요.", parent=self
            )
            return
        if self._preview.roster_match.has_problems and not messagebox.askyesno(
            "확인이 필요한 직원이 있습니다",
            "명부와 일치하지 않은 직원은 빼고 만듭니다. 계속할까요?",
            parent=self,
        ):
            return
        employees = self._ask_phone_suffixes(selected)
        if employees is None:
            return
        # 휴대폰번호까지 받아야 파일 이름이 정해지므로, 이미 있는지는 마지막에 확인한다.
        existing = frozenset(find_existing_payslips(employees, pay_period, output_dir))
        if not existing:
            self._on_generate(employees, pay_period, output_dir, frozenset(), 0)
            return
        remaining = [e for e in employees if e.sheet_name not in existing]
        choice = ask_existing_payslips(self, len(existing), len(remaining))
        if choice is ExistingChoice.REPLACE:
            self._on_generate(employees, pay_period, output_dir, existing, 0)
        elif choice is ExistingChoice.KEEP and remaining:
            self._on_generate(remaining, pay_period, output_dir, frozenset(), len(existing))
        elif choice is ExistingChoice.KEEP:
            messagebox.showinfo("기존 파일 유지", NOTHING_TO_MAKE_TEXT, parent=self)

    def _ask_phone_suffixes(self, employees: list[MatchedEmployee]) -> list[MatchedEmployee] | None:
        """휴대폰번호가 필요한 동명이인에게 번호를 입력받는다. 취소하면 None.

        같은 이름에 같은 뒤 4자리가 이미 있으면 파일명이 겹치므로 다시 묻는다.
        """
        used = {(e.name, e.name_suffix) for e in employees if e.name_suffix is not None}
        completed: list[MatchedEmployee] = []
        for employee in employees:
            while employee.needs_phone_suffix:
                answer = simpledialog.askstring(
                    "휴대폰번호 입력", format_phone_prompt(employee), parent=self
                )
                if answer is None:
                    return None
                try:
                    candidate = with_phone_suffix(employee, answer)
                except ValueError as error:
                    messagebox.showwarning("휴대폰번호 확인", str(error), parent=self)
                    continue
                if (candidate.name, candidate.name_suffix) in used:
                    messagebox.showwarning(
                        "휴대폰번호 확인",
                        "같은 이름의 다른 직원과 뒤 4자리가 같습니다. 다시 확인해 주세요.",
                        parent=self,
                    )
                    continue
                used.add((candidate.name, candidate.name_suffix))
                employee = candidate
            completed.append(employee)
        return completed


def _add_scrollbar(container: ttk.Frame | ttk.LabelFrame, widget: tk.Listbox | tk.Text) -> None:
    scrollbar = ttk.Scrollbar(container, orient="vertical", command=widget.yview)
    widget.configure(yscrollcommand=scrollbar.set)
    widget.pack(side="left", fill="both", expand=True)
    scrollbar.pack(side="right", fill="y")

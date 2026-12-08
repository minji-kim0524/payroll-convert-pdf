"""④ 완료 화면: 결과 요약, 만든 PDF 목록(두 번 누르면 열림), 실패 건 목록,
실패한 직원만 다시 만들기, 압축 파일로 저장, 결과 폴더 열기, 문제 기록 저장 버튼.
"""

import os
import subprocess
import sys
import tkinter as tk
from collections.abc import Callable
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from payslip import config
from payslip.core.archive import ArchiveError, write_result_archive
from payslip.core.pipeline import Report
from payslip.ui.dpi import scaled
from payslip.ui.log_export import SAVE_LOG_HINT, SAVE_LOG_TEXT, save_log
from payslip.ui.messages import format_report_summary
from payslip.ui.theme import HINT, PRIMARY, STRONG, TITLE

RETRY_TEXT = "실패한 직원만 다시 만들기"
RESUME_TEXT = "남은 직원 이어서 만들기"
OPEN_PDF_HINT = "파일을 두 번 누르거나 고른 뒤 Enter를 누르면 PDF가 열립니다."
ENTER_KEYS = ("<Return>", "<KP_Enter>")

# 표 높이(줄 수). 만든 PDF와 실패 목록이 함께 있으면 둘 다 보이도록 줄인다.
TABLE_ROWS = 8
SHARED_TABLE_ROWS = 3


class ResultFrame(ttk.Frame):
    """생성 결과를 보여 준다."""

    def __init__(
        self,
        master: tk.Misc,
        report: Report,
        output_dir: Path,
        on_restart: Callable[[], None],
        on_retry_failed: Callable[[], None] | None = None,
    ) -> None:
        """on_retry_failed를 주고 실패한 직원이 있으면 '실패한 직원만 다시 만들기' 버튼을 둔다.

        중간에 멈췄으면 같은 버튼을 '남은 직원 이어서 만들기'로 보여 준다.
        """
        super().__init__(master, padding=(28, 20, 28, 24))
        self._report = report
        self._output_dir = output_dir

        if report.stopped:
            title = "중간에 멈췄습니다"
        elif report.failed:
            title = "일부 직원은 만들지 못했습니다"
        else:
            title = "완료했습니다"
        ttk.Label(self, text=title, style=TITLE).pack(anchor="w")
        ttk.Label(self, text=format_report_summary(report), style=STRONG).pack(
            anchor="w", pady=(8, 0)
        )
        ttk.Label(
            self, text=f"저장 위치  {output_dir}", style=HINT, wraplength=scaled(self, 600)
        ).pack(anchor="w", pady=(4, 18))

        table_rows = SHARED_TABLE_ROWS if report.succeeded and report.failed else TABLE_ROWS
        self._pdf_table: ttk.Treeview | None = None
        if report.succeeded:
            pdf_box = ttk.LabelFrame(
                self, text=f"만든 PDF {len(report.succeeded)}개", padding=(12, 8)
            )
            pdf_box.pack(fill="both", expand=True, pady=(0, 12) if report.failed else 0)
            pdf_table = ttk.Treeview(
                pdf_box, columns=("file",), show="headings", height=table_rows, selectmode="browse"
            )
            pdf_table.heading("file", text="파일 이름")
            for index, pdf in enumerate(report.succeeded):
                pdf_table.insert("", "end", iid=str(index), values=(pdf.name,))
            pdf_table.bind("<Double-1>", self._open_clicked_pdf)
            for sequence in ENTER_KEYS:
                pdf_table.bind(sequence, self._open_selected_pdf_on_key)
            ttk.Label(pdf_box, text=OPEN_PDF_HINT, style=HINT).pack(side="bottom", anchor="w")
            pdf_table.pack(fill="both", expand=True, pady=(0, 4))
            self._pdf_table = pdf_table

        if report.failed:
            failure_box = ttk.LabelFrame(
                self, text=f"만들지 못한 직원 {len(report.failed)}명", padding=(12, 8)
            )
            failure_box.pack(fill="both", expand=True)
            table = ttk.Treeview(
                failure_box, columns=("sheet", "reason"), show="headings", height=table_rows
            )
            table.heading("sheet", text="시트(직원)")
            table.heading("reason", text="이유")
            table.column("sheet", width=scaled(self, 140), stretch=False)
            table.column("reason", width=scaled(self, 420))
            for failure in report.failed:
                table.insert("", "end", values=(failure.sheet_name, failure.reason))
            table.pack(fill="both", expand=True)

        buttons = ttk.Frame(self)
        # 버튼 줄이 먼저 자리를 잡게 한다. (창이 내용보다 작으면 pack은 나중에 넣은 것부터 자른다)
        buttons.pack(fill="x", side="bottom", pady=(20, 0), before=self.pack_slaves()[0])
        restart_button = ttk.Button(buttons, text="처음으로", command=on_restart)
        restart_button.pack(side="left")
        if report.failed and on_retry_failed is not None:
            retry_text = RESUME_TEXT if report.stopped else RETRY_TEXT
            ttk.Button(buttons, text=retry_text, command=on_retry_failed).pack(
                side="left", padx=(8, 0)
            )
        open_button = ttk.Button(
            buttons, text="결과 폴더 열기", style=PRIMARY, command=self._open_output_dir
        )
        open_button.pack(side="right")
        ttk.Button(buttons, text="압축 파일로 저장…", command=self.save_archive).pack(
            side="right", padx=(0, 8)
        )
        # 화면 왼쪽부터 Tab이 가도록 맨 오른쪽 버튼을 마지막 순서로 보낸다.
        open_button.lift()

        # 결과가 이상할 때 개발자에게 보낼 기록. 버튼 줄 바로 위에 둔다.
        log_row = ttk.Frame(self)
        log_row.pack(fill="x", side="bottom", pady=(8, 0), before=buttons)
        ttk.Label(log_row, text=SAVE_LOG_HINT, style=HINT).pack(side="left")
        ttk.Button(log_row, text=SAVE_LOG_TEXT, command=lambda: save_log(self)).pack(side="right")
        # Tab은 버튼 줄을 다 돈 뒤 이 버튼으로 온다.
        log_row.lift()
        self._open_button = open_button
        self._initial_focus: tk.Misc = open_button
        if not report.succeeded:
            open_button.configure(state="disabled")
            self._initial_focus = restart_button

    @property
    def initial_focus(self) -> tk.Misc:
        return self._initial_focus

    def default_action(self) -> None:
        """Enter: 만든 PDF가 있으면 '결과 폴더 열기'."""
        if self._open_button.instate(["!disabled"]):
            self._open_output_dir()

    @property
    def report(self) -> Report:
        return self._report

    @property
    def default_archive_name(self) -> str:
        """저장 창에 미리 넣어 둘 이름. 예: '10월 급여명세서.zip'"""
        return f"{self._output_dir.name}.zip"

    def save_archive(self) -> None:
        """저장할 곳을 물어, 만든 PDF와 생성 결과 목록을 압축 파일 하나로 저장한다."""
        selected = filedialog.asksaveasfilename(
            parent=self,
            title="압축 파일로 저장",
            initialdir=self._output_dir.parent,
            initialfile=self.default_archive_name,
            defaultextension=".zip",
            filetypes=[("압축 파일", "*.zip")],
        )
        if not selected:
            return
        try:
            destination = write_result_archive(self._report, Path(selected))
        except ArchiveError as error:
            messagebox.showerror("압축 파일을 저장하지 못했습니다", str(error), parent=self)
            return
        messagebox.showinfo(
            "저장했습니다",
            f"{destination}\n\nPDF {len(self._report.succeeded)}개와 생성 결과 목록"
            f"({config.RESULT_LIST_FILENAME})을 담았습니다.",
            parent=self,
        )

    @property
    def pdf_table(self) -> ttk.Treeview | None:
        """만든 PDF 목록. 만든 PDF가 없으면 None."""
        return self._pdf_table

    def open_selected_pdf(self) -> None:
        """목록에서 고른 PDF를 PDF 보기 프로그램으로 연다. 고른 것이 없으면 아무것도 하지 않는다."""
        if self._pdf_table is None:
            return
        selection = self._pdf_table.selection()
        if not selection:
            return
        pdf = self._report.succeeded[int(selection[0])]
        if not pdf.is_file():
            messagebox.showerror(
                "PDF를 찾지 못했습니다",
                f"옮기거나 지웠는지 확인해 주세요: {pdf}",
                parent=self,
            )
            return
        try:
            open_file(pdf)
        except (OSError, subprocess.CalledProcessError):
            messagebox.showerror("PDF를 열 수 없습니다", f"직접 열어 주세요: {pdf}", parent=self)

    def _open_clicked_pdf(self, event: tk.Event) -> str | None:
        """두 번 누른 줄을 고르고 연다. 제목 줄이나 빈 곳을 누르면 무시한다."""
        assert self._pdf_table is not None
        row = self._pdf_table.identify_row(event.y)
        if not row:
            return None
        self._pdf_table.selection_set(row)
        self.open_selected_pdf()
        return "break"

    def _open_selected_pdf_on_key(self, _event: tk.Event) -> str:
        """목록에서 Enter: 고른 PDF가 있으면 그것을, 없으면 창 전체의 Enter처럼 결과 폴더를 연다."""
        if self._pdf_table is not None and self._pdf_table.selection():
            self.open_selected_pdf()
        else:
            self.default_action()
        return "break"

    def _open_output_dir(self) -> None:
        try:
            open_folder(self._output_dir)
        except (OSError, subprocess.CalledProcessError):
            messagebox.showerror(
                "폴더를 열 수 없습니다", f"직접 열어 주세요: {self._output_dir}", parent=self
            )


def open_folder(path: Path) -> None:
    """운영체제의 파일 탐색기로 폴더를 연다."""
    _open_with_system(path)


def open_file(path: Path) -> None:
    """운영체제에 정해진 프로그램(PDF 보기 프로그램 등)으로 파일을 연다."""
    _open_with_system(path)


def _open_with_system(path: Path) -> None:
    if sys.platform == "win32":
        os.startfile(path)
    elif sys.platform == "darwin":
        subprocess.run(["open", str(path)], check=True)
    else:
        subprocess.run(["xdg-open", str(path)], check=True)

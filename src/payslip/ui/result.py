"""④ 완료 화면: 결과 요약, 실패 건 목록, 실패한 직원만 다시 만들기, 압축 파일로 저장,
결과 폴더 열기 버튼.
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
from payslip.ui.messages import format_report_summary
from payslip.ui.theme import HINT, PRIMARY, STRONG, TITLE

RETRY_TEXT = "실패한 직원만 다시 만들기"
RESUME_TEXT = "남은 직원 이어서 만들기"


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

        if report.failed:
            failure_box = ttk.LabelFrame(
                self, text=f"만들지 못한 직원 {len(report.failed)}명", padding=(12, 8)
            )
            failure_box.pack(fill="both", expand=True)
            table = ttk.Treeview(
                failure_box, columns=("sheet", "reason"), show="headings", height=8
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

    def _open_output_dir(self) -> None:
        try:
            open_folder(self._output_dir)
        except (OSError, subprocess.CalledProcessError):
            messagebox.showerror(
                "폴더를 열 수 없습니다", f"직접 열어 주세요: {self._output_dir}", parent=self
            )


def open_folder(path: Path) -> None:
    """운영체제의 파일 탐색기로 폴더를 연다."""
    if sys.platform == "win32":
        os.startfile(path)
    elif sys.platform == "darwin":
        subprocess.run(["open", str(path)], check=True)
    else:
        subprocess.run(["xdg-open", str(path)], check=True)

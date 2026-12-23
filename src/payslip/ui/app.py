"""메인 창. 파일 선택 → 미리보기 → 생성 → 완료의 4단계 화면을 전환한다.

PDF 생성은 오래 걸리므로 별도 스레드에서 돌리고, 진행 상황은 큐로 받아 화면 스레드에서 그린다.
(tkinter 위젯은 화면 스레드에서만 건드려야 한다.)
"""

import queue
import sys
import threading
import tkinter as tk
from collections.abc import Callable, Collection
from dataclasses import replace
from pathlib import Path
from tkinter import messagebox, ttk

from payslip import __version__
from payslip.converters import get_converter
from payslip.converters.base import PdfConverter
from payslip.core import diagnostics
from payslip.core.pipeline import Report, build_preview, run_generation
from payslip.core.roster import MatchedEmployee, RosterFormatError
from payslip.core.settings import (
    LastSettings,
    clear_settings,
    default_settings_path,
    load_settings,
    save_settings,
)
from payslip.core.warmup import start_warmup
from payslip.core.workbook import WorkbookOpenError
from payslip.ui.attention import call_attention
from payslip.ui.dpi import enable_dpi_awareness, scaled
from payslip.ui.drop_zone import FileSelectFrame, FileSelection
from payslip.ui.icon import WINDOW_ICON_SIZES, icon_png
from payslip.ui.keys import ENTER_KEYS
from payslip.ui.log_export import show_error_and_offer_log
from payslip.ui.messages import format_done_title, format_progress_title
from payslip.ui.preview import PreviewFrame
from payslip.ui.progress import ProgressFrame
from payslip.ui.result import ResultFrame
from payslip.ui.theme import (
    CURRENT_STEP,
    KICKER,
    MASTHEAD,
    STEP,
    apply_theme,
    rule,
)

WINDOW_TITLE = "급여명세서 PDF 만들기"
SERVICE_KICKER = "PAYSLIP  ·  PDF"
# 문의할 때 어느 버전인지 알 수 있게 머리 오른쪽 위에 작게 보여 준다.
VERSION_TEXT = f"v{__version__}"
STEP_NAMES = ("파일 선택", "미리보기", "만들기", "완료")
WINDOW_SIZE = (720, 680)  # 100% 배율 기준 (너비, 높이)
MIN_WINDOW_SIZE = (720, 620)
SCREEN_MARGIN = 80  # 작업 표시줄·창 제목 줄 몫으로 남겨 둘 높이
QUEUE_POLL_MS = 100
WINDOW_SHOWN_NOTE = "창이 보임"  # scripts/measure_startup.py가 켜지는 시간을 잴 때 찾는다


class App:
    """화면 전환과 백그라운드 생성 작업을 관리한다."""

    def __init__(
        self,
        root: tk.Tk,
        converter_factory: Callable[[], PdfConverter] = get_converter,
        settings_path: Path | None = None,
    ) -> None:
        """settings_path를 주면 지난번에 고른 위치를 그 파일에서 읽고, 고를 때마다 저장한다.

        주지 않으면 아무것도 기억하지 않는다. (테스트가 실제 사용자 설정을 건드리지 않게)
        """
        self.root = root
        self._converter_factory = converter_factory
        self._settings_path = settings_path
        self._settings = load_settings(settings_path) if settings_path else LastSettings()
        self._events: queue.Queue[tuple] = queue.Queue()
        self._current: ttk.Frame | None = None
        self._progress_frame: ProgressFrame | None = None
        self._is_generating = False
        # '실패한 직원만 다시 만들기'에 쓴다: 마지막으로 고른 파일,
        # 마지막 생성의 귀속연도·귀속월·결과 폴더
        self._last_selection: FileSelection | None = None
        self._last_run: tuple[int | None, int, Path] | None = None

        root.title(WINDOW_TITLE)
        self._window_icons = _set_window_icon(root)
        # 화면에서 처리하다 생긴 뜻밖의 오류도 기록하고 알린다.
        # (Tk 기본은 창 없는 실행 파일에서 보이지 않는 곳에 출력만 한다)
        root.report_callback_exception = self.report_unexpected_error
        # 만드는 중에 창을 닫으면 화면 없는 Excel과 암호를 푼 임시 파일이 남을 수 있어 막는다.
        root.protocol("WM_DELETE_WINDOW", self.request_close)
        if sys.platform == "darwin":
            root.createcommand("::tk::mac::Quit", self.request_close)  # Cmd+Q
        self._window_size = _fit_to_screen(root, WINDOW_SIZE)
        root.geometry("{}x{}".format(*self._window_size))
        root.minsize(*_fit_to_screen(root, MIN_WINDOW_SIZE))
        apply_theme(root)
        # 마우스 없이도 쓸 수 있게: Enter는 지금 화면의 주요 버튼, Esc는 '이전'
        for sequence in ENTER_KEYS:
            root.bind(sequence, self.press_enter)
        root.bind("<Escape>", self.press_escape)
        self._step_labels = self._build_masthead()
        self.show_file_select()

    @property
    def current_frame(self) -> ttk.Frame | None:
        return self._current

    @property
    def current_step(self) -> int:
        """지금 화면이 몇 번째 단계인지 (0부터)."""
        return self._step

    def _build_masthead(self) -> list[ttk.Label]:
        """모든 화면 위에 남는 머리: 서비스명(명조)·버전과 4단계 중 지금 위치."""
        masthead = ttk.Frame(self.root, padding=(28, 20, 28, 0))
        masthead.pack(fill="x")
        kicker_row = ttk.Frame(masthead)
        kicker_row.pack(fill="x")
        ttk.Label(kicker_row, text=SERVICE_KICKER, style=KICKER).pack(side="left")
        self.version_label = ttk.Label(kicker_row, text=VERSION_TEXT, style=STEP)
        self.version_label.pack(side="right")
        row = ttk.Frame(masthead)
        row.pack(fill="x", pady=(2, 12))
        ttk.Label(row, text=WINDOW_TITLE, style=MASTHEAD).pack(side="left")
        steps = ttk.Frame(row)
        steps.pack(side="right", anchor="s", pady=(0, 4))
        labels = []
        for number, name in enumerate(STEP_NAMES, start=1):
            label = ttk.Label(steps, text=f"{number}  {name}", style=STEP)
            label.pack(side="left", padx=(14, 0))
            labels.append(label)
        rule(masthead).pack(fill="x")
        self._step = 0
        return labels

    def _set_step(self, step: int) -> None:
        self._step = step
        for index, label in enumerate(self._step_labels):
            label.configure(style=CURRENT_STEP if index == step else STEP)

    def press_enter(self, event: object = None) -> str:
        """Enter: 초점이 버튼에 있으면 그 버튼을, 아니면 지금 화면의 주요 버튼을 누른다."""
        focused = getattr(event, "widget", None)
        if isinstance(focused, ttk.Button):
            if focused.instate(["!disabled"]):
                focused.invoke()
        else:
            _call_if_present(self._current, "default_action")
        return "break"

    def press_escape(self, event: object = None) -> str:
        """Esc: 지금 화면에 '이전'이 있으면 누른다."""
        _call_if_present(self._current, "back_action")
        return "break"

    @property
    def settings(self) -> LastSettings:
        """지금 기억하고 있는 위치."""
        return self._settings

    def _remember(self, **changes: object) -> None:
        self._settings = replace(self._settings, **changes)  # type: ignore[arg-type]
        if self._settings_path is not None:
            save_settings(self._settings_path, self._settings)

    def forget_settings(self) -> None:
        """'기억 지우기': 기억한 위치를 모두 지운다."""
        self._settings = LastSettings()
        if self._settings_path is not None:
            clear_settings(self._settings_path)

    @property
    def is_generating(self) -> bool:
        return self._is_generating

    def request_stop(self) -> None:
        """만드는 중이면 '멈추기'를 누른 것과 같다. 지금 만드는 직원까지만 만든다."""
        if self._is_generating and self._progress_frame is not None:
            self._progress_frame.request_stop()

    def request_close(self) -> None:
        """창 닫기. 만드는 중이면 닫지 않고, 기다리거나 '멈추기'를 누르라고 안내한다."""
        if self._is_generating:
            messagebox.showinfo(
                "아직 만드는 중입니다",
                "급여명세서를 다 만들 때까지 기다리거나 '멈추기'를 눌러 주세요. "
                "끝나면 창을 닫을 수 있습니다.",
                parent=self.root,
            )
            return
        self.root.destroy()

    def report_unexpected_error(
        self, kind: type[BaseException], error: BaseException, trace: object
    ) -> None:
        """버튼을 누르는 등 화면 처리 중 생긴 뜻밖의 오류. 기록하고 담당자에게 알린다."""
        diagnostics.note_error("화면 처리 중 오류", error)
        show_error_and_offer_log(
            self.root,
            "문제가 생겼습니다",
            f"처리하지 못한 오류가 생겼습니다({kind.__name__}). "
            "같은 일이 반복되면 프로그램을 다시 켜 주세요.",
        )

    def _show(self, frame: ttk.Frame, step: int) -> None:
        diagnostics.note(f"화면: {STEP_NAMES[step]}")
        if self._current is not None:
            self._current.destroy()
        self._current = frame
        self.root.title(WINDOW_TITLE)
        self._set_step(step)
        frame.pack(fill="both", expand=True)
        self._grow_to_fit_content()
        # 화면이 바뀌면 그 화면에서 가장 먼저 쓸 곳으로 키보드 초점을 옮긴다.
        initial_focus = getattr(frame, "initial_focus", None)
        if initial_focus is not None:
            initial_focus.focus_set()

    def _grow_to_fit_content(self) -> None:
        """화면 내용이 창보다 크면 화면을 넘지 않는 선에서 창을 키운다. 줄이지는 않는다.

        Windows는 한글 글꼴이 Mac보다 커서 미리보기 화면이 기본 창 크기를 넘을 수 있다.
        """
        self.root.update_idletasks()
        width = max(self._window_size[0], self.root.winfo_width(), self.root.winfo_reqwidth())
        height = max(self._window_size[1], self.root.winfo_height(), self.root.winfo_reqheight())
        wanted = _clamp_to_screen(self.root, (width, height))
        if wanted != self._window_size:
            self._window_size = wanted
            self.root.geometry("{}x{}".format(*wanted))

    # ① 파일 선택
    def show_file_select(self, selection: FileSelection | None = None) -> None:
        """selection을 주면 그 파일을 고른 채로 연다. (미리보기에서 돌아올 때)"""
        self._show(
            FileSelectFrame(
                self.root,
                on_next=self.show_preview,
                last=self._settings,
                on_forget=self.forget_settings,
                selection=selection,
            ),
            step=0,
        )

    # ② 미리보기
    def show_preview(
        self,
        selection: FileSelection,
        selected_sheets: Collection[str] | None = None,
        pay_period: int | None = None,
        base_dir: Path | None = None,
        pay_year: int | None = None,
        previous: PreviewFrame | None = None,
    ) -> None:
        """파일을 읽어 미리보기 화면을 띄운다. 읽지 못하면 안내만 하고 지금 화면에 머문다.

        selected_sheets·pay_year·pay_period·base_dir·previous는 PreviewFrame에 그대로 넘긴다.
        """
        try:
            preview = build_preview(
                selection.workbook_path,
                selection.roster_path,
                selection.roster_sheet,
                workbook_password=selection.workbook_password,
                roster_password=selection.roster_password,
            )
        except (WorkbookOpenError, RosterFormatError) as error:
            diagnostics.note_error("파일 읽기 실패", error)
            messagebox.showerror("파일을 읽을 수 없습니다", str(error), parent=self.root)
            return
        if not preview.sheets.employee_sheets:
            messagebox.showwarning(
                "직원 시트가 없습니다",
                "급여대장에서 직원 시트를 찾지 못했습니다.",
                parent=self.root,
            )
            return
        self._last_selection = selection
        # 암호는 넘기지 않는다. 폴더·파일 위치와 명부를 어디서 읽었는지만 기억한다.
        is_roster_separate = selection.roster_sheet is None
        self._remember(
            workbook_dir=selection.workbook_path.parent,
            is_roster_separate=is_roster_separate,
            roster_sheet=selection.roster_sheet or self._settings.roster_sheet,
            roster_path=selection.roster_path if is_roster_separate else self._settings.roster_path,
        )
        remembered_base_dir = self._settings.output_base_dir
        if remembered_base_dir is not None and not remembered_base_dir.is_dir():
            remembered_base_dir = None
        self._show(
            PreviewFrame(
                self.root,
                preview,
                on_back=lambda: self.show_file_select(selection),
                on_generate=self.start_generate,
                selected_sheets=selected_sheets,
                pay_period=pay_period,
                base_dir=base_dir,
                remembered_base_dir=remembered_base_dir,
                pay_year=pay_year,
                on_reload=self.reload_preview,
                previous=previous,
            ),
            step=1,
        )

    def reload_preview(self) -> None:
        """'다시 읽기': 담당자가 엑셀에서 고쳐 저장한 급여대장·명부를 다시 읽는다.

        읽지 못하면 안내만 하고 보던 화면을 그대로 둔다.
        """
        if self._last_selection is not None:
            self.show_preview(self._last_selection, previous=self._current_preview_frame())

    # ③ 생성 (백그라운드)
    def start_generate(
        self,
        employees: list[MatchedEmployee],
        pay_period: int,
        output_dir: Path,
        replace_sheets: Collection[str] = (),
        kept_count: int = 0,
    ) -> None:
        """replace_sheets의 직원은 기존 PDF를 새로 만든다. kept_count는 건너뛴 직원 수다."""
        frame = self._current_preview_frame()
        preview = frame.preview
        self._is_generating = True
        self._last_run = (frame.pay_year, pay_period, output_dir)
        self._remember(output_base_dir=output_dir.parent)
        stop_requested = threading.Event()  # 생성마다 새로 만들어, 지난번 멈춤이 남지 않게 한다
        self._progress_frame = ProgressFrame(
            self.root, total=len(employees), on_stop=stop_requested.set
        )
        self._show(self._progress_frame, step=2)

        def work() -> None:
            # 변환기는 run_generation이 이 스레드에서 만들고 이 스레드에서 닫는다.
            # (Excel 조작은 Excel을 띄운 스레드에서만 할 수 있다)
            try:
                report = run_generation(
                    preview,
                    employees,
                    pay_period,
                    output_dir,
                    self._converter_factory,
                    on_progress=lambda *args: self._events.put(("progress", *args)),
                    should_stop=stop_requested.is_set,
                    replace_sheets=replace_sheets,
                )
            except Exception as error:  # 화면이 멈추지 않도록 모든 오류를 화면 스레드로 넘긴다
                diagnostics.note_error("생성 중단", error)
                self._events.put(("error", type(error).__name__))
            else:
                report = replace(report, kept_count=kept_count)
                self._events.put(("done", report, output_dir))

        # daemon이 아닌 스레드라, 프로그램이 끝나려 해도 정리(finally)까지 마친 뒤에 끝난다.
        threading.Thread(target=work).start()
        self.root.after(QUEUE_POLL_MS, self._poll_events)

    def _current_preview_frame(self) -> PreviewFrame:
        if not isinstance(self._current, PreviewFrame):
            raise RuntimeError("미리보기 화면에서만 할 수 있는 일입니다.")
        return self._current

    def _poll_events(self) -> None:
        while True:
            try:
                event = self._events.get_nowait()
            except queue.Empty:
                break
            kind = event[0]
            if kind == "progress" and self._progress_frame is not None:
                self._progress_frame.update_progress(*event[1:])
                # 창을 내려 두어도 작업 표시줄에서 얼마나 되었는지 보인다. (직원 이름은 넣지 않는다)
                self.root.title(format_progress_title(event[1], event[2], WINDOW_TITLE))
            elif kind == "done":
                self._is_generating = False
                self.show_result(event[1], event[2])
                self._announce_finish(event[1])
                return
            elif kind == "error":
                self._is_generating = False
                self._announce_finish(None)
                show_error_and_offer_log(
                    self.root,
                    "생성 중 오류가 발생했습니다",
                    f"작업을 끝내지 못했습니다({event[1]}). 처음부터 다시 시도해 주세요.",
                )
                self.show_file_select(self._last_selection)
                return
        self.root.after(QUEUE_POLL_MS, self._poll_events)

    def _announce_finish(self, report: Report | None) -> None:
        """만들기가 끝났음을 창 제목으로 알리고, 담당자가 다른 창을 보고 있으면 불러 준다."""
        self.root.title(format_done_title(report, WINDOW_TITLE))
        call_attention(self.root)

    # ④ 완료
    def show_result(self, report: Report, output_dir: Path) -> None:
        self._progress_frame = None
        self._show(
            ResultFrame(
                self.root,
                report,
                output_dir,
                on_restart=self.show_file_select,
                on_retry_failed=lambda: self.retry_failed(report),
            ),
            step=3,
        )

    def retry_failed(self, report: Report) -> None:
        """같은 파일을 다시 읽어, 만들지 못한 직원만 골라 둔 미리보기를 띄운다.

        담당자가 급여대장·명부를 고친 뒤 누르므로 파일은 처음부터 다시 읽는다.
        귀속연월과 결과 폴더는 지난번 값을 이어 쓴다.
        """
        if self._last_selection is None or self._last_run is None:
            self.show_file_select()
            return
        pay_year, pay_period, output_dir = self._last_run
        self.show_preview(
            self._last_selection,
            selected_sheets={failure.sheet_name for failure in report.failed},
            pay_period=pay_period,
            base_dir=output_dir.parent,
            pay_year=pay_year,
        )


def _call_if_present(frame: object, name: str) -> None:
    action = getattr(frame, name, None)
    if callable(action):
        action()


def _fit_to_screen(root: tk.Misc, size: tuple[int, int]) -> tuple[int, int]:
    """100% 배율 기준 창 크기를 지금 배율에 맞춰 키우되, 화면보다 커지지 않게 한다."""
    return _clamp_to_screen(root, (scaled(root, size[0]), scaled(root, size[1])))


def _clamp_to_screen(root: tk.Misc, size: tuple[int, int]) -> tuple[int, int]:
    """픽셀 크기를 화면 안에 들어가게 줄인다. (아래쪽은 작업 표시줄·Dock 자리를 남긴다)"""
    max_height = root.winfo_screenheight() - scaled(root, SCREEN_MARGIN)
    return min(size[0], root.winfo_screenwidth()), min(size[1], max_height)


def create_root() -> tk.Tk:
    """프로그램 창을 만들고, 가능하면 파일 끌어다 놓기(tkdnd)를 켠다.

    Windows 화면 배율을 따르도록 창을 만들기 전에 알린다. (안 그러면 125% 이상에서 글자가 흐릿하다)
    tkinterdnd2가 없거나 이 PC에서 tkdnd를 불러오지 못해도 창은 뜬다. ('찾아보기'만 쓸 수 있다)
    """
    enable_dpi_awareness()
    root = tk.Tk()
    try:
        from tkinterdnd2 import TkinterDnD

        TkinterDnD.require(root)
    except (ImportError, RuntimeError, tk.TclError):
        pass
    return root


def main() -> None:
    """문제 해결용 기록을 시작하고 프로그램 창을 띄운다.

    켜지다가 멈춰도 기록 폴더에 오류 종류와 코드 위치가 남는다.
    (창 없는 실행 파일이라 달리 볼 곳이 없다)
    """
    diagnostics.start_log(diagnostics.default_log_dir())
    threading.excepthook = lambda args: diagnostics.note_error("작업 스레드 오류", args.exc_value)
    try:
        root = create_root()
        App(root, settings_path=default_settings_path())
        root.update()  # 창을 먼저 그린 뒤, 오래 걸리는 라이브러리를 뒤에서 불러온다
        diagnostics.note(WINDOW_SHOWN_NOTE)
        start_warmup()
        root.mainloop()
    except Exception as error:
        diagnostics.note_error("프로그램이 멈춤", error)
        raise
    diagnostics.note("프로그램 끝")


def _set_window_icon(root: tk.Tk) -> list[tk.PhotoImage]:
    """창 제목 줄·작업 표시줄의 아이콘을 프로그램 아이콘으로 바꾼다.

    돌려준 그림을 어딘가에 들고 있어야 Tk가 지우지 않는다. 그리지 못해도 프로그램은 그대로 켠다.
    """
    try:
        icons = [tk.PhotoImage(master=root, data=icon_png(size)) for size in WINDOW_ICON_SIZES]
        root.iconphoto(True, *icons)
    except tk.TclError:
        return []
    return icons

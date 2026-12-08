"""ui/result.py 테스트. 완료 화면의 버튼을 확인한다.

화면을 띄울 수 없는 환경(디스플레이 없는 서버 등)에서는 건너뛴다.
"""

import zipfile
from pathlib import Path

import pytest
from make_fixtures import write_blank_pdf
from tk_helpers import make_hidden_root

from payslip.core.pipeline import Failure, Report
from payslip.ui import result as result_module
from payslip.ui.result import ResultFrame

RETRY_TEXT = "실패한 직원만 다시 만들기"


@pytest.fixture
def root():
    window = make_hidden_root()
    yield window
    window.destroy()


def _button_texts(frame: ResultFrame) -> list[str]:
    texts = []
    stack = list(frame.winfo_children())
    while stack:
        widget = stack.pop()
        stack.extend(widget.winfo_children())
        if widget.winfo_class() == "TButton":
            texts.append(widget.cget("text"))
    return texts


def _find_button(frame: ResultFrame, text: str):
    stack = list(frame.winfo_children())
    while stack:
        widget = stack.pop()
        stack.extend(widget.winfo_children())
        if widget.winfo_class() == "TButton" and widget.cget("text") == text:
            return widget
    raise AssertionError(f"'{text}' 버튼이 없습니다.")


def test_result_with_failures_shows_retry_button_and_calls_it(root, tmp_path):
    calls: list[bool] = []
    report = Report((Path("a.pdf"),), (Failure("이영희", "이유"),))

    frame = ResultFrame(
        root, report, tmp_path, on_restart=lambda: None, on_retry_failed=lambda: calls.append(True)
    )
    button = _find_button(frame, RETRY_TEXT)
    button.invoke()

    assert calls == [True]


def test_result_all_succeeded_has_no_retry_button(root, tmp_path):
    frame = ResultFrame(
        root,
        Report((Path("a.pdf"),), ()),
        tmp_path,
        on_restart=lambda: None,
        on_retry_failed=lambda: None,
    )

    assert RETRY_TEXT not in _button_texts(frame)


def test_result_without_retry_handler_has_no_retry_button(root, tmp_path):
    frame = ResultFrame(
        root, Report((), (Failure("이영희", "이유"),)), tmp_path, on_restart=lambda: None
    )

    assert RETRY_TEXT not in _button_texts(frame)


def test_save_archive_writes_zip_to_chosen_place(root, tmp_path, monkeypatch):
    output_dir = tmp_path / "10월 급여명세서"
    output_dir.mkdir()
    pdf = write_blank_pdf(output_dir / "10월 급여명세서(김철수).pdf")
    asked: list[dict] = []
    destination = tmp_path / "보낼 파일.zip"
    monkeypatch.setattr(
        result_module.filedialog,
        "asksaveasfilename",
        lambda **options: asked.append(options) or str(destination),
    )
    shown: list[str] = []
    monkeypatch.setattr(
        result_module.messagebox, "showinfo", lambda title, *args, **kwargs: shown.append(title)
    )
    frame = ResultFrame(root, Report((pdf,), (), ("김철수",)), output_dir, on_restart=lambda: None)

    frame.save_archive()

    assert asked[0]["initialfile"] == "10월 급여명세서.zip"
    assert asked[0]["initialdir"] == tmp_path
    with zipfile.ZipFile(destination) as archive:
        assert pdf.name in archive.namelist()
    assert shown == ["저장했습니다"]


def test_save_archive_cancelled_writes_nothing(root, tmp_path, monkeypatch):
    monkeypatch.setattr(result_module.filedialog, "asksaveasfilename", lambda **options: "")
    called: list[bool] = []
    monkeypatch.setattr(result_module, "write_result_archive", lambda *args: called.append(True))
    frame = ResultFrame(root, Report((), ()), tmp_path / "out", on_restart=lambda: None)

    frame.save_archive()

    assert called == []


def test_save_archive_error_shows_message(root, tmp_path, monkeypatch):
    missing = tmp_path / "out" / "없는 파일.pdf"
    monkeypatch.setattr(
        result_module.filedialog,
        "asksaveasfilename",
        lambda **options: str(tmp_path / "결과.zip"),
    )
    errors: list[str] = []
    monkeypatch.setattr(
        result_module.messagebox, "showerror", lambda title, *args, **kwargs: errors.append(title)
    )
    frame = ResultFrame(root, Report((missing,), ()), tmp_path / "out", on_restart=lambda: None)

    frame.save_archive()

    assert errors == ["압축 파일을 저장하지 못했습니다"]
    assert not (tmp_path / "결과.zip").exists()


def test_save_archive_without_zip_suffix_reports_saved_zip_path(root, tmp_path, monkeypatch):
    monkeypatch.setattr(
        result_module.filedialog, "asksaveasfilename", lambda **options: str(tmp_path / "결과")
    )
    messages: list[str] = []
    monkeypatch.setattr(
        result_module.messagebox,
        "showinfo",
        lambda title, message, **kwargs: messages.append(message),
    )
    frame = ResultFrame(root, Report((), ()), tmp_path / "out", on_restart=lambda: None)

    frame.save_archive()

    assert (tmp_path / "결과.zip").is_file()
    assert str(tmp_path / "결과.zip") in messages[0]


def _labels(frame: ResultFrame) -> list[str]:
    return [w.cget("text") for w in frame.winfo_children() if w.winfo_class() == "TLabel"]


def test_result_stopped_shows_title_and_resume_button(root, tmp_path):
    calls: list[bool] = []
    report = Report(
        (Path("a.pdf"),),
        (Failure("이영희", "멈춰서 만들지 않았습니다.", stopped=True),),
        stopped=True,
    )

    frame = ResultFrame(
        root, report, tmp_path, on_restart=lambda: None, on_retry_failed=lambda: calls.append(True)
    )

    assert "중간에 멈췄습니다" in _labels(frame)
    assert RETRY_TEXT not in _button_texts(frame)
    button = _find_button(frame, result_module.RESUME_TEXT)
    button.invoke()
    assert calls == [True]


def test_result_failures_without_stop_keep_retry_title(root, tmp_path):
    report = Report((Path("a.pdf"),), (Failure("이영희", "이유"),))

    frame = ResultFrame(
        root, report, tmp_path, on_restart=lambda: None, on_retry_failed=lambda: None
    )

    assert "일부 직원은 만들지 못했습니다" in _labels(frame)
    assert result_module.RESUME_TEXT not in _button_texts(frame)


def _report_with_pdfs(output_dir: Path) -> Report:
    output_dir.mkdir(exist_ok=True)
    first = write_blank_pdf(output_dir / "10월 급여명세서(김철수).pdf")
    second = write_blank_pdf(output_dir / "10월 급여명세서(박영수).pdf")
    return Report((first, second), (), ("김철수", "박영수"))


def test_result_lists_made_pdfs_by_file_name(root, tmp_path):
    report = _report_with_pdfs(tmp_path / "out")

    frame = ResultFrame(root, report, tmp_path / "out", on_restart=lambda: None)

    table = frame.pdf_table
    assert [table.item(row, "values")[0] for row in table.get_children()] == [
        "10월 급여명세서(김철수).pdf",
        "10월 급여명세서(박영수).pdf",
    ]


def test_result_without_pdfs_has_no_pdf_list(root, tmp_path):
    frame = ResultFrame(
        root, Report((), (Failure("이영희", "이유"),)), tmp_path, on_restart=lambda: None
    )

    assert frame.pdf_table is None


def test_open_selected_pdf_opens_that_file(root, tmp_path, monkeypatch):
    report = _report_with_pdfs(tmp_path / "out")
    opened: list[Path] = []
    monkeypatch.setattr(result_module, "open_file", opened.append)
    frame = ResultFrame(root, report, tmp_path / "out", on_restart=lambda: None)

    frame.pdf_table.selection_set("1")
    frame.open_selected_pdf()

    assert opened == [report.succeeded[1]]


def test_open_selected_pdf_without_selection_does_nothing(root, tmp_path, monkeypatch):
    report = _report_with_pdfs(tmp_path / "out")
    opened: list[Path] = []
    monkeypatch.setattr(result_module, "open_file", opened.append)
    frame = ResultFrame(root, report, tmp_path / "out", on_restart=lambda: None)

    frame.open_selected_pdf()

    assert opened == []


def test_open_selected_pdf_missing_file_shows_message(root, tmp_path, monkeypatch):
    report = _report_with_pdfs(tmp_path / "out")
    report.succeeded[0].unlink()
    opened: list[Path] = []
    errors: list[str] = []
    monkeypatch.setattr(result_module, "open_file", opened.append)
    monkeypatch.setattr(
        result_module.messagebox, "showerror", lambda title, *args, **kwargs: errors.append(title)
    )
    frame = ResultFrame(root, report, tmp_path / "out", on_restart=lambda: None)

    frame.pdf_table.selection_set("0")
    frame.open_selected_pdf()

    assert opened == []
    assert errors == ["PDF를 찾지 못했습니다"]


def test_open_selected_pdf_failure_shows_message(root, tmp_path, monkeypatch):
    report = _report_with_pdfs(tmp_path / "out")
    errors: list[str] = []

    def fail(path: Path) -> None:
        raise OSError("연결된 프로그램 없음")

    monkeypatch.setattr(result_module, "open_file", fail)
    monkeypatch.setattr(
        result_module.messagebox, "showerror", lambda title, *args, **kwargs: errors.append(title)
    )
    frame = ResultFrame(root, report, tmp_path / "out", on_restart=lambda: None)

    frame.pdf_table.selection_set("0")
    frame.open_selected_pdf()

    assert errors == ["PDF를 열 수 없습니다"]


@pytest.mark.parametrize(
    "report",
    [Report((Path("a.pdf"),), ()), Report((), (Failure("이영희", "이유"),))],
    ids=["모두 성공", "모두 실패"],
)
def test_result_always_has_save_log_button(root, tmp_path, monkeypatch, report):
    saved: list[object] = []
    monkeypatch.setattr(result_module, "save_log", saved.append)
    frame = ResultFrame(root, report, tmp_path, on_restart=lambda: None)

    _find_button(frame, "문제 기록 저장…").invoke()

    assert saved == [frame]

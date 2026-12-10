"""ui/log_export.py 테스트. '문제 기록 저장…'이 이번 실행의 기록을 고른 곳에 저장하는지 확인한다."""

import pytest

from payslip.core import diagnostics
from payslip.core.diagnostics import DiagnosticLog
from payslip.ui import dialogs as dialogs_module
from payslip.ui import log_export


@pytest.fixture(autouse=True)
def fresh_log():
    previous = diagnostics.current_log()
    log = DiagnosticLog()
    diagnostics._set_current(log)
    log.note("생성 시작: 직원 3명")
    yield log
    diagnostics._set_current(previous)


@pytest.fixture
def dialogs(monkeypatch):
    """파일 저장 창·알림 창을 가짜로 바꾸고, 무엇이 불렸는지 모은다."""
    calls: dict[str, list] = {"save": [], "info": [], "error": [], "ask": []}
    answers = {"save": "", "ask": False}
    monkeypatch.setattr(
        dialogs_module.filedialog,
        "asksaveasfilename",
        lambda **options: calls["save"].append(options) or answers["save"],
    )
    monkeypatch.setattr(
        log_export.messagebox, "showinfo", lambda title, *a, **k: calls["info"].append(title)
    )
    monkeypatch.setattr(
        log_export.messagebox, "showerror", lambda title, *a, **k: calls["error"].append(title)
    )
    monkeypatch.setattr(
        log_export.messagebox,
        "askyesno",
        lambda title, message, **k: calls["ask"].append(message) or answers["ask"],
    )
    return calls, answers


def test_save_log_writes_this_run_to_chosen_file(dialogs, fresh_log, tmp_path):
    calls, answers = dialogs
    answers["save"] = str(tmp_path / "보낼 기록.txt")

    saved = log_export.save_log(None)

    assert saved == tmp_path / "보낼 기록.txt"
    assert saved.read_text(encoding="utf-8") == fresh_log.text()
    assert calls["save"][0]["initialfile"].startswith("문제 기록 ")
    assert calls["save"][0]["defaultextension"] == ".txt"
    assert calls["info"] == ["저장했습니다"]


def test_save_log_cancelled_saves_nothing(dialogs):
    calls, _answers = dialogs

    assert log_export.save_log(None) is None
    assert calls["info"] == [] and calls["error"] == []


def test_save_log_unwritable_place_shows_message(dialogs, tmp_path):
    calls, answers = dialogs
    answers["save"] = str(tmp_path / "없는 폴더" / "기록.txt")

    assert log_export.save_log(None) is None
    assert calls["error"] == ["문제 기록을 저장하지 못했습니다"]


@pytest.mark.parametrize("agreed", [True, False])
def test_show_error_and_offer_log_saves_only_when_agreed(dialogs, tmp_path, agreed):
    calls, answers = dialogs
    answers["ask"] = agreed
    answers["save"] = str(tmp_path / "기록.txt")

    log_export.show_error_and_offer_log(None, "오류", "작업을 끝내지 못했습니다.")

    assert log_export.ASK_SAVE_LOG in calls["ask"][0]
    assert (tmp_path / "기록.txt").exists() is agreed

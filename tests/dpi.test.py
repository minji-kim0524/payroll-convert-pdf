"""ui/dpi.py 테스트.

Windows에 화면 배율을 알리는 부분은 가짜 DLL로, 크기 키우기는 tk scaling을 바꿔 확인한다.
"""

import tkinter
from tkinter import ttk

import pytest
from tk_helpers import make_hidden_root

from payslip.ui import app as app_module
from payslip.ui import dpi
from payslip.ui.app import MIN_WINDOW_SIZE, WINDOW_SIZE, App, _fit_to_screen
from payslip.ui.dpi import (
    PROCESS_SYSTEM_DPI_AWARE,
    enable_dpi_awareness,
    scaled,
    ui_scale,
)
from payslip.ui.theme import apply_theme


class FakeShcore:
    def __init__(self, fail=False):
        self.fail = fail
        self.calls = []

    def SetProcessDpiAwareness(self, value):  # noqa: N802 (Windows API 이름 그대로)
        self.calls.append(value)
        if self.fail:
            raise OSError("E_ACCESSDENIED")


class FakeUser32:
    def __init__(self, result=1):
        self.result = result
        self.calls = 0

    def SetProcessDPIAware(self):  # noqa: N802
        self.calls += 1
        return self.result


def fake_dlls(monkeypatch, **dlls):
    def load(name):
        if name not in dlls:
            raise OSError(f"{name} 없음")
        return dlls[name]

    monkeypatch.setattr(dpi, "_load_dll", load)


def test_enable_dpi_awareness_skips_other_platforms(monkeypatch):
    shcore = FakeShcore()
    fake_dlls(monkeypatch, shcore=shcore)
    assert enable_dpi_awareness(platform="darwin") is False
    assert shcore.calls == []


def test_enable_dpi_awareness_uses_system_aware_on_windows(monkeypatch):
    shcore = FakeShcore()
    user32 = FakeUser32()
    fake_dlls(monkeypatch, shcore=shcore, user32=user32)
    assert enable_dpi_awareness(platform="win32") is True
    assert shcore.calls == [PROCESS_SYSTEM_DPI_AWARE]
    assert user32.calls == 0


def test_enable_dpi_awareness_falls_back_to_user32(monkeypatch):
    user32 = FakeUser32()
    fake_dlls(monkeypatch, shcore=FakeShcore(fail=True), user32=user32)
    assert enable_dpi_awareness(platform="win32") is True
    assert user32.calls == 1


def test_enable_dpi_awareness_returns_false_when_nothing_works(monkeypatch):
    fake_dlls(monkeypatch, user32=FakeUser32(result=0))
    assert enable_dpi_awareness(platform="win32") is False
    fake_dlls(monkeypatch)
    assert enable_dpi_awareness(platform="win32") is False


@pytest.fixture
def root():
    window = make_hidden_root()
    yield window
    window.destroy()


def set_screen_percent(window, percent):
    """Tk가 보는 화면 배율을 바꾼다. (tk scaling은 1포인트(1/72인치)의 픽셀 수)"""
    window.tk.call("tk", "scaling", dpi.BASE_DPI * percent / 100 / 72)


@pytest.mark.parametrize(("percent", "expected"), [(100, 1.0), (125, 1.25), (150, 1.5)])
def test_ui_scale_follows_screen_percent(root, percent, expected):
    set_screen_percent(root, percent)
    assert ui_scale(root) == pytest.approx(expected)
    assert scaled(root, 100) == round(100 * expected)


def test_ui_scale_never_shrinks_below_100_percent(root):
    root.tk.call("tk", "scaling", 1.0)  # Mac 기본: 72dpi
    assert ui_scale(root) == 1.0
    assert scaled(root, 720) == 720


def fake_screen(monkeypatch, window, width, height):
    monkeypatch.setattr(window, "winfo_screenwidth", lambda: width)
    monkeypatch.setattr(window, "winfo_screenheight", lambda: height)


def test_window_grows_with_screen_percent(root, monkeypatch):
    set_screen_percent(root, 150)
    fake_screen(monkeypatch, root, 2880, 1800)
    # 숨긴 창은 정한 크기를 바로 돌려주지 않으므로, 무엇으로 정했는지 기록한다.
    requested = []
    monkeypatch.setattr(root, "geometry", requested.append)
    App(root, converter_factory=lambda: None)
    assert requested == [f"{WINDOW_SIZE[0] * 3 // 2}x{WINDOW_SIZE[1] * 3 // 2}"]
    assert root.minsize() == (MIN_WINDOW_SIZE[0] * 3 // 2, MIN_WINDOW_SIZE[1] * 3 // 2)


def test_window_never_taller_than_screen(root, monkeypatch):
    set_screen_percent(root, 125)
    fake_screen(monkeypatch, root, 1366, 768)
    width, height = _fit_to_screen(root, WINDOW_SIZE)
    assert width == 900
    assert height == 768 - scaled(root, app_module.SCREEN_MARGIN)
    assert _fit_to_screen(root, MIN_WINDOW_SIZE)[1] == height


def test_theme_pixel_sizes_follow_screen_percent(root):
    set_screen_percent(root, 150)
    apply_theme(root)
    style = ttk.Style(root)
    assert int(style.lookup("Treeview", "rowheight")) == 39
    assert int(style.lookup("Horizontal.TProgressbar", "thickness")) == 15


def test_create_root_announces_dpi_awareness_before_making_window(monkeypatch):
    order = []
    monkeypatch.setattr(app_module, "enable_dpi_awareness", lambda: order.append("dpi"))

    class RecordingTk(tkinter.Tk):
        def __init__(self):
            order.append("window")
            super().__init__()
            self.withdraw()

    monkeypatch.setattr(app_module.tk, "Tk", RecordingTk)
    window = app_module.create_root()
    window.destroy()
    assert order[:2] == ["dpi", "window"]


def test_window_grows_when_content_is_taller(root, monkeypatch):
    set_screen_percent(root, 100)
    # 기본 크기와 최소 크기를 내용보다 작게 해서, 내용에 맞춰 커지는지 본다.
    monkeypatch.setattr(app_module, "WINDOW_SIZE", (720, 200))
    monkeypatch.setattr(app_module, "MIN_WINDOW_SIZE", (720, 100))
    fake_screen(monkeypatch, root, 1920, 1080)
    requested = []
    monkeypatch.setattr(root, "geometry", requested.append)
    App(root, converter_factory=lambda: None)
    width, height = (int(value) for value in requested[-1].split("x"))
    assert width == 720
    assert height == root.winfo_reqheight() > 200


def test_window_grows_only_up_to_screen(root, monkeypatch):
    set_screen_percent(root, 100)
    monkeypatch.setattr(app_module, "WINDOW_SIZE", (720, 200))
    monkeypatch.setattr(app_module, "MIN_WINDOW_SIZE", (720, 100))
    fake_screen(monkeypatch, root, 1024, 480)
    requested = []
    monkeypatch.setattr(root, "geometry", requested.append)
    App(root, converter_factory=lambda: None)
    assert root.winfo_reqheight() > 480 - app_module.SCREEN_MARGIN
    assert requested == ["720x200", f"720x{480 - app_module.SCREEN_MARGIN}"]

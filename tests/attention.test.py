"""ui/attention.py 테스트. 소리·Windows 깜박임은 가짜로 바꿔 끼워 확인한다."""

import ctypes
from types import SimpleNamespace

import pytest

from payslip.ui import attention
from payslip.ui.attention import FLASHW_ALL, FLASHW_TIMERNOFG, FlashInfo, call_attention


class FakeUser32:
    def __init__(self):
        self.flashed = []

    def FlashWindowEx(self, pointer):  # noqa: N802 (Windows API 이름 그대로)
        info = ctypes.cast(pointer, ctypes.POINTER(FlashInfo)).contents
        self.flashed.append((info.cbSize, info.hwnd, info.dwFlags))


@pytest.fixture
def bells(root, monkeypatch) -> list[str]:
    rung: list[str] = []
    monkeypatch.setattr(root, "bell", lambda: rung.append("bell"))
    return rung


def _set_in_use(monkeypatch, value):
    monkeypatch.setattr(attention, "is_in_use", lambda window: value)


def test_call_attention_does_nothing_while_window_in_use(root, bells, monkeypatch):
    _set_in_use(monkeypatch, True)

    assert call_attention(root, platform="linux") is False
    assert bells == []


def test_call_attention_on_windows_rings_and_flashes_until_seen(root, bells, monkeypatch):
    _set_in_use(monkeypatch, False)
    user32 = FakeUser32()
    monkeypatch.setattr(attention, "_load_user32", lambda: user32)
    monkeypatch.setattr(root, "wm_frame", lambda: "0x1a2b")

    assert call_attention(root, platform="win32") is True
    assert bells == ["bell"]
    assert user32.flashed == [(ctypes.sizeof(FlashInfo), 0x1A2B, FLASHW_ALL | FLASHW_TIMERNOFG)]


def test_call_attention_on_mac_bounces_dock_icon(root, bells, monkeypatch):
    _set_in_use(monkeypatch, False)
    asked = []
    monkeypatch.setattr(root, "wm_attributes", lambda *args: asked.append(args))

    assert call_attention(root, platform="darwin") is True
    assert asked == [("-notify", True)]


def test_call_attention_failure_is_ignored(root, bells, monkeypatch):
    _set_in_use(monkeypatch, False)

    def fail():
        raise OSError("user32 없음")

    monkeypatch.setattr(attention, "_load_user32", fail)

    assert call_attention(root, platform="win32") is True


def test_hidden_window_is_not_in_use(root):
    root.update()

    assert attention.is_in_use(root) is False


@pytest.mark.parametrize(
    ("viewable", "focus", "expected"),
    [(1, ".", True), (1, "", False), (0, ".", False)],  # 마지막: 초점은 남았지만 내려 둔 창
)
def test_is_in_use_needs_visible_and_focused(viewable, focus, expected):
    window = SimpleNamespace(
        winfo_viewable=lambda: viewable, tk=SimpleNamespace(call=lambda *args: focus)
    )

    assert attention.is_in_use(window) is expected

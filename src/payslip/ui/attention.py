"""담당자가 다른 창을 보고 있을 때, 만들기가 끝났음을 소리와 작업 표시줄 깜박임으로 알린다.

창을 앞으로 끌어내지는 않는다. (다른 프로그램에 입력하던 글자가 이 창으로 들어올 수 있다)
알리지 못해도 결과 화면은 그대로 뜨므로 오류는 무시한다.
"""

import contextlib
import ctypes
import sys
import tkinter as tk
from ctypes import wintypes
from typing import Any

# FlashWindowEx 값: 창 제목 줄과 작업 표시줄을, 담당자가 이 창을 볼 때까지 깜박인다.
FLASHW_ALL = 0x3
FLASHW_TIMERNOFG = 0xC


class FlashInfo(ctypes.Structure):
    """Windows의 FLASHWINFO."""

    _fields_ = (
        ("cbSize", wintypes.UINT),
        ("hwnd", wintypes.HWND),
        ("dwFlags", wintypes.DWORD),
        ("uCount", wintypes.UINT),
        ("dwTimeout", wintypes.DWORD),
    )


def is_in_use(window: tk.Misc) -> bool:
    """담당자가 지금 이 프로그램의 창을 쓰고 있는지 (보이고, 키보드 초점이 있는지).

    Mac에서는 창을 내려 두어도 초점이 남아 있어, 보이는지도 함께 확인한다.
    """
    return bool(window.winfo_viewable()) and bool(str(window.tk.call("focus", "-displayof", ".")))


def call_attention(window: tk.Tk, platform: str | None = None) -> bool:
    """다른 창을 보고 있으면 소리를 내고 작업 표시줄(Mac은 Dock)에서 알린다. 알렸으면 True."""
    if is_in_use(window):
        return False
    platform = platform or sys.platform
    with contextlib.suppress(tk.TclError):
        window.bell()
    with contextlib.suppress(AttributeError, OSError, ValueError, tk.TclError):
        if platform == "win32":
            _flash_taskbar(int(window.wm_frame(), 16))
        elif platform == "darwin":
            window.wm_attributes("-notify", True)  # Dock 아이콘이 튀어 오른다
    return True


def _flash_taskbar(window_handle: int) -> None:
    info = FlashInfo(ctypes.sizeof(FlashInfo), window_handle, FLASHW_ALL | FLASHW_TIMERNOFG, 0, 0)
    _load_user32().FlashWindowEx(ctypes.byref(info))


def _load_user32() -> Any:
    return ctypes.WinDLL("user32")

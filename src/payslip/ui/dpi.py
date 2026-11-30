"""화면 배율(Windows 디스플레이 배율 125%·150% 등)에 맞춰 선명하고 알맞은 크기로 그린다.

Windows는 배율을 모른다고 알린 프로그램을 100% 크기로 그린 뒤 늘려서 보여 주므로 글자가 흐릿해진다.
그래서 창을 만들기 전에 '배율을 안다'고 알리고(enable_dpi_awareness),
글자 크기(포인트)는 Tk가 알아서 키우므로, 픽셀로 정한 크기(창 크기, 줄 바꿈 폭, 표 줄 높이 등)만
scaled()로 같은 비율만큼 키운다.
"""

import sys
import tkinter as tk
from typing import Any

# 모니터마다 배율이 달라도 프로그램을 켤 때의 배율 하나로 그린다.
# (모니터별 배율(2)은 창을 옮길 때 Tk 8.6이 크기를 다시 맞추지 못해 쓰지 않는다. IDLE도 1을 쓴다)
PROCESS_SYSTEM_DPI_AWARE = 1
BASE_DPI = 96  # 100% 배율일 때 1인치의 픽셀 수


def enable_dpi_awareness(platform: str | None = None) -> bool:
    """Windows에 이 프로그램이 화면 배율을 안다고 알린다. tk.Tk()보다 먼저 불러야 한다.

    Windows가 아니거나 알리지 못하면 False. (그래도 프로그램은 그대로 동작하고 흐릿할 뿐이다)
    """
    if (platform or sys.platform) != "win32":
        return False
    try:
        _load_dll("shcore").SetProcessDpiAwareness(PROCESS_SYSTEM_DPI_AWARE)  # Windows 8.1 이상
        return True
    except (AttributeError, OSError):
        pass
    try:
        return bool(_load_dll("user32").SetProcessDPIAware())  # 그보다 오래된 Windows
    except (AttributeError, OSError):
        return False


def ui_scale(widget: tk.Misc) -> float:
    """100% 배율 대비 지금 화면의 배율. 125%면 1.25. 100%보다 작게 줄이지는 않는다.

    Tk가 1인치를 96.04픽셀처럼 조금 어긋나게 알려 주므로 소수 둘째 자리에서 맞춘다.
    """
    return max(1.0, round(widget.winfo_fpixels("1i") / BASE_DPI, 2))


def scaled(widget: tk.Misc, pixels: int) -> int:
    """100% 배율 기준 픽셀 크기를 지금 배율에 맞춘 픽셀 크기로 바꾼다."""
    return round(pixels * ui_scale(widget))


def _load_dll(name: str) -> Any:
    import ctypes

    # OleDLL은 실패(HRESULT)를 OSError로 알려 준다.
    return ctypes.OleDLL(name) if name == "shcore" else ctypes.WinDLL(name)

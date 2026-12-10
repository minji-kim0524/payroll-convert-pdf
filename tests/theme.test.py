"""ui/theme.py 테스트. 화면에 세 가지 색(먹색·종이색·남색)만 쓰는지 확인한다.

화면을 띄울 수 없는 환경(디스플레이 없는 서버 등)에서는 건너뛴다.
"""

import tkinter as tk
from tkinter import ttk

import pytest
from tk_helpers import make_hidden_root

from payslip.ui import theme
from payslip.ui.theme import PALETTE, apply_theme, pin_to_bottom, serif_family

STYLES = (
    ".",
    "TLabel",
    theme.MASTHEAD,
    theme.KICKER,
    theme.TITLE,
    theme.HINT,
    theme.STRONG,
    theme.STEP,
    theme.CURRENT_STEP,
    theme.RULE,
    theme.ACCENT_RULE,
    "TLabelframe",
    "TButton",
    theme.PRIMARY,
    "TRadiobutton",
    "TCombobox",
    "TSpinbox",
    "Horizontal.TProgressbar",
    "Treeview",
    "Treeview.Heading",
    "Vertical.TScrollbar",
)
COLOR_OPTIONS = (
    "background",
    "foreground",
    "fieldbackground",
    "bordercolor",
    "lightcolor",
    "darkcolor",
    "troughcolor",
    "selectbackground",
    "selectforeground",
    "arrowcolor",
    "indicatorbackground",
    "indicatorforeground",
)
PALETTE_LOWER = {color.lower() for color in PALETTE}


@pytest.fixture
def root():
    window = make_hidden_root()
    apply_theme(window)
    yield window
    window.destroy()


def test_palette_has_exactly_three_colors():
    assert len(PALETTE_LOWER) == 3


def test_styles_use_only_palette_colors(root):
    style = ttk.Style(root)
    used = set()
    for name in STYLES:
        for option in COLOR_OPTIONS:
            value = style.lookup(name, option)
            if value:
                used.add(str(value).lower())
            for _states, mapped in _mapped_values(style, name, option):
                used.add(str(mapped).lower())

    assert used <= PALETTE_LOWER, used - PALETTE_LOWER


def test_plain_tk_widgets_use_only_palette_colors(root):
    listbox = tk.Listbox(root)
    text = tk.Text(root)

    for widget in (listbox, text):
        for option in ("background", "foreground", "selectbackground", "selectforeground"):
            assert str(widget.cget(option)).lower() in PALETTE_LOWER, (widget, option)


def test_serif_family_prefers_installed_candidate(root, monkeypatch):
    monkeypatch.setattr(theme.tkfont, "families", lambda _root: ("Arial", "Batang", "AppleMyungjo"))

    assert serif_family(root) == "AppleMyungjo"


def test_serif_family_falls_back_when_none_installed(root, monkeypatch):
    monkeypatch.setattr(theme.tkfont, "families", lambda _root: ("Arial",))

    assert serif_family(root) == theme.SERIF_FALLBACK


def _mapped_values(style: ttk.Style, name: str, option: str) -> list[tuple]:
    mapped = style.map(name, query_opt=option) or []
    return [(entry[:-1], entry[-1]) for entry in mapped]


def test_pin_to_bottom_keeps_button_row_ahead_of_earlier_content(root):
    frame = ttk.Frame(root)
    content = ttk.Label(frame, text="내용")
    content.pack()
    buttons = ttk.Frame(frame)
    options = ttk.Frame(frame)

    pin_to_bottom(buttons)
    pin_to_bottom(options, gap=18, position=1)

    assert frame.pack_slaves() == [buttons, options, content]
    assert buttons.pack_info()["side"] == "bottom"
    assert str(options.pack_info()["pady"]) in ("18 0", "(18, 0)")

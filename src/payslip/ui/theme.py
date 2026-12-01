"""화면 색·글꼴. 색은 먹색·종이색·남색 세 가지만 쓴다.

- INK(먹색): 글자, 가는 구분선, 테두리
- PAPER(종이색): 모든 바탕
- ACCENT(남색): 주요 버튼, 지금 단계, 고른 항목

경고·실패도 빨간색 대신 굵은 글씨와 남색으로 구분한다. 새 색을 더하지 말 것.
서비스명(마스트헤드)과 화면 제목은 신문·잡지 같은 명조(세리프) 글꼴로 쓴다.
"""

import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

from payslip.ui.dpi import scaled

INK = "#1C1C1C"
PAPER = "#F6F4EF"
ACCENT = "#1F3A5F"
PALETTE = (INK, PAPER, ACCENT)

# 앞에 있는 글꼴부터 이 PC에 있는지 찾는다. (Mac 기본: AppleMyungjo, Windows 기본: 바탕)
SERIF_CANDIDATES = (
    "Noto Serif KR",
    "Noto Serif CJK KR",
    "Nanum Myeongjo",
    "나눔명조",
    "AppleMyungjo",
    "Batang",
    "바탕",
    "Times New Roman",
)
SERIF_FALLBACK = "Times"

MASTHEAD_SIZE = 22
HEADING_SIZE = 17
BODY_SIZE = 11
SMALL_SIZE = 10

# 테마로 그리는 스타일 이름 (화면 모듈에서 쓴다)
MASTHEAD = "Masthead.TLabel"
KICKER = "Kicker.TLabel"
TITLE = "Title.TLabel"
HINT = "Hint.TLabel"
STRONG = "Strong.TLabel"
STEP = "Step.TLabel"
CURRENT_STEP = "CurrentStep.TLabel"
RULE = "Rule.TFrame"
ACCENT_RULE = "AccentRule.TFrame"
PRIMARY = "Primary.TButton"


def serif_family(root: tk.Misc) -> str:
    """이 PC에 있는 명조 글꼴 이름. 하나도 없으면 Tk 기본 세리프."""
    installed = set(tkfont.families(root))
    for family in SERIF_CANDIDATES:
        if family in installed:
            return family
    return SERIF_FALLBACK


def apply_theme(root: tk.Tk) -> None:
    """창 전체에 세 가지 색과 글꼴을 입힌다. 화면을 만들기 전에 한 번 부른다."""
    root.configure(background=PAPER)
    body_family = tkfont.nametofont("TkDefaultFont").actual("family")
    serif = serif_family(root)
    body = (body_family, BODY_SIZE)
    small = (body_family, SMALL_SIZE)
    strong = (body_family, BODY_SIZE, "bold")

    # tk 기본 위젯(목록, 글 상자, 암호 입력 창)도 같은 색을 쓰게 한다.
    for pattern, value in (
        ("*Background", PAPER),
        ("*Foreground", INK),
        ("*selectBackground", ACCENT),
        ("*selectForeground", PAPER),
        ("*highlightBackground", PAPER),
        ("*highlightColor", ACCENT),
        ("*insertBackground", INK),
        ("*Listbox.highlightBackground", INK),
        ("*Listbox.highlightThickness", 1),
        ("*Listbox.relief", "flat"),
        # 키보드로 옮겨 다닐 때 지금 줄을 밑줄로 보여 준다. (목록에 초점이 있을 때만 보인다)
        ("*Listbox.activeStyle", "underline"),
        ("*Text.highlightBackground", INK),
        ("*Text.highlightThickness", 1),
        ("*Entry.highlightBackground", INK),
        ("*Entry.highlightThickness", 1),
        ("*Entry.relief", "flat"),
        ("*Button.activeBackground", ACCENT),
        ("*Button.activeForeground", PAPER),
    ):
        root.option_add(pattern, value)

    style = ttk.Style(root)
    # 'aqua'(Mac)·'vista'(Windows) 테마는 색을 바꿀 수 없어 색을 정할 수 있는 'clam'을 쓴다.
    style.theme_use("clam")
    style.configure(
        ".",
        background=PAPER,
        foreground=INK,
        fieldbackground=PAPER,
        bordercolor=INK,
        lightcolor=PAPER,
        darkcolor=PAPER,
        troughcolor=PAPER,
        focuscolor=ACCENT,
        selectbackground=ACCENT,
        selectforeground=PAPER,
        insertcolor=INK,
        arrowcolor=INK,
        font=body,
    )
    # clam이 상태별로 덧칠하는 회색·흰색도 세 가지 색으로 덮어쓴다.
    style.map(
        ".",
        foreground=[("disabled", INK)],
        background=[("disabled", PAPER)],
        selectbackground=[("!focus", ACCENT)],
        selectforeground=[("!focus", PAPER)],
    )

    # 글자
    style.configure(MASTHEAD, font=(serif, MASTHEAD_SIZE, "bold"))
    style.configure(KICKER, font=small, foreground=ACCENT)
    style.configure(TITLE, font=(serif, HEADING_SIZE, "bold"))
    style.configure(HINT, font=small)
    style.configure(STRONG, font=strong)
    style.configure(STEP, font=small)
    style.configure(CURRENT_STEP, font=(body_family, SMALL_SIZE, "bold"), foreground=ACCENT)

    # 가는 구분선 (신문 지면의 괘선처럼)
    style.configure(RULE, background=INK)
    style.configure(ACCENT_RULE, background=ACCENT)

    # 묶음 상자: 가는 먹색 테두리, 제목은 굵게
    style.configure("TLabelframe", bordercolor=INK, relief="solid", borderwidth=1)
    style.configure("TLabelframe.Label", font=strong)

    # 버튼: 보조 버튼은 테두리만, 주요 버튼은 남색으로 채운다.
    # 누를 수 없을 때는 테두리를 없애 글자만 남긴다. (색을 더하지 않고 구분)
    style.configure(
        "TButton",
        padding=(scaled(root, 14), scaled(root, 6)),
        relief="solid",
        borderwidth=1,
        bordercolor=INK,
        anchor="center",
    )
    style.map(
        "TButton",
        background=[("pressed", INK), ("active", PAPER), ("disabled", PAPER)],
        foreground=[("pressed", PAPER), ("disabled", INK)],
        bordercolor=[("active", ACCENT), ("disabled", PAPER)],
        lightcolor=[("pressed", INK)],
        darkcolor=[("pressed", INK)],
        relief=[("disabled", "flat")],
    )
    # 주요 버튼은 남색 바탕이라 초점 테두리를 종이색으로 그린다.
    style.configure(
        PRIMARY,
        background=ACCENT,
        foreground=PAPER,
        bordercolor=ACCENT,
        focuscolor=PAPER,
        font=strong,
    )
    style.map(
        PRIMARY,
        background=[("pressed", INK), ("active", INK), ("disabled", PAPER)],
        foreground=[("disabled", INK)],
        bordercolor=[("pressed", INK), ("active", INK), ("disabled", PAPER)],
        relief=[("disabled", "flat")],
    )

    # 입력 칸
    style.configure("TRadiobutton", indicatorbackground=PAPER, indicatorforeground=ACCENT)
    style.map(
        "TRadiobutton",
        indicatorbackground=[("selected", ACCENT)],
        indicatorforeground=[("disabled", INK)],
        foreground=[("disabled", INK)],
    )
    for name in ("TCombobox", "TSpinbox", "TEntry"):
        style.configure(name, padding=4, bordercolor=INK, arrowcolor=INK)
        style.map(
            name,
            background=[("readonly", PAPER), ("active", PAPER), ("pressed", PAPER)],
            foreground=[("readonly", "focus", INK)],
            fieldbackground=[("readonly", PAPER), ("disabled", PAPER)],
            bordercolor=[("focus", ACCENT)],
            arrowcolor=[("disabled", INK)],
            selectbackground=[("readonly", PAPER)],
            selectforeground=[("readonly", INK)],
        )
    root.option_add("*TCombobox*Listbox.background", PAPER)
    root.option_add("*TCombobox*Listbox.foreground", INK)
    root.option_add("*TCombobox*Listbox.selectBackground", ACCENT)
    root.option_add("*TCombobox*Listbox.selectForeground", PAPER)

    # 진행 막대: 종이색 바탕에 남색 막대
    style.configure(
        "Horizontal.TProgressbar",
        background=ACCENT,
        troughcolor=PAPER,
        bordercolor=INK,
        lightcolor=ACCENT,
        darkcolor=ACCENT,
        thickness=scaled(root, 10),
    )

    # 표·스크롤 막대
    style.configure(
        "Treeview",
        rowheight=scaled(root, 26),
        borderwidth=0,
        background=PAPER,
        fieldbackground=PAPER,
    )
    style.map(
        "Treeview",
        background=[("selected", ACCENT)],
        foreground=[("selected", PAPER)],
        bordercolor=[("focus", ACCENT)],
    )
    style.configure("Treeview.Heading", font=strong, relief="flat", borderwidth=0)
    style.map("Treeview.Heading", background=[("active", PAPER)])
    style.configure(
        "Vertical.TScrollbar",
        background=PAPER,
        troughcolor=PAPER,
        bordercolor=PAPER,
        arrowsize=scaled(root, 12),
    )
    style.map("Vertical.TScrollbar", background=[("active", PAPER)])


def rule(master: tk.Misc, accent: bool = False) -> ttk.Frame:
    """1px 가로 구분선."""
    return ttk.Frame(master, height=1 if not accent else 2, style=ACCENT_RULE if accent else RULE)

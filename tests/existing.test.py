"""ui/existing.py 테스트. 이미 만들어진 PDF를 유지할지 새로 만들지 묻는 창을 확인한다."""

import pytest
from tk_helpers import button_texts, find_button

from payslip.ui.existing import (
    CANCEL_TEXT,
    KEEP_TEXT,
    REPLACE_TEXT,
    ExistingChoice,
    ExistingPayslipsDialog,
)


@pytest.mark.parametrize(
    ("button", "choice"),
    [
        (KEEP_TEXT, ExistingChoice.KEEP),
        (REPLACE_TEXT, ExistingChoice.REPLACE),
        (CANCEL_TEXT, None),
    ],
)
def test_dialog_button_sets_choice_and_closes(root, button, choice):
    dialog = ExistingPayslipsDialog(root, existing_count=3, new_count=2)
    assert sorted(button_texts(dialog)) == sorted([CANCEL_TEXT, KEEP_TEXT, REPLACE_TEXT])

    find_button(dialog, button).invoke()

    assert dialog.choice is choice
    assert not dialog.winfo_exists()


def test_dialog_first_focus_is_keep(root):
    """Enter를 무심코 눌러도 기존 파일이 지워지지 않는다."""
    dialog = ExistingPayslipsDialog(root, existing_count=3, new_count=2)
    dialog.update()  # 창이 그려져야 초점이 정해진다

    assert dialog.focus_lastfor() == dialog.keep_button

"""core/settings.py 테스트. 지난번에 고른 위치를 저장·불러오기·지우기를 확인한다."""

import json
from pathlib import Path

import pytest

from payslip.core import settings as settings_module
from payslip.core.settings import (
    LastSettings,
    clear_settings,
    default_settings_path,
    load_settings,
    save_settings,
)

FULL = LastSettings(
    workbook_dir=Path("/급여 자료/2026"),
    is_roster_separate=True,
    roster_sheet="직원명부",
    roster_path=Path("/급여 자료/주민번호 명부.xlsx"),
    output_base_dir=Path("/급여 자료/결과"),
)


def test_save_then_load_returns_same_settings(tmp_path):
    path = tmp_path / "payslip" / "settings.json"

    assert save_settings(path, FULL)

    assert load_settings(path) == FULL


def test_save_writes_only_locations_never_passwords(tmp_path):
    path = tmp_path / "settings.json"

    save_settings(path, FULL)

    data = json.loads(path.read_text(encoding="utf-8"))
    assert set(data) == {
        "workbook_dir",
        "is_roster_separate",
        "roster_sheet",
        "roster_path",
        "output_base_dir",
    }
    assert "password" not in path.read_text(encoding="utf-8")


def test_save_leaves_no_temporary_file(tmp_path):
    save_settings(tmp_path / "settings.json", FULL)

    assert [p.name for p in tmp_path.iterdir()] == ["settings.json"]


def test_save_failure_returns_false(tmp_path):
    blocker = tmp_path / "payslip"
    blocker.write_text("폴더 자리에 파일이 있다")

    assert not save_settings(blocker / "settings.json", FULL)


def test_load_missing_file_returns_empty(tmp_path):
    assert load_settings(tmp_path / "없음.json").is_empty


@pytest.mark.parametrize("content", ["{깨진 json", "[1, 2]", '"문자열"', ""])
def test_load_broken_file_returns_empty(tmp_path, content):
    path = tmp_path / "settings.json"
    path.write_text(content, encoding="utf-8")

    assert load_settings(path).is_empty


def test_load_wrong_types_are_dropped(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(
        json.dumps(
            {
                "workbook_dir": 3,
                "is_roster_separate": "yes",
                "roster_sheet": "",
                "roster_path": None,
                "output_base_dir": "/결과",
                "workbook_password": "무시된다",
            }
        ),
        encoding="utf-8",
    )

    assert load_settings(path) == LastSettings(output_base_dir=Path("/결과"))


def test_clear_removes_file_and_missing_file_is_fine(tmp_path):
    path = tmp_path / "settings.json"
    save_settings(path, FULL)

    assert clear_settings(path)
    assert not path.exists()
    assert clear_settings(path)


def test_is_empty_only_for_default():
    assert LastSettings().is_empty
    assert not LastSettings(roster_sheet="명부").is_empty


def test_default_settings_path_windows_uses_appdata(monkeypatch, tmp_path):
    monkeypatch.setattr(settings_module.sys, "platform", "win32")
    monkeypatch.setenv("APPDATA", str(tmp_path))

    assert default_settings_path() == tmp_path / "payslip" / "settings.json"


def test_default_settings_path_mac_uses_application_support(monkeypatch, tmp_path):
    monkeypatch.setattr(settings_module.sys, "platform", "darwin")
    monkeypatch.setattr(settings_module.Path, "home", lambda: tmp_path)

    expected = tmp_path / "Library" / "Application Support" / "payslip" / "settings.json"
    assert default_settings_path() == expected

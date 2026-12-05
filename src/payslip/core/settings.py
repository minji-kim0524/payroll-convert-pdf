"""지난번에 고른 위치를 기억해 두었다가 다음 실행 때 미리 채운다.

기억하는 것은 폴더·파일 경로와 명부를 어디서 읽었는지뿐이다.
암호·주민번호·직원 이름·급여 내용은 이 파일에 절대 넣지 않는다.
설정 파일이 없거나 깨져 있으면 기억한 것이 없다고 보고, 저장에 실패해도 프로그램은 계속 쓴다.
"""

import json
import os
import sys
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path

from payslip.config import SETTINGS_DIRNAME, SETTINGS_FILENAME


@dataclass(frozen=True)
class LastSettings:
    """기억해 둔 위치. 없는 값은 None."""

    workbook_dir: Path | None = None  # 급여대장을 고른 폴더 ('찾아보기'를 이 폴더에서 연다)
    is_roster_separate: bool = False  # 명부를 별도 엑셀 파일에서 읽었는지
    roster_sheet: str | None = None  # 급여대장 안 명부 시트 이름
    roster_path: Path | None = None  # 별도 명부 파일
    output_base_dir: Path | None = None  # 결과 폴더를 만든 위치

    @property
    def is_empty(self) -> bool:
        return self == LastSettings()


def default_settings_path() -> Path:
    """이 PC 사용자의 설정 파일 위치. (Windows: AppData, Mac: Application Support)"""
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return base / SETTINGS_DIRNAME / SETTINGS_FILENAME


def load_settings(path: Path) -> LastSettings:
    """설정 파일을 읽는다. 없거나 읽을 수 없거나 형식이 틀린 값은 버린다."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return LastSettings()
    if not isinstance(data, dict):
        return LastSettings()
    return LastSettings(
        workbook_dir=_read_path(data, "workbook_dir"),
        is_roster_separate=data.get("is_roster_separate") is True,
        roster_sheet=_read_text(data, "roster_sheet"),
        roster_path=_read_path(data, "roster_path"),
        output_base_dir=_read_path(data, "output_base_dir"),
    )


def save_settings(path: Path, settings: LastSettings) -> bool:
    """설정을 저장한다. 저장하지 못하면 False. (기억을 못 할 뿐 작업에는 지장이 없다)"""
    data = {
        "workbook_dir": _write_path(settings.workbook_dir),
        "is_roster_separate": settings.is_roster_separate,
        "roster_sheet": settings.roster_sheet,
        "roster_path": _write_path(settings.roster_path),
        "output_base_dir": _write_path(settings.output_base_dir),
    }
    temporary = path.with_name(path.name + ".tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.replace(path)  # 쓰는 도중 꺼져도 예전 파일이 깨지지 않게 다 쓴 뒤 바꿔 끼운다
    except OSError:
        with suppress(OSError):  # 폴더를 만들지 못했으면 지울 임시 파일도 없다
            temporary.unlink(missing_ok=True)
        return False
    return True


def clear_settings(path: Path) -> bool:
    """기억한 설정을 지운다. 지우지 못하면 False."""
    try:
        path.unlink(missing_ok=True)
    except OSError:
        return False
    return True


def _read_text(data: dict, key: str) -> str | None:
    value = data.get(key)
    return value if isinstance(value, str) and value else None


def _read_path(data: dict, key: str) -> Path | None:
    text = _read_text(data, key)
    return Path(text) if text else None


def _write_path(path: Path | None) -> str | None:
    return str(path) if path is not None else None

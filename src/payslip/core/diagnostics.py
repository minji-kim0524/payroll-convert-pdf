"""문제 해결용 기록(진단 기록). 개발자가 원인을 찾도록 단계와 오류 종류를 남긴다.

담당자가 '문제 기록 저장…'으로 꺼내 개발자에게 보내므로, 개인정보가 들어가지 않게 만든다.
- 남기는 것: 프로그램·Windows 버전, 단계, 개수, 걸린 시간, 오류 종류, 코드 위치(파일 이름:줄)
- 남기지 않는 것: 직원 이름, 시트 이름, 주민번호, 암호, 휴대폰번호, 급여, 파일·폴더 경로,
  오류 메시지 글자 (메시지에 시트 이름이나 경로가 섞여 들어오기 때문이다)
그래서 note()에는 고정된 문구와 숫자만 넘긴다. 담당자 데이터에서 온 글자는 넘기지 않는다.

기록은 실행마다 파일 하나로 남기고(최근 config.LOG_KEEP_COUNT개), 메모리에도 들고 있어
'문제 기록 저장…'이 이번 실행분을 바로 꺼낼 수 있다. 파일을 쓰지 못해도 프로그램은 계속 된다.
네트워크로 보내지 않는다.
"""

import os
import platform
import sys
import threading
import time
import traceback
from datetime import datetime
from pathlib import Path

from payslip import __version__, config

HEADER = (
    "급여명세서 PDF 만들기 — 문제 기록\n"
    "이 파일에는 직원 이름·주민번호·암호·급여·시트 이름·파일 경로를 적지 않습니다.\n"
    "보내기 전에 메모장으로 열어 확인해 보셔도 됩니다.\n"
)

# 기록의 첫 줄. scripts/measure_startup.py가 켜지는 시간을 잴 때 찾는다.
START_NOTE = "기록 시작"

# 코드 위치를 몇 줄까지 남길지. 깊은 라이브러리 안쪽까지는 필요 없다.
_MAX_FRAMES = 12
# 원인 오류(raise ... from ...)를 몇 단계까지 따라갈지.
_MAX_CAUSES = 3


def default_log_dir() -> Path:
    """운영체제별 기록 폴더. 설정 파일과 달리 로밍되지 않는 곳에 둔다."""
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
        return base / config.APP_DIRNAME / config.LOG_SUBDIRNAME
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Logs" / config.APP_DIRNAME
    return Path.home() / ".local" / "state" / config.APP_DIRNAME / config.LOG_SUBDIRNAME


class DiagnosticLog:
    """한 번 실행하는 동안의 기록. 여러 스레드에서 불러도 된다."""

    def __init__(self, path: Path | None = None) -> None:
        self._lock = threading.Lock()
        self._lines: list[str] = []
        self._path = path
        self._started = time.monotonic()

    @property
    def path(self) -> Path | None:
        """기록 파일 위치. 파일을 쓰지 못하면 None (메모리에만 남는다)."""
        return self._path

    def note(self, message: str) -> None:
        """한 줄을 남긴다. message에는 고정 문구·숫자·오류 종류만 넣는다."""
        line = f"{datetime.now():%H:%M:%S.%f}"[:12] + f"  {message}"
        with self._lock:
            self._lines.append(line)
            self._append_to_file(line + "\n")

    def note_error(self, where: str, error: BaseException) -> None:
        """오류 종류와 코드 위치를 남긴다. 오류 메시지 글자는 남기지 않는다."""
        self.note(f"{where}: {describe_error(error)}")
        for line in error_locations(error):
            self.note(f"    {line}")

    def text(self) -> str:
        """이번 실행의 기록 전체(머리말 포함)."""
        with self._lock:
            return HEADER + "\n" + "\n".join(self._lines) + "\n"

    def save_copy(self, destination: Path) -> Path:
        """이번 실행의 기록을 destination에 저장한다. 담당자가 개발자에게 보낼 파일이다."""
        destination.write_text(self.text(), encoding="utf-8")
        return destination

    def elapsed_seconds(self) -> float:
        return time.monotonic() - self._started

    def _append_to_file(self, text: str) -> None:
        if self._path is None:
            return
        try:
            with self._path.open("a", encoding="utf-8") as file:
                file.write(text)
        except OSError:
            self._path = None  # 쓰지 못하면 메모리에만 남긴다


def describe_error(error: BaseException) -> str:
    """'ConversionError ← com_error(0x800A03EC)'처럼 오류 종류와 원인 종류만 적는다."""
    parts: list[str] = []
    current: BaseException | None = error
    while current is not None and len(parts) <= _MAX_CAUSES:
        parts.append(type(current).__name__ + _error_code(current))
        current = current.__cause__ or current.__context__
    return " ← ".join(parts)


def _error_code(error: BaseException) -> str:
    """Windows·Excel 오류 번호처럼 숫자로 된 코드만 붙인다. (글자는 붙이지 않는다)"""
    codes = []
    for name in ("hresult", "winerror", "errno"):
        value = getattr(error, name, None)
        if isinstance(value, int) and not isinstance(value, bool):
            codes.append(value)
    if not codes and type(error).__name__ == "com_error" and error.args:
        if isinstance(error.args[0], int):
            codes.append(error.args[0])
    if not codes:
        return ""
    return "(" + ", ".join(_format_code(code) for code in codes) + ")"


def _format_code(code: int) -> str:
    if code < 0 or code > 0xFFFF:
        return f"0x{code & 0xFFFFFFFF:08X}"
    return str(code)


def error_locations(error: BaseException) -> list[str]:
    """'pipeline.py:148 generate_payslips'처럼 파일 이름(폴더 빼고)·줄·함수 이름만 적는다."""
    frames = traceback.extract_tb(error.__traceback__)[-_MAX_FRAMES:]
    return [f"{Path(frame.filename).name}:{frame.lineno} {frame.name}" for frame in frames]


def start_log(directory: Path | None, keep: int = config.LOG_KEEP_COUNT) -> DiagnosticLog:
    """새 기록을 시작하고 지금 기록으로 삼는다. 오래된 기록 파일은 최근 keep개만 남긴다.

    directory가 None이거나 폴더를 만들지 못하면 메모리에만 남긴다.
    """
    path: Path | None = None
    if directory is not None:
        try:
            directory.mkdir(parents=True, exist_ok=True)
            stamp = f"{datetime.now():%Y%m%d-%H%M%S}-{os.getpid()}"
            path = directory / f"{config.LOG_FILENAME_PREFIX}{stamp}{config.LOG_FILENAME_SUFFIX}"
            path.write_text(HEADER + "\n", encoding="utf-8")
            _remove_old_logs(directory, keep)
        except OSError:
            path = None
    log = DiagnosticLog(path)
    _set_current(log)
    log.note(f"{START_NOTE} {datetime.now():%Y-%m-%d}, 프로그램 버전 {__version__}")
    log.note(f"운영체제 {platform.platform()}")
    how = "실행 파일(.exe)로" if getattr(sys, "frozen", False) else "Python으로"
    log.note(f"Python {platform.python_version()}, {how} 실행")
    return log


def _remove_old_logs(directory: Path, keep: int) -> None:
    logs = sorted(
        path
        for path in directory.iterdir()
        if path.name.startswith(config.LOG_FILENAME_PREFIX)
        and path.name.endswith(config.LOG_FILENAME_SUFFIX)
    )
    for old in logs[: max(len(logs) - keep, 0)]:
        try:
            old.unlink()
        except OSError:
            pass


_current = DiagnosticLog()
_current_lock = threading.Lock()


def _set_current(log: DiagnosticLog) -> None:
    global _current
    with _current_lock:
        _current = log


def current_log() -> DiagnosticLog:
    """지금 기록. start_log 전에는 메모리에만 남는 기록이다. (테스트에서도 파일을 만들지 않는다)"""
    with _current_lock:
        return _current


def note(message: str) -> None:
    """지금 기록에 한 줄을 남긴다. message에는 고정 문구·숫자·오류 종류만 넣는다."""
    current_log().note(message)


def note_error(where: str, error: BaseException) -> None:
    """지금 기록에 오류 종류와 코드 위치를 남긴다."""
    current_log().note_error(where, error)


def export_filename(now: datetime | None = None) -> str:
    """'문제 기록 저장…' 창에 미리 넣을 이름. 예: '문제 기록 2026-12-09 1432.txt'"""
    stamp = f"{now or datetime.now():%Y-%m-%d %H%M}"
    return config.LOG_EXPORT_FILENAME_TEMPLATE.format(stamp=stamp)

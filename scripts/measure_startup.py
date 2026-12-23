"""실행 파일이 켜지는 데 걸리는 시간을 잰다. 프로그램이 남기는 문제 기록의 시각을 읽는다.

- 압축 풀기: 실행한 때부터 프로그램 코드가 돌기 시작할 때까지 (백신 검사 포함)
- 창이 보임: 실행한 때부터 창이 그려질 때까지. 담당자가 기다리는 시간이다.
- 준비 끝: 실행한 때부터 엑셀·PDF 라이브러리까지 불러올 때까지

기록과 설정은 임시 폴더에 쓰게 해서, 이 PC의 실제 기록·설정을 건드리지 않는다.
GitHub Actions에서는 결과를 실행 요약에도 올린다.

사용법: python scripts/measure_startup.py dist/PayslipPDF.exe [--runs 3]
"""

import argparse
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

from payslip.core.diagnostics import START_NOTE
from payslip.core.warmup import READY_NOTE
from payslip.ui.app import WINDOW_SHOWN_NOTE

STAGES = (("압축 풀기", START_NOTE), ("창이 보임", WINDOW_SHOWN_NOTE), ("준비 끝", READY_NOTE))
TIMEOUT_SECONDS = 60
SECONDS_PER_DAY = 24 * 60 * 60
_LOG_LINE = re.compile(r"(\d\d):(\d\d):(\d\d\.\d+)  (.*)")


def stage_seconds(log_text: str, started: datetime) -> dict[str, float]:
    """기록에서 단계별로 started부터 걸린 초를 찾는다. 아직 없는 단계는 넣지 않는다."""
    started_second = started.hour * 3600 + started.minute * 60 + started.second
    started_second += started.microsecond / 1_000_000
    found: dict[str, float] = {}
    for hour, minute, second, message in _LOG_LINE.findall(log_text):
        for name, note in STAGES:
            if name not in found and message.startswith(note):
                at = int(hour) * 3600 + int(minute) * 60 + float(second)
                # 기록에는 날짜가 없다. 재는 도중 자정을 넘겨도 맞게 한다.
                found[name] = (at - started_second + 1) % SECONDS_PER_DAY - 1
    return found


def measure_once(executable: Path) -> dict[str, float]:
    """실행 파일을 한 번 켜서 잰 뒤 끈다."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as home:
        environment = {**os.environ, "LOCALAPPDATA": home, "APPDATA": home, "HOME": home}
        started = datetime.now()
        process = subprocess.Popen(
            [executable.resolve()], env=environment, start_new_session=sys.platform != "win32"
        )
        try:
            deadline = time.monotonic() + TIMEOUT_SECONDS
            while time.monotonic() < deadline:
                logs = list(Path(home).rglob("payslip-*.log"))
                found = stage_seconds(logs[0].read_text("utf-8"), started) if logs else {}
                if len(found) == len(STAGES):
                    return found
                time.sleep(0.1)
        finally:
            _stop(process)
    raise TimeoutError(f"{TIMEOUT_SECONDS}초 안에 켜지지 않았습니다. 찾은 단계: {list(found)}")


def _stop(process: subprocess.Popen) -> None:
    """실행 파일은 자신을 푼 뒤 자식 프로세스로 다시 켜지므로 함께 끈다."""
    if sys.platform == "win32":
        subprocess.run(
            ["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True, check=False
        )
    else:
        os.killpg(process.pid, signal.SIGKILL)
    process.wait(timeout=10)


def format_table(runs: list[dict[str, float]]) -> str:
    names = [name for name, _ in STAGES]
    lines = ["| 실행 | " + " | ".join(names) + " |", "| --- |" + " ---: |" * len(names)]
    for number, run in enumerate(runs, start=1):
        lines.append(f"| {number}번째 | " + " | ".join(f"{run[n]:.1f}초" for n in names) + " |")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("--runs", type=int, default=3)
    args = parser.parse_args()
    table = format_table([measure_once(args.executable) for _ in range(args.runs)])
    print(table)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as file:
            file.write(f"### 실행 파일이 켜지는 시간\n\n{table}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())

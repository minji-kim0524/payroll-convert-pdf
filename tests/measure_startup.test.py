"""scripts/measure_startup.py 테스트. 실행 파일은 켜지 않고 기록 읽기와 표만 확인한다."""

import importlib.util
from datetime import datetime
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[1] / "scripts" / "measure_startup.py"


@pytest.fixture(scope="module")
def script():
    spec = importlib.util.spec_from_file_location("measure_startup", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_stage_seconds_reads_each_stage(script):
    log = (
        "머리말\n\n10:00:02.500  기록 시작 2026-12-24, 프로그램 버전 0.2.0\n"
        "10:00:03.000  창이 보임\n10:00:05.250  라이브러리 준비됨 (2.2초)\n"
    )

    found = script.stage_seconds(log, datetime(2026, 12, 24, 10, 0, 1))

    assert found == pytest.approx({"압축 풀기": 1.5, "창이 보임": 2.0, "준비 끝": 4.25})


def test_stage_seconds_over_midnight(script):
    found = script.stage_seconds("00:00:01.000  창이 보임\n", datetime(2026, 12, 24, 23, 59, 59))

    assert found == pytest.approx({"창이 보임": 2.0})


def test_format_table_has_row_per_run(script):
    run = {"압축 풀기": 1.0, "창이 보임": 2.04, "준비 끝": 3.0}

    assert script.format_table([run, run]).splitlines()[2:] == [
        "| 1번째 | 1.0초 | 2.0초 | 3.0초 |",
        "| 2번째 | 1.0초 | 2.0초 | 3.0초 |",
    ]

"""core/warmup.py 테스트. 무거운 라이브러리를 창이 뜬 뒤에 불러오는지 확인한다."""

import subprocess
import sys

from payslip.core import diagnostics, warmup


def test_importing_app_does_not_load_heavy_libraries():
    """화면 코드가 이 라이브러리를 맨 위에서 import하면 창이 늦게 뜬다."""
    code = (
        "import sys, payslip.ui.app, payslip.converters.excel_com\n"
        "from payslip.core.warmup import HEAVY_LIBRARIES\n"
        "print([name for name in (*HEAVY_LIBRARIES, 'cryptography') if name in sys.modules])"
    )

    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)

    assert result.stdout.strip() == "[]", result.stderr


def test_start_warmup_loads_libraries_and_notes_time():
    log = diagnostics.start_log(None)

    warmup.start_warmup().join(timeout=30)

    assert all(name in sys.modules for name in warmup.HEAVY_LIBRARIES)
    assert warmup.READY_NOTE in log.text()


def test_load_libraries_failure_is_noted_not_raised(monkeypatch):
    log = diagnostics.start_log(None)
    monkeypatch.setattr(warmup, "HEAVY_LIBRARIES", ("payslip_없는_라이브러리",))

    warmup.load_libraries()

    assert "라이브러리 미리 불러오기 실패: ModuleNotFoundError" in log.text()

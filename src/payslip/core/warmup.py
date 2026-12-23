"""엑셀·PDF 라이브러리를 창이 뜬 뒤에 미리 불러온다.

이 라이브러리들은 불러오는 데 오래 걸린다. (한 파일로 묶은 실행 파일은 켤 때마다 새로 풀리므로
백신·운영체제가 매번 다시 검사한다) 그래서 쓰는 함수 안에서 import해 창을 먼저 띄우고,
담당자가 파일을 고르는 동안 뒤에서 불러 둔다. 다 불러오기 전에 파일을 골라도 그때 마저 불러온다.
"""

import importlib
import threading
import time

from payslip.core import diagnostics

HEAVY_LIBRARIES = ("openpyxl", "msoffcrypto", "pypdf")
READY_NOTE = "라이브러리 준비됨"


def start_warmup() -> threading.Thread:
    """뒤에서 라이브러리를 불러오기 시작한다."""
    thread = threading.Thread(target=load_libraries, name="warmup")
    thread.start()
    return thread


def load_libraries() -> None:
    """불러오지 못해도 멈추지 않는다. 실제로 쓸 때 같은 오류가 나고, 그때 담당자에게 알린다."""
    started = time.monotonic()
    try:
        for name in HEAVY_LIBRARIES:
            importlib.import_module(name)
    except Exception as error:
        diagnostics.note_error("라이브러리 미리 불러오기 실패", error)
    else:
        diagnostics.note(f"{READY_NOTE} ({time.monotonic() - started:.1f}초)")

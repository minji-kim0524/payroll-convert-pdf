"""여러 곳에서 함께 쓰는 파일 저장 도우미."""

import os
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import BinaryIO

from payslip import config


def replace_atomically(destination: Path, write: Callable[[BinaryIO], None]) -> None:
    """같은 폴더의 임시 파일에 write로 다 쓴 뒤 destination과 바꿔 넣는다.

    쓰는 도중 실패하거나 프로그램이 꺼져도 예전 destination이 깨지거나 반쯤 쓴 파일이 남지 않는다.
    실패하면 임시 파일을 지우고 오류(보통 OSError)를 그대로 낸다.
    destination이 이미 있으면 바꿔 쓴다.
    """
    temp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            dir=destination.parent, prefix=f".{config.TEMP_PREFIX}", suffix=".tmp", delete=False
        ) as temp_file:
            temp_path = Path(temp_file.name)
            write(temp_file)
        os.replace(temp_path, destination)
    except BaseException:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)
        raise

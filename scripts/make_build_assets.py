"""실행 파일(.exe)에 넣을 아이콘과 버전 정보 파일을 만든다. scripts/build_exe.bat이 쓴다.

- PayslipPDF.ico: payslip.ui.icon이 그린 아이콘 (그림 파일은 저장소에 두지 않는다)
- version_info.txt: PyInstaller --version-file 형식. 탐색기의 파일 속성 > 자세히에 보인다.
  버전은 src/payslip/__init__.py의 __version__ 한 곳에서 읽는다.

사용법: python scripts/make_build_assets.py <만들 폴더>
"""

import argparse
import sys
from pathlib import Path

from payslip import __version__
from payslip.ui.app import WINDOW_TITLE
from payslip.ui.icon import icon_ico

ICON_FILENAME = "PayslipPDF.ico"
VERSION_FILENAME = "version_info.txt"
EXE_FILENAME = "PayslipPDF.exe"


def version_numbers(version: str) -> tuple[int, int, int, int]:
    """'0.1.0' → (0, 1, 0, 0). Windows 버전 정보는 숫자 네 개를 쓴다."""
    parts = version.split(".")
    if not 1 <= len(parts) <= 4 or not all(part.isdigit() for part in parts):
        raise ValueError(f"버전 번호는 '주.부.수' 숫자여야 합니다: {version!r}")
    numbers = [int(part) for part in parts] + [0] * (4 - len(parts))
    return numbers[0], numbers[1], numbers[2], numbers[3]


def version_info_text(version: str) -> str:
    """PyInstaller가 읽는 버전 정보(VSVersionInfo) 내용."""
    numbers = version_numbers(version)
    strings = {
        "FileDescription": WINDOW_TITLE,
        "FileVersion": version,
        "InternalName": "PayslipPDF",
        "OriginalFilename": EXE_FILENAME,
        "ProductName": WINDOW_TITLE,
        "ProductVersion": version,
    }
    string_lines = ",\n".join(
        f"          StringStruct({key!r}, {value!r})" for key, value in strings.items()
    )
    # 0x0412: 한국어, 1200(0x04B0): 유니코드
    return f"""# scripts/make_build_assets.py가 만든 파일. 직접 고치지 않는다.
VSVersionInfo(
  ffi=FixedFileInfo(
    filevers={numbers},
    prodvers={numbers},
    mask=0x3f,
    flags=0x0,
    OS=0x40004,
    fileType=0x1,
    subtype=0x0,
    date=(0, 0)
  ),
  kids=[
    StringFileInfo([
      StringTable(
        '041204B0',
        [
{string_lines}
        ])
    ]),
    VarFileInfo([VarStruct('Translation', [0x0412, 1200])])
  ]
)
"""


def write_build_assets(directory: Path, version: str = __version__) -> tuple[Path, Path]:
    """directory에 아이콘과 버전 정보 파일을 만들고 두 경로를 돌려준다."""
    directory.mkdir(parents=True, exist_ok=True)
    icon_path = directory / ICON_FILENAME
    icon_path.write_bytes(icon_ico())
    version_path = directory / VERSION_FILENAME
    version_path.write_text(version_info_text(version), encoding="utf-8")
    return icon_path, version_path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    for path in write_build_assets(args.directory):
        print(f"만들었습니다: {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

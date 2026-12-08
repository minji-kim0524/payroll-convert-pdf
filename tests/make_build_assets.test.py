"""scripts/make_build_assets.py 테스트. 실행 파일용 아이콘·버전 정보 파일을 확인한다."""

import ast
import importlib.util
from pathlib import Path

import pytest

from payslip import __version__

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "make_build_assets.py"


@pytest.fixture(scope="module")
def script():
    spec = importlib.util.spec_from_file_location("make_build_assets", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    ("version", "expected"),
    [("0.1.0", (0, 1, 0, 0)), ("1.12.3", (1, 12, 3, 0)), ("2", (2, 0, 0, 0))],
)
def test_version_numbers_pads_to_four(script, version, expected):
    assert script.version_numbers(version) == expected


@pytest.mark.parametrize("version", ["", "0.1.0-beta", "1.2.3.4.5", "v0.1.0"])
def test_version_numbers_rejects_non_numeric(script, version):
    with pytest.raises(ValueError):
        script.version_numbers(version)


def test_version_info_text_is_python_expression_with_version_and_title(script):
    text = script.version_info_text("1.2.3")

    ast.parse(text, mode="exec")  # PyInstaller는 이 내용을 파이썬 식으로 읽는다
    assert "filevers=(1, 2, 3, 0)" in text
    assert "StringStruct('ProductVersion', '1.2.3')" in text
    assert "StringStruct('FileDescription', '급여명세서 PDF 만들기')" in text
    assert "StringStruct('OriginalFilename', 'PayslipPDF.exe')" in text


def test_write_build_assets_uses_package_version(script, tmp_path):
    icon_path, version_path = script.write_build_assets(tmp_path / "build")

    assert icon_path.read_bytes()[:4] == b"\x00\x00\x01\x00"
    assert f"StringStruct('FileVersion', '{__version__}')" in version_path.read_text(
        encoding="utf-8"
    )

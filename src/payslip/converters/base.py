"""③ 시트 → PDF 변환기의 공통 인터페이스."""

from collections.abc import Sequence
from pathlib import Path
from typing import Protocol


class ConversionError(Exception):
    """시트를 PDF로 변환하지 못했을 때 발생한다."""


def sheet_not_found(sheet_name: str) -> ConversionError:
    """급여대장에 sheet_name 시트가 없을 때의 오류. 두 변환기가 같은 문구를 쓴다."""
    return ConversionError(f"급여대장에서 '{sheet_name}' 시트를 찾지 못했습니다.")


class PdfConverter(Protocol):
    """급여대장의 시트 하나를 PDF 파일 하나로 변환한다.

    구현체: ExcelConverter(Windows + Excel), LibreOfficeConverter(Mac·Excel 없는 PC).
    """

    def prepare(self, workbook_path: Path, sheet_names: Sequence[str]) -> None:
        """앞으로 convert를 부를 시트를 순서대로 미리 알린다. 여러 명을 묶어 변환할 때 쓴다.

        부르지 않아도 convert는 똑같이 동작한다. 여기서는 변환하지 않고 오류도 내지 않는다.
        """
        ...

    def convert(self, workbook_path: Path, sheet_name: str, output_path: Path) -> None:
        """workbook_path의 sheet_name 시트를 output_path에 암호화 전 PDF로 저장한다."""
        ...

    def close(self) -> None:
        """변환에 쓴 프로그램(Excel 등)과 임시 폴더를 정리한다. 여러 번 불러도 된다."""
        ...

"""방안 A: pywin32로 Microsoft Excel을 조작해 시트를 PDF로 내보낸다 (Windows 전용)."""

from pathlib import Path


class ExcelConverter:
    """Excel의 Worksheet.ExportAsFixedFormat으로 시트를 PDF로 변환한다."""

    def convert(self, workbook_path: Path, sheet_name: str, output_path: Path) -> None:
        raise NotImplementedError("Excel 변환기는 아직 구현 전입니다.")

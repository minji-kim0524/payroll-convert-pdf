"""방안 B: LibreOffice를 화면 없이(headless) 실행해 시트를 PDF로 변환한다."""

from pathlib import Path


class LibreOfficeConverter:
    """LibreOffice로 시트를 PDF로 변환한다.

    Excel과 출력 모양이 같은지 실제 파일로 검증이 필요하다.
    """

    def convert(self, workbook_path: Path, sheet_name: str, output_path: Path) -> None:
        raise NotImplementedError("LibreOffice 변환기는 아직 구현 전입니다.")

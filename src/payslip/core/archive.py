"""생성 결과를 압축 파일 하나로 저장한다: 만든 PDF + 성공·실패 목록(엑셀).

PDF는 직원별 암호가 걸린 그대로 넣는다. 목록에는 주민번호·비밀번호를 넣지 않는다.
"""

import io
import os
import tempfile
import zipfile
from pathlib import Path

from openpyxl import Workbook

from payslip import config
from payslip.core.pipeline import Report

RESULT_SUCCEEDED = "성공"
RESULT_FAILED = "실패"
ARCHIVE_SUFFIX = ".zip"


class ArchiveError(Exception):
    """결과 압축 파일을 만들지 못했을 때 발생한다."""


def make_result_rows(report: Report) -> list[tuple[str, str, str, str]]:
    """목록의 줄: (시트, 파일 이름, 결과, 이유). 성공한 직원 다음에 실패한 직원을 둔다."""
    sheet_names = report.succeeded_sheet_names
    if len(sheet_names) != len(report.succeeded):  # 시트 이름을 모르면 빈칸으로 둔다
        sheet_names = ("",) * len(report.succeeded)
    rows = [
        (sheet_name, path.name, RESULT_SUCCEEDED, "")
        for sheet_name, path in zip(sheet_names, report.succeeded, strict=True)
    ]
    rows += [(failure.sheet_name, "", RESULT_FAILED, failure.reason) for failure in report.failed]
    return rows


def make_archive_path(path: Path) -> Path:
    """저장할 압축 파일 경로. 이름이 .zip으로 끝나지 않으면 .zip을 붙인다.

    예: '결과' → '결과.zip', '김철수.pdf' → '김철수.pdf.zip'
    """
    if path.suffix.lower() == ARCHIVE_SUFFIX:
        return path
    return path.with_name(path.name + ARCHIVE_SUFFIX)


def write_result_archive(report: Report, destination: Path) -> Path:
    """만든 PDF와 생성 결과 목록을 압축 파일로 저장하고, 실제로 저장한 경로를 돌려준다.

    destination 이름이 .zip으로 끝나지 않으면 .zip을 붙여 저장한다. (결과 PDF를 덮어쓰지 않게)
    같은 폴더의 임시 파일에 다 쓴 뒤 바꿔 넣으므로, 실패하면 반쯤 쓴 압축 파일이 남지 않는다.
    destination이 이미 있으면 바꿔 쓴다. (저장 창에서 담당자가 덮어쓰기를 확인한다)
    """
    destination = make_archive_path(destination)
    if any(_is_same_file(destination, path) for path in report.succeeded):
        raise ArchiveError(f"결과 PDF와 같은 이름으로는 저장할 수 없습니다: {destination.name}")
    missing = [path.name for path in report.succeeded if not path.is_file()]
    if missing:
        raise ArchiveError(
            "결과 폴더에서 PDF를 찾지 못했습니다. 옮기거나 지우지 않았는지 확인해 주세요: "
            + ", ".join(missing)
        )

    temp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            dir=destination.parent, prefix=".payslip-", suffix=".zip", delete=False
        ) as temp_file:
            temp_path = Path(temp_file.name)
            with zipfile.ZipFile(temp_file, "w", zipfile.ZIP_DEFLATED) as archive:
                archive.writestr(config.RESULT_LIST_FILENAME, _make_result_list(report))
                for path in report.succeeded:
                    archive.write(path, arcname=path.name)
        os.replace(temp_path, destination)
    except OSError as error:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)
        raise ArchiveError(
            f"압축 파일을 저장하지 못했습니다: {destination.name} "
            "(저장 위치에 쓸 수 있는지, 같은 파일이 열려 있지 않은지 확인해 주세요)"
        ) from error
    return destination


def _is_same_file(first: Path, second: Path) -> bool:
    return first.resolve() == second.resolve()


def _make_result_list(report: Report) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "생성 결과"
    rows = [config.RESULT_LIST_HEADERS, *make_result_rows(report)]
    for row_number, row in enumerate(rows, start=1):
        for column_number, value in enumerate(row, start=1):
            if not value:
                continue
            cell = sheet.cell(row=row_number, column=column_number, value=value)
            # '='로 시작하는 시트 이름 등이 수식으로 저장되지 않게 모든 칸을 글자로 둔다
            cell.data_type = "s"
    for column, width in zip("ABCD", (16, 36, 8, 60), strict=True):
        sheet.column_dimensions[column].width = width
    output = io.BytesIO()
    workbook.save(output)
    return output.getvalue()

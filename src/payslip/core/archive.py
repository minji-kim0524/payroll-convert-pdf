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


def write_result_archive(report: Report, destination: Path) -> None:
    """만든 PDF와 생성 결과 목록을 destination(.zip)에 저장한다.

    같은 폴더의 임시 파일에 다 쓴 뒤 바꿔 넣으므로, 실패하면 반쯤 쓴 압축 파일이 남지 않는다.
    destination이 이미 있으면 바꿔 쓴다. (저장 창에서 담당자가 덮어쓰기를 확인한다)
    """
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


def _make_result_list(report: Report) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "생성 결과"
    sheet.append(list(config.RESULT_LIST_HEADERS))
    for row in make_result_rows(report):
        sheet.append(list(row))
    for column, width in zip("ABCD", (16, 36, 8, 60), strict=True):
        sheet.column_dimensions[column].width = width
    output = io.BytesIO()
    workbook.save(output)
    return output.getvalue()

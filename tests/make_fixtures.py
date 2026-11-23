"""테스트용 가짜 급여대장·주민번호 명부·PDF를 만든다.

실제 데이터는 절대 쓰지 않는다. 가짜 주민번호는 뒷자리 0000001부터 순번으로 만든다.
테스트는 이 모듈의 함수를 import해서 tmp_path에 파일을 만든다.
직접 열어 볼 샘플이 필요하면 실행한다: python tests/make_fixtures.py
"""

from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path

from msoffcrypto.format.ooxml import OOXMLFile
from openpyxl import Workbook
from pypdf import PdfWriter

FAKE_EMPLOYEES = ("김철수", "이영희", "박민수")
ROSTER_HEADER = ("이름", "주민등록번호")
FIXTURES_DIR = Path(__file__).parent / "fixtures"
FAKE_FILE_PASSWORD = "test-pass"  # 테스트용 엑셀 파일 암호


def fake_resident_number(sequence: int, birth_date: str = "000000") -> str:
    """가짜 주민등록번호를 만든다. 예: 1 → '000000-0000001'

    동명이인 테스트처럼 생년월일이 필요하면 birth_date로 앞자리를 준다.
    뒷자리는 여전히 0000001부터의 순번이라 실제 주민번호 형식과 다르다.
    """
    return f"{birth_date}-{sequence:07d}"


def fake_roster_rows(names: Iterable[str] = FAKE_EMPLOYEES) -> list[tuple[str, str]]:
    """이름마다 순번 가짜 주민번호를 붙인 명부 행을 만든다."""
    return [(name, fake_resident_number(seq)) for seq, name in enumerate(names, start=1)]


def create_payroll_workbook(
    path: Path,
    employee_names: Sequence[str] = FAKE_EMPLOYEES,
    extra_sheets: Sequence[str] = ("요약",),
    roster_rows: Sequence[Sequence[object]] | None = None,
    roster_sheet: str = "직원명부",
    employee_ids: Mapping[str, str] | None = None,
) -> Path:
    """직원별 시트가 있는 가짜 급여대장을 만든다.

    roster_rows를 주면 명부 시트도 같은 파일 안에 만든다.
    employee_ids(시트 이름 → 사번)를 주면 그 시트의 4행에 '사번'과 값을 적는다.
    """
    workbook = Workbook()
    workbook.remove(workbook.active)
    for sheet_name in extra_sheets:
        workbook.create_sheet(sheet_name)["A1"] = sheet_name
    for name in employee_names:
        sheet = workbook.create_sheet(name)
        sheet["A1"] = "급여명세서"
        sheet["A2"] = name
        sheet["A3"], sheet["B3"] = "지급액", 3_000_000
        if employee_ids and name in employee_ids:
            sheet["A4"], sheet["B4"] = "사번", employee_ids[name]
    if roster_rows is not None:
        _fill_roster_sheet(workbook.create_sheet(roster_sheet), roster_rows)
    workbook.save(path)
    return path


def create_roster_workbook(
    path: Path,
    rows: Sequence[Sequence[object]],
    sheet_title: str = "직원명부",
    header: Sequence[str] = ROSTER_HEADER,
    title_rows: int = 0,
) -> Path:
    """별도 파일 형태의 가짜 주민번호 명부를 만든다.

    title_rows만큼 헤더 위에 제목 줄을 넣어, 헤더가 1행이 아닌 경우도 만들 수 있다.
    """
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = sheet_title
    for _ in range(title_rows):
        sheet.append(["2026년 직원 명부"])
    _fill_roster_sheet(sheet, rows, header)
    workbook.save(path)
    return path


def encrypt_workbook(source: Path, destination: Path, password: str = FAKE_FILE_PASSWORD) -> Path:
    """엑셀의 '암호로 보호'처럼 암호를 건 사본을 만든다."""
    with source.open("rb") as plain, destination.open("wb") as output:
        OOXMLFile(plain).encrypt(password, output)
    return destination


def write_blank_pdf(path: Path) -> Path:
    """빈 페이지 한 장짜리 PDF를 만든다."""
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    with path.open("wb") as output:
        writer.write(output)
    return path


def _fill_roster_sheet(
    sheet, rows: Sequence[Sequence[object]], header: Sequence[str] = ROSTER_HEADER
) -> None:
    sheet.append(list(header))
    for row in rows:
        sheet.append(list(row))


def main() -> None:
    """tests/fixtures/에 열어 볼 수 있는 샘플 파일을 만든다."""
    FIXTURES_DIR.mkdir(exist_ok=True)
    payroll = create_payroll_workbook(
        FIXTURES_DIR / "2026년 10월 급여대장.xlsx", roster_rows=fake_roster_rows()
    )
    roster = create_roster_workbook(FIXTURES_DIR / "직원명부.xlsx", fake_roster_rows())
    print(f"생성: {payroll}\n생성: {roster}")


if __name__ == "__main__":
    main()

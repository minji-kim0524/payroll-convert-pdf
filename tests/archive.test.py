"""core/archive.py 테스트. 결과 압축 파일의 내용과 실패 처리를 확인한다."""

import io
import zipfile
from pathlib import Path

import pytest
from make_fixtures import write_blank_pdf
from openpyxl import load_workbook

from payslip import config
from payslip.core.archive import (
    ArchiveError,
    make_archive_path,
    make_result_rows,
    write_result_archive,
)
from payslip.core.encrypt import encrypt_pdf
from payslip.core.pipeline import Failure, Report


@pytest.fixture
def report(tmp_path) -> Report:
    output_dir = tmp_path / "10월 급여명세서"
    output_dir.mkdir()
    plain = write_blank_pdf(tmp_path / "plain.pdf")
    paths = []
    for name, password in (("김철수", "0000001"), ("김민지_980101", "0000002")):
        path = output_dir / f"10월 급여명세서({name}).pdf"
        encrypt_pdf(plain, path, password)
        paths.append(path)
    return Report(
        tuple(paths),
        (Failure("이영희", "PDF 변환에 실패했습니다: 인쇄 영역이 비어 있습니다"),),
        ("김철수", "김민지(2)"),
    )


def _read_list(archive: zipfile.ZipFile) -> list[tuple]:
    workbook = load_workbook(io.BytesIO(archive.read(config.RESULT_LIST_FILENAME)))
    return [tuple(row) for row in workbook.active.iter_rows(values_only=True)]


def test_write_result_archive_contains_pdfs_and_result_list(report, tmp_path):
    destination = tmp_path / "10월 급여명세서.zip"

    write_result_archive(report, destination)

    with zipfile.ZipFile(destination) as archive:
        assert sorted(archive.namelist()) == sorted(
            [config.RESULT_LIST_FILENAME, *(path.name for path in report.succeeded)]
        )
        for path in report.succeeded:  # 암호가 걸린 PDF를 그대로 넣는다
            assert archive.read(path.name) == path.read_bytes()
        assert _read_list(archive) == [
            config.RESULT_LIST_HEADERS,
            ("김철수", "10월 급여명세서(김철수).pdf", "성공", None),
            ("김민지(2)", "10월 급여명세서(김민지_980101).pdf", "성공", None),
            ("이영희", None, "실패", "PDF 변환에 실패했습니다: 인쇄 영역이 비어 있습니다"),
        ]


def test_write_result_archive_list_never_contains_passwords(report, tmp_path):
    destination = tmp_path / "결과.zip"

    write_result_archive(report, destination)

    with zipfile.ZipFile(destination) as archive:
        cells = [str(cell) for row in _read_list(archive) for cell in row]
    assert not any("0000001" in cell or "0000002" in cell for cell in cells)


def test_write_result_archive_all_failed_contains_only_list(tmp_path):
    destination = tmp_path / "결과.zip"

    write_result_archive(Report((), (Failure("이영희", "이유"),)), destination)

    with zipfile.ZipFile(destination) as archive:
        assert archive.namelist() == [config.RESULT_LIST_FILENAME]


def test_write_result_archive_replaces_existing_file(report, tmp_path):
    destination = tmp_path / "결과.zip"
    destination.write_bytes(b"old")

    write_result_archive(report, destination)

    assert zipfile.is_zipfile(destination)


def test_write_result_archive_missing_pdf_raises_and_writes_nothing(report, tmp_path):
    report.succeeded[0].unlink()
    destination = tmp_path / "결과.zip"

    with pytest.raises(ArchiveError, match="김철수"):
        write_result_archive(report, destination)
    assert not destination.exists()


def test_write_result_archive_unwritable_place_raises_and_leaves_no_temp(report, tmp_path):
    destination = tmp_path / "없는 폴더" / "결과.zip"

    with pytest.raises(ArchiveError, match="저장하지 못했습니다"):
        write_result_archive(report, destination)
    assert list(tmp_path.glob("**/.payslip-*")) == []


def test_write_result_archive_temp_file_removed_when_writing_fails(report, tmp_path, monkeypatch):
    def broken_write(*args, **kwargs):
        raise OSError("디스크가 가득 참")

    monkeypatch.setattr(zipfile.ZipFile, "write", broken_write)

    with pytest.raises(ArchiveError):
        write_result_archive(report, tmp_path / "결과.zip")
    assert list(tmp_path.glob(".payslip-*")) == []
    assert not (tmp_path / "결과.zip").exists()


def test_make_result_rows_without_sheet_names_leaves_sheet_blank():
    rows = make_result_rows(Report((Path("a.pdf"),), ()))

    assert rows == [("", "a.pdf", "성공", "")]


def test_write_result_archive_returns_saved_path(report, tmp_path):
    destination = tmp_path / "결과.ZIP"

    assert write_result_archive(report, destination) == destination


def test_write_result_archive_pdf_name_gets_zip_suffix_and_keeps_pdf(report):
    pdf = report.succeeded[0]
    original = pdf.read_bytes()

    saved = write_result_archive(report, pdf)

    assert saved == pdf.with_name(pdf.name + ".zip")
    assert zipfile.is_zipfile(saved)
    assert pdf.read_bytes() == original  # 결과 PDF를 덮어쓰지 않는다


def test_write_result_archive_same_path_as_pdf_rejected(tmp_path):
    output_dir = tmp_path / "out"
    output_dir.mkdir()
    odd = write_blank_pdf(output_dir / "이상한 이름.zip")  # PDF 이름이 .zip으로 끝나는 경우

    with pytest.raises(ArchiveError, match="같은 이름"):
        write_result_archive(Report((odd,), (), ("김철수",)), odd)
    assert not zipfile.is_zipfile(odd)


def test_make_archive_path_adds_zip_only_when_missing():
    assert make_archive_path(Path("결과")) == Path("결과.zip")
    assert make_archive_path(Path("결과.Zip")) == Path("결과.Zip")
    assert make_archive_path(Path("김철수.pdf")) == Path("김철수.pdf.zip")


def test_write_result_archive_formula_like_sheet_name_stored_as_text(tmp_path):
    destination = tmp_path / "결과.zip"

    write_result_archive(Report((), (Failure('=HYPERLINK("x")', "이유"),)), destination)

    with zipfile.ZipFile(destination) as archive:
        workbook = load_workbook(io.BytesIO(archive.read(config.RESULT_LIST_FILENAME)))
    cell = workbook.active["A2"]
    assert cell.value == '=HYPERLINK("x")'
    assert cell.data_type == "s"

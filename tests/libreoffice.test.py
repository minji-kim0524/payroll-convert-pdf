"""converters/libreoffice.py 테스트.

시트만 남긴 복사본 만들기와 명령 실행 흐름은 가짜 soffice로 확인한다.
실제 LibreOffice 변환은 LibreOffice가 설치된 PC에서만 돌고, 없으면 건너뛴다.
"""

import os
import subprocess
import time
import zipfile
from pathlib import Path

import pytest
from make_fixtures import create_payroll_workbook, write_blank_pdf
from openpyxl import load_workbook
from pypdf import PdfReader, PdfWriter

from payslip import config
from payslip.converters import libreoffice
from payslip.converters.base import ConversionError
from payslip.converters.libreoffice import (
    LibreOfficeConverter,
    find_soffice,
    remove_leftover_settings,
    write_single_sheet_workbook,
)

SHEETS = ("요약", "김철수", "이영희", "박민수")


def _sheet_states(path: Path) -> dict[str, str]:
    workbook = load_workbook(path)
    return {sheet.title: sheet.sheet_state for sheet in workbook.worksheets}


@pytest.fixture
def payroll(tmp_path) -> Path:
    return create_payroll_workbook(tmp_path / "급여대장.xlsx")


# ── write_single_sheet_workbook ──────────────────


def test_write_single_sheet_workbook_target_sheet_only_visible(payroll, tmp_path):
    copy = tmp_path / "copy.xlsx"

    write_single_sheet_workbook(payroll, "이영희", copy)

    assert _sheet_states(copy) == {
        "요약": "hidden",
        "김철수": "hidden",
        "이영희": "visible",
        "박민수": "hidden",
    }
    assert load_workbook(copy).active.title == "이영희"


def test_write_single_sheet_workbook_keeps_sheet_contents(payroll, tmp_path):
    copy = tmp_path / "copy.xlsx"

    write_single_sheet_workbook(payroll, "김철수", copy)

    sheet = load_workbook(copy)["김철수"]
    assert (sheet["A2"].value, sheet["B3"].value) == ("김철수", 3_000_000)


def test_write_single_sheet_workbook_result_is_valid_zip(payroll, tmp_path):
    copy = tmp_path / "copy.xlsx"

    write_single_sheet_workbook(payroll, "김철수", copy)

    with zipfile.ZipFile(copy) as archive:
        assert archive.testzip() is None


def test_write_single_sheet_workbook_leaves_original_unchanged(payroll, tmp_path):
    before = payroll.read_bytes()

    write_single_sheet_workbook(payroll, "김철수", tmp_path / "copy.xlsx")

    assert payroll.read_bytes() == before
    assert set(_sheet_states(payroll).values()) == {"visible"}


def test_write_single_sheet_workbook_hidden_target_becomes_visible(tmp_path):
    path = create_payroll_workbook(tmp_path / "급여대장.xlsx")
    workbook = load_workbook(path)
    workbook["박민수"].sheet_state = "hidden"
    workbook.save(path)
    copy = tmp_path / "copy.xlsx"

    write_single_sheet_workbook(path, "박민수", copy)

    assert _sheet_states(copy)["박민수"] == "visible"
    assert _sheet_states(copy)["김철수"] == "hidden"


def test_write_single_sheet_workbook_special_characters_in_name_found(tmp_path):
    path = create_payroll_workbook(
        tmp_path / "급여대장.xlsx", employee_names=["R&D 김철수", "<인턴> 이영희"]
    )
    copy = tmp_path / "copy.xlsx"

    write_single_sheet_workbook(path, "<인턴> 이영희", copy)

    assert _sheet_states(copy)["<인턴> 이영희"] == "visible"
    assert _sheet_states(copy)["R&D 김철수"] == "hidden"


def test_write_single_sheet_workbook_missing_sheet_raises_and_leaves_no_file(payroll, tmp_path):
    copy = tmp_path / "copy.xlsx"

    with pytest.raises(ConversionError, match="없는직원"):
        write_single_sheet_workbook(payroll, "없는직원", copy)
    assert not copy.exists()


def test_write_single_sheet_workbook_not_xlsx_raises(tmp_path):
    fake = tmp_path / "급여대장.xls"
    fake.write_bytes(b"not a zip file")

    with pytest.raises(ConversionError, match=".xlsx"):
        write_single_sheet_workbook(fake, "김철수", tmp_path / "copy.xls")


# ── find_soffice ─────────────────────────────────


def test_find_soffice_on_path_returns_it(monkeypatch):
    monkeypatch.setattr(libreoffice.shutil, "which", lambda name: f"/usr/bin/{name}")

    assert find_soffice() == Path("/usr/bin/soffice")


def test_find_soffice_install_path_used_when_not_on_path(monkeypatch, tmp_path):
    installed = tmp_path / "soffice"
    installed.touch()
    monkeypatch.setattr(libreoffice.shutil, "which", lambda name: None)
    monkeypatch.setattr(config, "LIBREOFFICE_INSTALL_PATHS", ("/없는/경로/soffice", str(installed)))

    assert find_soffice() == installed


def test_find_soffice_nowhere_returns_none(monkeypatch):
    monkeypatch.setattr(libreoffice.shutil, "which", lambda name: None)
    monkeypatch.setattr(config, "LIBREOFFICE_INSTALL_PATHS", ())

    assert find_soffice() is None


# ── LibreOfficeConverter.convert (가짜 soffice) ──


class FakeSoffice:
    """subprocess.run 대신 불린다. 받은 명령을 기록하고, 정상이면 PDF를 만든다."""

    def __init__(
        self, returncode: int = 0, writes_pdf: bool = True, error: Exception | None = None
    ):
        self.returncode = returncode
        self.writes_pdf = writes_pdf
        self.error = error
        self.commands: list[list[str]] = []
        self.environments: list[dict[str, str] | None] = []
        self.visible_sheets: list[list[str]] = []

    def __call__(self, command, **kwargs):
        self.commands.append(command)
        self.environments.append(kwargs.get("env"))
        if self.error:
            raise self.error
        source = Path(command[-1])
        output_dir = Path(command[command.index("--outdir") + 1])
        states = _sheet_states(source)
        self.visible_sheets.append([name for name, state in states.items() if state == "visible"])
        if self.writes_pdf:
            write_blank_pdf(output_dir / f"{source.stem}.pdf")
        return subprocess.CompletedProcess(command, self.returncode, b"", b"")


@pytest.fixture
def fake_soffice(monkeypatch) -> FakeSoffice:
    fake = FakeSoffice()
    monkeypatch.setattr(libreoffice.subprocess, "run", fake)
    return fake


def test_convert_runs_headless_with_only_target_sheet(payroll, tmp_path, fake_soffice):
    output = tmp_path / "out.pdf"

    LibreOfficeConverter(soffice_path=Path("/fake/soffice")).convert(payroll, "이영희", output)

    command = fake_soffice.commands[0]
    assert command[0] == str(Path("/fake/soffice"))  # Windows에서는 \fake\soffice
    assert "--headless" in command
    assert command[command.index("--convert-to") + 1] == "pdf"
    assert any(part.startswith("-env:UserInstallation=file://") for part in command)
    assert fake_soffice.visible_sheets == [["이영희"]]
    assert len(PdfReader(output).pages) == 1


def test_convert_removes_temporary_copy(payroll, tmp_path, fake_soffice):
    LibreOfficeConverter(soffice_path=Path("/fake/soffice")).convert(
        payroll, "김철수", tmp_path / "out.pdf"
    )

    work_dir = Path(fake_soffice.commands[0][-1]).parent
    assert not work_dir.exists()


def test_convert_reuses_profile_between_calls(payroll, tmp_path, fake_soffice):
    converter = LibreOfficeConverter(soffice_path=Path("/fake/soffice"))

    converter.convert(payroll, "김철수", tmp_path / "a.pdf")
    converter.convert(payroll, "이영희", tmp_path / "b.pdf")

    profiles = {
        part for command in fake_soffice.commands for part in command if part.startswith("-env:")
    }
    assert len(profiles) == 1


def test_convert_on_mac_passes_font_folders_to_libreoffice(
    payroll, tmp_path, fake_soffice, monkeypatch
):
    monkeypatch.setattr(libreoffice.sys, "platform", "darwin")
    monkeypatch.delenv("FONTCONFIG_FILE", raising=False)

    converter = LibreOfficeConverter(soffice_path=Path("/fake/soffice"))  # 설정 폴더를 유지한다

    converter.convert(payroll, "김철수", tmp_path / "out.pdf")

    fonts_conf = Path(fake_soffice.environments[0]["FONTCONFIG_FILE"]).read_text(encoding="utf-8")
    assert "<dir>/System/Library/Fonts</dir>" in fonts_conf
    assert "<cachedir>" in fonts_conf


def test_convert_not_on_mac_keeps_environment(payroll, tmp_path, fake_soffice, monkeypatch):
    monkeypatch.setattr(libreoffice.sys, "platform", "linux")

    LibreOfficeConverter(soffice_path=Path("/fake/soffice")).convert(
        payroll, "김철수", tmp_path / "out.pdf"
    )

    assert fake_soffice.environments == [None]


def test_close_removes_settings_folder(payroll, tmp_path, fake_soffice, monkeypatch):
    monkeypatch.setattr(libreoffice.sys, "platform", "darwin")
    monkeypatch.delenv("FONTCONFIG_FILE", raising=False)
    converter = LibreOfficeConverter(soffice_path=Path("/fake/soffice"))
    converter.convert(payroll, "김철수", tmp_path / "out.pdf")
    settings_dir = Path(fake_soffice.environments[0]["FONTCONFIG_FILE"]).parent

    converter.close()
    converter.close()

    assert not settings_dir.exists()


def test_convert_on_mac_keeps_font_cache_outside_settings_folder(
    payroll, tmp_path, fake_soffice, monkeypatch, font_cache_in_tmp
):
    monkeypatch.setattr(libreoffice.sys, "platform", "darwin")
    monkeypatch.delenv("FONTCONFIG_FILE", raising=False)

    fonts_confs = []
    for name in ("a", "b"):
        converter = LibreOfficeConverter(soffice_path=Path("/fake/soffice"))
        converter.convert(payroll, "김철수", tmp_path / f"{name}.pdf")
        fonts_conf = Path(fake_soffice.environments[-1]["FONTCONFIG_FILE"])
        fonts_confs.append(fonts_conf.read_text(encoding="utf-8"))
        converter.close()

    expected = f"<cachedir>{font_cache_in_tmp}</cachedir>"
    assert all(expected in text for text in fonts_confs)  # 두 번 다 같은 공용 캐시
    assert font_cache_in_tmp.is_dir()  # 닫아도 공용 캐시는 남겨 다시 쓴다


def test_convert_on_mac_falls_back_to_settings_folder_cache(
    payroll, tmp_path, fake_soffice, monkeypatch
):
    monkeypatch.setattr(libreoffice.sys, "platform", "darwin")
    monkeypatch.delenv("FONTCONFIG_FILE", raising=False)
    blocker = tmp_path / "파일"
    blocker.write_text("폴더를 만들 수 없게 막는다")
    monkeypatch.setattr(config, "MACOS_FONT_CACHE_DIR", str(blocker / "fontconfig"))

    converter = LibreOfficeConverter(soffice_path=Path("/fake/soffice"))
    converter.convert(payroll, "김철수", tmp_path / "out.pdf")

    fonts_conf = Path(fake_soffice.environments[0]["FONTCONFIG_FILE"])
    expected = f"<cachedir>{fonts_conf.parent / 'fontconfig-cache'}</cachedir>"
    assert expected in fonts_conf.read_text(encoding="utf-8")
    converter.close()


def test_close_cleanup_failure_does_not_raise(monkeypatch):
    converter = LibreOfficeConverter(soffice_path=Path("/fake/soffice"))
    settings_dir = converter._settings_dir

    def locked():
        raise PermissionError(32, "다른 프로세스가 파일을 사용 중입니다")

    monkeypatch.setattr(settings_dir, "cleanup", locked)

    converter.close()  # 오류를 내지 않는다

    monkeypatch.undo()
    settings_dir.cleanup()


# ── 남은 설정 폴더 정리 ──


def _make_settings_folder(root: Path, name: str, age_seconds: float) -> Path:
    folder = root / f"{config.LIBREOFFICE_SETTINGS_PREFIX}{name}"
    (folder / "profile").mkdir(parents=True)
    (folder / "profile" / ".lock").write_text("잠금")
    stamp = time.time() - age_seconds
    os.utime(folder, (stamp, stamp))
    return folder


def test_remove_leftover_settings_removes_only_old_folders(tmp_path):
    day = config.LIBREOFFICE_LEFTOVER_MAX_AGE_SECONDS
    old = _make_settings_folder(tmp_path, "old", age_seconds=2 * day)
    # 방금 만든 폴더는 다른 창에서 쓰는 중일 수 있다
    recent = _make_settings_folder(tmp_path, "recent", age_seconds=60)
    other = tmp_path / "다른-프로그램-폴더"
    other.mkdir()
    os.utime(other, (time.time() - 2 * day,) * 2)

    remove_leftover_settings(tmp_path)

    assert not old.exists()
    assert recent.exists()
    assert other.exists()


def test_remove_leftover_settings_skips_files_and_links(tmp_path):
    day = config.LIBREOFFICE_LEFTOVER_MAX_AGE_SECONDS
    target = tmp_path / "링크가-가리키는-폴더"
    target.mkdir()
    (target / "남아야-하는-파일").write_text("x")
    link = tmp_path / f"{config.LIBREOFFICE_SETTINGS_PREFIX}link"
    try:
        link.symlink_to(target, target_is_directory=True)
    except OSError:
        pytest.skip("이 PC에서는 바로가기(심볼릭 링크)를 만들 수 없습니다.")
    stray_file = tmp_path / f"{config.LIBREOFFICE_SETTINGS_PREFIX}file"
    stray_file.write_text("x")

    remove_leftover_settings(tmp_path, now=time.time() + 2 * day)

    assert (target / "남아야-하는-파일").exists()
    assert stray_file.exists()


def test_remove_leftover_settings_ignores_folders_it_cannot_remove(tmp_path, monkeypatch):
    day = config.LIBREOFFICE_LEFTOVER_MAX_AGE_SECONDS
    old = _make_settings_folder(tmp_path, "old", age_seconds=2 * day)

    def locked(path, **kwargs):
        raise PermissionError(32, "다른 프로세스가 파일을 사용 중입니다")

    monkeypatch.setattr(libreoffice.shutil, "rmtree", locked)

    remove_leftover_settings(tmp_path)  # 오류를 내지 않고 다음 실행 때 다시 지운다

    assert old.exists()


def test_converter_removes_old_leftover_settings_when_created(tmp_path, monkeypatch):
    monkeypatch.setattr(libreoffice.tempfile, "gettempdir", lambda: str(tmp_path))
    day = config.LIBREOFFICE_LEFTOVER_MAX_AGE_SECONDS
    old = _make_settings_folder(tmp_path, "old", age_seconds=2 * day)

    converter = LibreOfficeConverter(soffice_path=Path("/fake/soffice"))

    assert not old.exists()
    assert Path(converter._settings_dir.name).parent == tmp_path
    converter.close()
    assert list(tmp_path.iterdir()) == []


def test_convert_soffice_missing_raises_install_guide(payroll, tmp_path, monkeypatch):
    monkeypatch.setattr(libreoffice, "find_soffice", lambda: None)

    with pytest.raises(ConversionError, match="설치"):
        LibreOfficeConverter().convert(payroll, "김철수", tmp_path / "out.pdf")


def test_convert_nonzero_exit_raises_with_code(payroll, tmp_path, monkeypatch):
    output = tmp_path / "out.pdf"
    monkeypatch.setattr(libreoffice.subprocess, "run", FakeSoffice(returncode=1, writes_pdf=False))

    with pytest.raises(ConversionError, match="종료 코드 1"):
        LibreOfficeConverter(soffice_path=Path("/fake/soffice")).convert(payroll, "김철수", output)
    assert not output.exists()


def test_convert_no_pdf_produced_raises(payroll, tmp_path, monkeypatch):
    monkeypatch.setattr(libreoffice.subprocess, "run", FakeSoffice(writes_pdf=False))

    with pytest.raises(ConversionError, match="PDF 파일을 만들지"):
        LibreOfficeConverter(soffice_path=Path("/fake/soffice")).convert(
            payroll, "김철수", tmp_path / "out.pdf"
        )


def test_convert_timeout_raises_with_seconds(payroll, tmp_path, monkeypatch):
    timeout = subprocess.TimeoutExpired(cmd="soffice", timeout=5)
    monkeypatch.setattr(libreoffice.subprocess, "run", FakeSoffice(error=timeout))

    with pytest.raises(ConversionError, match="5초"):
        LibreOfficeConverter(soffice_path=Path("/fake/soffice"), timeout_seconds=5).convert(
            payroll, "김철수", tmp_path / "out.pdf"
        )


def test_convert_cannot_start_soffice_raises(payroll, tmp_path, monkeypatch):
    monkeypatch.setattr(libreoffice.subprocess, "run", FakeSoffice(error=PermissionError()))

    with pytest.raises(ConversionError, match="실행하지 못했습니다"):
        LibreOfficeConverter(soffice_path=Path("/fake/soffice")).convert(
            payroll, "김철수", tmp_path / "out.pdf"
        )


# ── 여러 명 묶어 변환 (가짜 soffice) ─────────────


class FakeBatchSoffice:
    """받은 파일을 모두 변환한다. PDF 쪽 수를 시트 순서로 달리해 누구의 PDF인지 알 수 있게 한다.

    bad_sheet가 들어 있으면 그 시트만 빼고 만든 뒤 오류로 끝난다. (실제 LibreOffice와 같다)
    """

    def __init__(self, bad_sheet: str | None = None, batch_error: Exception | None = None):
        self.bad_sheet = bad_sheet
        self.batch_error = batch_error
        self.runs: list[list[str]] = []

    def __call__(self, command, **kwargs):
        output_dir = Path(command[command.index("--outdir") + 1])
        sources = [Path(part) for part in command[command.index("--outdir") + 2 :]]
        sheets = [load_workbook(source).active.title for source in sources]
        self.runs.append(sheets)
        if self.batch_error and len(sheets) > 1:
            raise self.batch_error
        for source, sheet in zip(sources, sheets, strict=True):
            if sheet != self.bad_sheet:
                writer = PdfWriter()
                for _ in range(SHEETS.index(sheet) + 1):
                    writer.add_blank_page(100, 100)
                writer.write(output_dir / f"{source.stem}.pdf")
        return subprocess.CompletedProcess(command, int(self.bad_sheet in sheets), b"", b"")


EMPLOYEES = SHEETS[1:]


def _batch_converter(monkeypatch, tmp_path, fake, batch_size=8) -> LibreOfficeConverter:
    monkeypatch.setattr(libreoffice.subprocess, "run", fake)
    monkeypatch.setattr(config, "LIBREOFFICE_BATCH_SIZE", batch_size)
    temp_root = tmp_path / "temp"
    temp_root.mkdir()
    monkeypatch.setattr(libreoffice.tempfile, "tempdir", str(temp_root))
    return LibreOfficeConverter(soffice_path=Path("/fake/soffice"))


def _page_count(path: Path) -> int:
    return len(PdfReader(path).pages)


def _left_files(tmp_path: Path) -> list[Path]:
    """임시 폴더에 남은 급여대장 복사본과 PDF."""
    return [p for p in (tmp_path / "temp").rglob("*") if p.suffix in (".pdf", ".xlsx")]


def test_convert_prepared_sheets_runs_once_and_keeps_each_own_pdf(payroll, tmp_path, monkeypatch):
    fake = FakeBatchSoffice()
    converter = _batch_converter(monkeypatch, tmp_path, fake)

    converter.prepare(payroll, EMPLOYEES)
    for sheet in EMPLOYEES:
        converter.convert(payroll, sheet, tmp_path / f"{sheet}.pdf")

    assert fake.runs == [list(EMPLOYEES)]
    assert [_page_count(tmp_path / f"{sheet}.pdf") for sheet in EMPLOYEES] == [2, 3, 4]
    assert _left_files(tmp_path) == []


def test_convert_batch_is_limited_to_batch_size(payroll, tmp_path, monkeypatch):
    fake = FakeBatchSoffice()
    converter = _batch_converter(monkeypatch, tmp_path, fake, batch_size=2)

    converter.prepare(payroll, EMPLOYEES)
    for sheet in EMPLOYEES:
        converter.convert(payroll, sheet, tmp_path / f"{sheet}.pdf")

    assert fake.runs == [["김철수", "이영희"], ["박민수"]]
    assert _page_count(tmp_path / "박민수.pdf") == 4


def test_convert_batch_starts_from_asked_sheet_when_some_are_skipped(
    payroll, tmp_path, monkeypatch
):
    fake = FakeBatchSoffice()
    converter = _batch_converter(monkeypatch, tmp_path, fake)

    converter.prepare(payroll, EMPLOYEES)
    converter.convert(payroll, "이영희", tmp_path / "out.pdf")

    assert fake.runs == [["이영희", "박민수"]]
    assert _page_count(tmp_path / "out.pdf") == 3


def test_convert_bad_sheet_in_batch_fails_alone(payroll, tmp_path, monkeypatch):
    fake = FakeBatchSoffice(bad_sheet="이영희")
    converter = _batch_converter(monkeypatch, tmp_path, fake)

    converter.prepare(payroll, EMPLOYEES)
    converter.convert(payroll, "김철수", tmp_path / "김철수.pdf")
    with pytest.raises(ConversionError, match="종료 코드 1"):
        converter.convert(payroll, "이영희", tmp_path / "이영희.pdf")
    converter.convert(payroll, "박민수", tmp_path / "박민수.pdf")

    # 묶음이 실패하면 그 묶음의 PDF는 쓰지 않고 한 명씩 다시 만든다
    assert fake.runs == [list(EMPLOYEES), ["김철수"], ["이영희"], ["박민수"]]
    assert _page_count(tmp_path / "박민수.pdf") == 4
    assert _left_files(tmp_path) == []


def test_convert_missing_sheet_in_batch_fails_alone(payroll, tmp_path, monkeypatch):
    converter = _batch_converter(monkeypatch, tmp_path, FakeBatchSoffice())

    converter.prepare(payroll, ["김철수", "없는사람"])
    converter.convert(payroll, "김철수", tmp_path / "김철수.pdf")
    with pytest.raises(ConversionError, match="찾지 못했습니다"):
        converter.convert(payroll, "없는사람", tmp_path / "out.pdf")

    assert _page_count(tmp_path / "김철수.pdf") == 2
    assert _left_files(tmp_path) == []


def test_convert_batch_timeout_switches_to_one_by_one(payroll, tmp_path, monkeypatch):
    fake = FakeBatchSoffice(batch_error=subprocess.TimeoutExpired("soffice", 5))
    converter = _batch_converter(monkeypatch, tmp_path, fake, batch_size=2)

    names = [*EMPLOYEES, "요약"]
    converter.prepare(payroll, names)
    for sheet in names:
        converter.convert(payroll, sheet, tmp_path / f"{sheet}.pdf")

    # 두 번째 묶음은 시도하지 않는다
    assert fake.runs == [["김철수", "이영희"], *([name] for name in names)]


def test_close_removes_pdfs_not_used_yet(payroll, tmp_path, monkeypatch):
    converter = _batch_converter(monkeypatch, tmp_path, FakeBatchSoffice())
    converter.prepare(payroll, EMPLOYEES)
    converter.convert(payroll, "김철수", tmp_path / "out.pdf")
    assert len(_left_files(tmp_path)) == 2  # 멈추면 쓰지 않을, 암호화 전 PDF

    converter.close()

    assert list((tmp_path / "temp").iterdir()) == []


# ── 실제 LibreOffice (설치된 PC에서만) ────────────

requires_libreoffice = pytest.mark.skipif(
    find_soffice() is None, reason="LibreOffice가 설치되어 있지 않습니다."
)


@requires_libreoffice
def test_convert_real_libreoffice_exports_only_target_sheet(payroll, tmp_path):
    output = tmp_path / "out.pdf"

    LibreOfficeConverter().convert(payroll, "이영희", output)

    text = "".join(page.extract_text() for page in PdfReader(output).pages)
    assert "이영희" in text
    assert "김철수" not in text
    assert "요약" not in text


@requires_libreoffice
def test_convert_real_libreoffice_batch_keeps_each_employee_apart(payroll, tmp_path, monkeypatch):
    runs = []
    real_run = subprocess.run

    def counting_run(command, **kwargs):
        runs.append(command)
        return real_run(command, **kwargs)

    monkeypatch.setattr(libreoffice.subprocess, "run", counting_run)
    converter = LibreOfficeConverter()
    converter.prepare(payroll, EMPLOYEES)
    try:
        for sheet in EMPLOYEES:
            converter.convert(payroll, sheet, tmp_path / f"{sheet}.pdf")
    finally:
        converter.close()

    assert len(runs) == 1  # 한 번만 켰다
    for sheet in EMPLOYEES:
        text = "".join(page.extract_text() for page in PdfReader(tmp_path / f"{sheet}.pdf").pages)
        assert [name for name in SHEETS if name in text] == [sheet]

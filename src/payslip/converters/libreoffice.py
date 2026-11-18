"""방안 B: LibreOffice를 화면 없이(headless) 실행해 시트를 PDF로 변환한다.

LibreOffice의 --convert-to pdf는 통합문서의 모든 시트를 한 PDF로 내보낸다.
그래서 급여대장을 임시 폴더에 복사하면서 나머지 시트를 '숨김'으로 바꾸고 그 복사본을 변환한다.
(숨긴 시트는 PDF에 나오지 않는다.) 복사본은 xl/workbook.xml의 시트 표시 상태만 바꾸고
나머지는 원본 그대로 두므로 서식·인쇄 설정·그림·수식이 그대로 유지된다.

Mac에서 화면 없이 실행한 LibreOffice는 macOS 글꼴 폴더를 보지 않아 한글이 빈칸으로 나온다.
그래서 글꼴 폴더를 알려 주는 fontconfig 설정 파일을 만들어 함께 넘긴다.
"""

import html
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from payslip import config
from payslip.converters.base import ConversionError

_WORKBOOK_PART = "xl/workbook.xml"
_COPY_STEM = "sheet"

# 속성 값 안의 '>'도 건너뛸 수 있게 따옴표로 묶인 부분을 통째로 읽는다.
_SHEET_TAG = re.compile(r'<(?:\w+:)?sheet\b(?:[^>"]|"[^"]*")*>')
_WORKBOOK_VIEW_TAG = re.compile(r'<(?:\w+:)?workbookView\b(?:[^>"]|"[^"]*")*>')
_NAME_ATTRIBUTE = re.compile(r'\sname="([^"]*)"')
_STATE_ATTRIBUTE = re.compile(r'\sstate="[^"]*"')
_VIEW_SHEET_ATTRIBUTES = re.compile(r'\s(?:activeTab|firstSheet)="[^"]*"')
_TAG_NAME = re.compile(r"^<[\w:]+")


class LibreOfficeConverter:
    """LibreOffice로 시트를 PDF로 변환한다.

    Excel과 출력 모양이 같은지 실제 급여대장으로 검증이 필요하다.
    """

    def __init__(
        self,
        soffice_path: Path | None = None,
        timeout_seconds: float = config.LIBREOFFICE_TIMEOUT_SECONDS,
    ) -> None:
        self._soffice_path = soffice_path or find_soffice()
        self._timeout_seconds = timeout_seconds
        # 담당자가 LibreOffice를 열어 두어도 충돌하지 않도록 이 프로그램만 쓰는 설정 폴더를 둔다.
        # 직원마다 새로 만들면 시작이 느려지므로 변환기 하나당 한 번만 만든다.
        self._settings_dir = tempfile.TemporaryDirectory(prefix="payslip-libreoffice-settings-")
        settings_root = Path(self._settings_dir.name)
        self._profile_uri = (settings_root / "profile").as_uri()
        self._environment = _make_font_environment(settings_root)

    def convert(self, workbook_path: Path, sheet_name: str, output_path: Path) -> None:
        """workbook_path의 sheet_name 시트만 output_path에 암호화 전 PDF로 저장한다."""
        if self._soffice_path is None:
            raise ConversionError(
                "LibreOffice를 찾지 못했습니다. LibreOffice를 설치한 뒤 다시 시도해 주세요."
            )
        # 시트만 남긴 급여대장 복사본과 변환된 PDF는 이 임시 폴더를 벗어나지 않고 함께 지워진다.
        with tempfile.TemporaryDirectory(prefix="payslip-libreoffice-") as temp_dir:
            work_dir = Path(temp_dir)
            single_sheet_copy = work_dir / f"{_COPY_STEM}{workbook_path.suffix.lower()}"
            write_single_sheet_workbook(workbook_path, sheet_name, single_sheet_copy)
            self._run_soffice(single_sheet_copy, work_dir)
            produced = work_dir / f"{_COPY_STEM}.pdf"
            if not produced.is_file():
                raise ConversionError("LibreOffice가 PDF 파일을 만들지 않았습니다.")
            shutil.move(produced, output_path)

    def close(self) -> None:
        """이 변환기만 쓰던 LibreOffice 설정 폴더를 지운다."""
        self._settings_dir.cleanup()

    def _run_soffice(self, source: Path, output_dir: Path) -> None:
        command = [
            str(self._soffice_path),
            f"-env:UserInstallation={self._profile_uri}",
            "--headless",
            "--norestore",
            "--nolockcheck",
            "--convert-to",
            "pdf",
            "--outdir",
            str(output_dir),
            str(source),
        ]
        # Windows에서 검은 명령 창이 잠깐 뜨지 않게 한다.
        creation_flags = (
            getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0
        )
        try:
            completed = subprocess.run(
                command,
                capture_output=True,
                timeout=self._timeout_seconds,
                check=False,
                creationflags=creation_flags,
                env=self._environment,
            )
        except subprocess.TimeoutExpired:
            raise ConversionError(
                f"LibreOffice가 {self._timeout_seconds:g}초 안에 끝나지 않았습니다."
            ) from None
        except OSError as error:
            raise ConversionError("LibreOffice를 실행하지 못했습니다.") from error
        if completed.returncode != 0:
            raise ConversionError(
                f"LibreOffice가 오류로 끝났습니다(종료 코드 {completed.returncode})."
            )


def find_soffice() -> Path | None:
    """LibreOffice 실행 파일(soffice)을 찾는다. 없으면 None."""
    for command_name in config.LIBREOFFICE_COMMAND_NAMES:
        found = shutil.which(command_name)
        if found:
            return Path(found)
    for candidate in config.LIBREOFFICE_INSTALL_PATHS:
        path = Path(candidate)
        if path.is_file():
            return path
    return None


def _make_font_environment(settings_root: Path) -> dict[str, str] | None:
    """Mac이면 macOS 글꼴 폴더를 담은 fontconfig 설정을 만들고, 그 설정을 쓰는 환경변수를 돌려준다.

    Mac이 아니거나 이미 FONTCONFIG_FILE이 정해져 있으면 None(지금 환경 그대로)을 돌려준다.
    """
    if sys.platform != "darwin" or "FONTCONFIG_FILE" in os.environ:
        return None
    font_dirs = "".join(
        f"  <dir>{html.escape(folder)}</dir>\n" for folder in config.MACOS_FONT_DIRS
    )
    cache_dir = html.escape(str(settings_root / "fontconfig-cache"))
    fonts_conf = settings_root / "fonts.conf"
    fonts_conf.write_text(
        f'<?xml version="1.0"?>\n<fontconfig>\n{font_dirs}  <cachedir>{cache_dir}</cachedir>\n'
        "</fontconfig>\n",
        encoding="utf-8",
    )
    return {**os.environ, "FONTCONFIG_FILE": str(fonts_conf)}


def write_single_sheet_workbook(workbook_path: Path, sheet_name: str, destination: Path) -> None:
    """sheet_name 시트만 보이고 나머지 시트는 숨긴 급여대장 복사본을 destination에 만든다.

    .xlsx·.xlsm(압축된 XML) 파일만 지원한다. 원본 파일은 바꾸지 않는다.
    """
    try:
        with zipfile.ZipFile(workbook_path) as source:
            workbook_xml = source.read(_WORKBOOK_PART).decode("utf-8")
            with zipfile.ZipFile(destination, "w", zipfile.ZIP_DEFLATED) as copy:
                for item in source.infolist():
                    if item.filename == _WORKBOOK_PART:
                        copy.writestr(item, _show_only_sheet(workbook_xml, sheet_name))
                    else:
                        copy.writestr(item, source.read(item))
    except (zipfile.BadZipFile, KeyError, UnicodeDecodeError) as error:
        destination.unlink(missing_ok=True)
        raise ConversionError(
            "급여대장을 읽지 못했습니다. .xlsx 또는 .xlsm 파일만 변환할 수 있습니다."
        ) from error
    except ConversionError:
        destination.unlink(missing_ok=True)
        raise


def _show_only_sheet(workbook_xml: str, sheet_name: str) -> str:
    """workbook.xml에서 sheet_name만 보이게 하고 그 시트를 처음 열리는 시트로 정한다."""
    tags = list(_SHEET_TAG.finditer(workbook_xml))
    names = [_sheet_name_of(tag.group()) for tag in tags]
    if sheet_name not in names:
        raise ConversionError(f"급여대장에서 '{sheet_name}' 시트를 찾지 못했습니다.")
    target_index = names.index(sheet_name)

    pieces: list[str] = []
    last_end = 0
    for index, tag in enumerate(tags):
        new_tag = _STATE_ATTRIBUTE.sub("", tag.group())
        if index != target_index:
            new_tag = _add_attribute(new_tag, 'state="hidden"')
        pieces += [workbook_xml[last_end : tag.start()], new_tag]
        last_end = tag.end()
    pieces.append(workbook_xml[last_end:])

    # 처음 열리는 시트(activeTab)가 숨긴 시트를 가리키면 안 되므로 대상 시트로 바꾼다.
    return _WORKBOOK_VIEW_TAG.sub(
        lambda view: _add_attribute(
            _VIEW_SHEET_ATTRIBUTES.sub("", view.group()), f'activeTab="{target_index}"'
        ),
        "".join(pieces),
    )


def _sheet_name_of(tag: str) -> str | None:
    match = _NAME_ATTRIBUTE.search(tag)
    return html.unescape(match.group(1)) if match else None


def _add_attribute(tag: str, attribute: str) -> str:
    return _TAG_NAME.sub(lambda name: f"{name.group()} {attribute}", tag, count=1)

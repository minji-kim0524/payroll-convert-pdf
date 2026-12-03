"""버전 테스트: 버전은 한 곳에서 정하고, 화면과 CHANGELOG가 같은 번호를 쓰는지 확인한다."""

import re
import tomllib
from pathlib import Path

import pytest
from tk_helpers import make_hidden_root

from payslip import __version__
from payslip.ui.app import App

ROOT = Path(__file__).resolve().parents[1]
RELEASE_HEADING = re.compile(r"^## (\d+\.\d+\.\d+) — (\d{4}-\d{2}-\d{2})$", re.MULTILINE)


def test_version_is_major_minor_patch():
    assert re.fullmatch(r"\d+\.\d+\.\d+", __version__)


def test_pyproject_reads_version_from_package():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert "version" not in project["project"]
    assert "version" in project["project"]["dynamic"]
    assert project["tool"]["hatch"]["version"]["path"] == "src/payslip/__init__.py"


def test_changelog_latest_release_matches_version():
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    releases = RELEASE_HEADING.findall(changelog)
    assert releases, "CHANGELOG.md에 '## 0.1.0 — 2026-12-03' 형식의 버전 제목이 없습니다."
    assert releases[0][0] == __version__


@pytest.fixture
def root():
    window = make_hidden_root()
    yield window
    window.destroy()


def test_masthead_shows_version(root):
    app = App(root, converter_factory=lambda: None)
    assert app.version_label.cget("text") == f"v{__version__}"

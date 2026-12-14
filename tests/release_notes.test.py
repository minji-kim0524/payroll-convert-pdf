"""scripts/release_notes.py 테스트. 배포 태그 확인과 CHANGELOG에서 릴리스 설명 꺼내기를 확인한다."""

import importlib.util
import sys
from pathlib import Path

import pytest

from payslip import __version__

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "release_notes.py"

CHANGELOG = """# 변경 기록

## 다음 버전

- 아직 배포하지 않은 기능

## 0.2.0 — 2026-12-20

### 기능

- 새 기능

## 0.1.0 — 2026-12-03

처음 배포하는 버전입니다.
"""


@pytest.fixture(scope="module")
def script():
    spec = importlib.util.spec_from_file_location("release_notes", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_check_tag_accepts_v_plus_version(script):
    script.check_tag("v0.2.0", "0.2.0")


@pytest.mark.parametrize("tag", ["0.2.0", "v0.2.1", "v0.2.0-beta", "release-0.2.0"])
def test_check_tag_rejects_other_tags(script, tag):
    with pytest.raises(script.ReleaseError, match="v0.2.0이어야"):
        script.check_tag(tag, "0.2.0")


def test_release_notes_returns_only_that_version(script):
    assert script.release_notes(CHANGELOG, "0.2.0") == "### 기능\n\n- 새 기능\n"


def test_release_notes_last_version_runs_to_end(script):
    assert script.release_notes(CHANGELOG, "0.1.0") == "처음 배포하는 버전입니다.\n"


def test_release_notes_missing_version_asks_to_rename_next_version(script):
    with pytest.raises(script.ReleaseError, match="'다음 버전'을"):
        script.release_notes(CHANGELOG, "0.3.0")


def test_release_notes_does_not_match_version_prefix(script):
    changelog = "## 0.1.10 — 2026-12-20\n\n- 열 번째\n"

    with pytest.raises(script.ReleaseError):
        script.release_notes(changelog, "0.1.1")


def test_release_notes_empty_section_fails(script):
    with pytest.raises(script.ReleaseError, match="비어 있습니다"):
        script.release_notes("## 0.2.0 — 2026-12-20\n\n## 0.1.0 — 2026-12-03\n- 첫\n", "0.2.0")


def test_current_version_has_changelog_entry(script):
    """지금 버전은 이미 배포한 버전이므로 CHANGELOG에 항목이 있어야 한다."""
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")

    assert script.release_notes(changelog, __version__)


def test_main_writes_notes_for_matching_tag(script, tmp_path, monkeypatch):
    changelog = tmp_path / "CHANGELOG.md"
    changelog.write_text(CHANGELOG.replace("0.2.0", __version__), encoding="utf-8")
    output = tmp_path / "notes.md"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "release_notes.py",
            f"v{__version__}",
            "--changelog",
            str(changelog),
            "--output",
            str(output),
        ],
    )

    assert script.main() == 0
    assert "- 새 기능" in output.read_text(encoding="utf-8")


def test_main_wrong_tag_fails_without_writing(script, tmp_path, monkeypatch, capsys):
    output = tmp_path / "notes.md"
    monkeypatch.setattr(sys, "argv", ["release_notes.py", "v99.0.0", "--output", str(output)])

    assert script.main() == 1
    assert not output.exists()
    assert "[오류]" in capsys.readouterr().err


def test_main_without_tag_checks_only_changelog(script, tmp_path, monkeypatch, capsys):
    """미리 점검: 태그 없이 돌리면 지금 버전의 CHANGELOG 항목만 확인해 설명을 쓴다."""
    changelog = tmp_path / "CHANGELOG.md"
    changelog.write_text(CHANGELOG.replace("0.2.0", __version__), encoding="utf-8")
    output = tmp_path / "notes.md"
    monkeypatch.setattr(
        sys,
        "argv",
        ["release_notes.py", "--changelog", str(changelog), "--output", str(output)],
    )

    assert script.main() == 0
    assert "- 새 기능" in output.read_text(encoding="utf-8")
    assert "미리 점검" in capsys.readouterr().out


def test_main_without_tag_fails_when_version_not_in_changelog(
    script, tmp_path, monkeypatch, capsys
):
    """미리 점검에서도 버전을 올렸는데 '다음 버전'에 번호를 안 붙였으면 실패한다."""
    changelog = tmp_path / "CHANGELOG.md"
    changelog.write_text("# 변경 기록\n\n## 다음 버전\n\n- 새 기능\n", encoding="utf-8")
    output = tmp_path / "notes.md"
    monkeypatch.setattr(
        sys,
        "argv",
        ["release_notes.py", "--changelog", str(changelog), "--output", str(output)],
    )

    assert script.main() == 1
    assert not output.exists()
    assert "'다음 버전'을 이 번호와 배포 날짜로" in capsys.readouterr().err

"""scripts/test_report.py 테스트. pytest 결과를 요약 화면용으로 정리하고 건너뛴 수를 확인한다."""

import importlib.util
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "test_report.py"

REPORT_XML = """<?xml version="1.0" encoding="utf-8"?>
<testsuites><testsuite name="pytest" tests="5">
  <testcase classname="tests.period.test" name="test_ok" time="0.001" />
  <testcase classname="tests.period.test" name="test_value[3월]" time="0.001">
    <failure message="assert 3 == 4&#10;  +  where 3 = guess(...)"
      >tests/period.test.py:12: in test_value
    assert guess(name) == 4
E   assert 3 == 4</failure>
  </testcase>
  <testcase classname="tests.app.test" name="test_setup" time="0.001">
    <error message="failed on setup with &quot;RuntimeError: 화면 없음&quot;"
      >RuntimeError: 화면 없음</error>
  </testcase>
  <testcase classname="tests.libreoffice.test" name="test_real" time="0.000">
    <skipped type="pytest.skip" message="LibreOffice가 없습니다">사유</skipped>
  </testcase>
  <testcase classname="tests.roster.test" name="test_ok" time="0.001" />
</testsuite></testsuites>
"""

PASSING_XML = """<?xml version="1.0" encoding="utf-8"?>
<testsuites><testsuite name="pytest" tests="2">
  <testcase classname="tests.period.test" name="test_ok" time="0.001" />
  <testcase classname="tests.libreoffice.test" name="test_real" time="0.000">
    <skipped type="pytest.skip" message="LibreOffice가 없습니다" />
  </testcase>
</testsuite></testsuites>
"""


@pytest.fixture(scope="module")
def script():
    spec = importlib.util.spec_from_file_location("test_report", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "pytest-report.xml"
    path.write_text(text, encoding="utf-8")
    return path


def run(script, monkeypatch, *args: str) -> int:
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    monkeypatch.setattr(sys, "argv", ["test_report.py", *args])
    return script.main()


def test_read_report_counts_and_classifies(script, tmp_path):
    report = script.read_report(write(tmp_path, REPORT_XML))

    assert report.total == 5
    assert [(p.kind, p.test) for p in report.failed] == [
        ("실패", "tests/period.test.py::test_value[3월]"),
        ("오류", "tests/app.test.py::test_setup"),
    ]
    assert [p.test for p in report.skipped] == ["tests/libreoffice.test.py::test_real"]


def test_summary_lists_failures_with_first_line_of_reason(script, tmp_path):
    report = script.read_report(write(tmp_path, REPORT_XML))

    summary = script.format_summary(report, "테스트 (Python 3.11)", max_skipped=1)

    assert summary.startswith("### ❌ 테스트 (Python 3.11)\n")
    assert "전체 5개 · 통과 2개 · 실패 2개 · 건너뜀 1개 (허용 1개)" in summary
    assert "- **실패** `tests/period.test.py::test_value[3월]`\n  - assert 3 == 4\n" in summary
    assert "  + where" not in summary.split("<details>")[0]  # 원인은 첫 줄만
    assert (
        '- **오류** `tests/app.test.py::test_setup`\n  - failed on setup with "RuntimeError'
        in summary
    )
    assert "E   assert 3 == 4" in summary  # 자세한 내용은 접어 둔 곳에
    assert "- `tests/libreoffice.test.py::test_real` — LibreOffice가 없습니다" in summary


def test_summary_all_passed_has_check_and_no_failure_section(script, tmp_path):
    report = script.read_report(write(tmp_path, PASSING_XML))

    summary = script.format_summary(report, "테스트", max_skipped=1)

    assert summary.startswith("### ✅ 테스트\n")
    assert "실패한 테스트" not in summary


def test_summary_too_many_skipped_is_marked_failed(script, tmp_path):
    report = script.read_report(write(tmp_path, PASSING_XML))

    assert script.format_summary(report, "테스트", max_skipped=0).startswith("### ❌")


def test_summary_long_detail_keeps_end_and_cannot_close_code_block(script):
    detail = "첫 줄\n" + "앞" * script.DETAIL_LIMIT + "```\n마지막 줄"
    report = script.JUnitReport(total=1, problems=(script.Problem("실패", "t::x", "", detail),))

    summary = script.format_summary(report, "테스트", max_skipped=0)

    assert "마지막 줄" in summary
    assert "(앞부분 생략)" in summary
    assert summary.count("```") == 2  # 여는 것과 닫는 것만


def test_main_appends_summary_and_fails_on_failures(script, tmp_path, monkeypatch):
    summary = tmp_path / "summary.md"
    summary.write_text("이전 단계 요약\n", encoding="utf-8")

    code = run(
        script,
        monkeypatch,
        str(write(tmp_path, REPORT_XML)),
        "--max-skipped",
        "1",
        "--summary",
        str(summary),
    )

    assert code == 1
    text = summary.read_text(encoding="utf-8")
    assert text.startswith("이전 단계 요약\n### ❌ 테스트\n")


def test_main_uses_github_step_summary(script, tmp_path, monkeypatch):
    summary = tmp_path / "step-summary.md"
    report = write(tmp_path, PASSING_XML)
    monkeypatch.setattr(sys, "argv", ["test_report.py", str(report), "--max-skipped", "1"])
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))

    assert script.main() == 0
    assert summary.read_text(encoding="utf-8").startswith("### ✅ 테스트\n")


def test_summary_long_reason_is_cut(script):
    report = script.JUnitReport(total=1, problems=(script.Problem("실패", "t::x", "가" * 500, ""),))

    summary = script.format_summary(report, "테스트", max_skipped=0)

    assert f"  - {'가' * script.REASON_LIMIT}…\n" in summary


@pytest.mark.parametrize(("max_skipped", "expected"), [(1, 0), (0, 1)])
def test_main_checks_skipped_count_without_summary_file(
    script, tmp_path, monkeypatch, capsys, max_skipped, expected
):
    code = run(
        script, monkeypatch, str(write(tmp_path, PASSING_XML)), "--max-skipped", str(max_skipped)
    )

    assert code == expected
    assert "건너뛴 테스트 1개" in capsys.readouterr().out

"""pytest 결과(JUnit XML)를 GitHub Actions 요약 화면에 정리하고 건너뛴 테스트 수를 확인한다.

CI에서 쓴다.

- 실패·오류가 난 테스트는 이름과 원인 첫 줄을 보여 주고, 자세한 내용은 접어 둔다.
  그래서 로그를 뒤지지 않고 요약 화면에서 무엇이 왜 실패했는지 볼 수 있다.
- 화면·끌어다 놓기·LibreOffice 테스트는 환경이 없으면 건너뛰므로, CI가 통과해도
  실제로는 확인하지 않았을 수 있다. 허용한 수보다 많이 건너뛰면 실패로 끝낸다.

요약은 --summary 파일에 덧붙인다. 없으면 GitHub이 주는 GITHUB_STEP_SUMMARY를 쓰고,
그것도 없으면(내 PC) 화면에만 출력한다.

사용법: python scripts/test_report.py <결과.xml> --max-skipped 1 --title "테스트 (Python 3.11)"
"""

import argparse
import os
import sys
import xml.etree.ElementTree as ElementTree
from dataclasses import dataclass
from pathlib import Path

DETAIL_LIMIT = 4000  # 접어 둔 자세한 내용의 최대 글자 수. 요약 화면은 1MB까지만 받는다.
REASON_LIMIT = 200  # 목록에 보일 원인 한 줄의 최대 글자 수


@dataclass(frozen=True)
class Problem:
    """실패·오류·건너뜀 하나."""

    kind: str  # "실패" | "오류" | "건너뜀"
    test: str  # tests/period.test.py::test_이름 처럼 pytest로 다시 돌릴 수 있는 이름
    message: str
    detail: str


@dataclass(frozen=True)
class JUnitReport:
    total: int
    problems: tuple[Problem, ...]

    def of_kind(self, *kinds: str) -> list[Problem]:
        return [problem for problem in self.problems if problem.kind in kinds]

    @property
    def failed(self) -> list[Problem]:
        return self.of_kind("실패", "오류")

    @property
    def skipped(self) -> list[Problem]:
        return self.of_kind("건너뜀")


_KINDS = {"failure": "실패", "error": "오류", "skipped": "건너뜀"}


def read_report(path: Path) -> JUnitReport:
    """JUnit XML에서 전체 테스트 수와 실패·오류·건너뜀을 읽는다."""
    cases = list(ElementTree.parse(path).iter("testcase"))
    problems = tuple(
        Problem(
            kind=_KINDS[element.tag],
            test=_test_id(case),
            message=element.get("message", ""),
            detail=(element.text or "").strip(),
        )
        for case in cases
        for element in case
        if element.tag in _KINDS
    )
    return JUnitReport(total=len(cases), problems=problems)


def _test_id(case: ElementTree.Element) -> str:
    """classname "tests.period.test" + name → "tests/period.test.py::name"."""
    classname = case.get("classname", "")
    name = case.get("name", "")
    if classname.startswith("tests."):
        return f"{classname.replace('.', '/', 1)}.py::{name}"
    return f"{classname}::{name}" if classname else name


def first_line(text: str) -> str:
    """비어 있지 않은 첫 줄. 길면 REASON_LIMIT 글자에서 자른다."""
    line = next((line.strip() for line in text.splitlines() if line.strip()), "")
    return line if len(line) <= REASON_LIMIT else line[:REASON_LIMIT] + "…"


def format_summary(report: JUnitReport, title: str, max_skipped: int) -> str:
    """요약 화면에 올릴 마크다운."""
    failed = report.failed
    skipped = report.skipped
    passed = report.total - len(failed) - len(skipped)
    verdict = "❌" if failed or len(skipped) > max_skipped else "✅"
    lines = [
        f"### {verdict} {title}",
        "",
        f"전체 {report.total}개 · 통과 {passed}개 · 실패 {len(failed)}개 · "
        f"건너뜀 {len(skipped)}개 (허용 {max_skipped}개)",
    ]
    if failed:
        lines += ["", "#### 실패한 테스트", ""]
        for problem in failed:
            lines.append(f"- **{problem.kind}** `{problem.test}`")
            reason = first_line(problem.message) or first_line(problem.detail)
            if reason:
                lines.append(f"  - {reason}")
        for problem in failed:
            if problem.detail:
                lines += [
                    "",
                    f"<details><summary>{_escape_html(problem.test)}</summary>",
                    "",
                    "```text",
                    _shorten(problem.detail),
                    "```",
                    "",
                    "</details>",
                ]
    if skipped:
        lines += ["", "#### 건너뛴 테스트", ""]
        lines += [f"- `{problem.test}` — {first_line(problem.message)}" for problem in skipped]
    return "\n".join(lines) + "\n"


def _shorten(text: str) -> str:
    if len(text) <= DETAIL_LIMIT:
        return text.replace("```", "'''")
    return text[-DETAIL_LIMIT:].replace("```", "'''") + "\n(앞부분 생략)"


def _escape_html(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("--max-skipped", type=int, default=0)
    parser.add_argument("--title", default="테스트")
    parser.add_argument("--summary", type=Path, default=None)
    args = parser.parse_args()

    report = read_report(args.report)
    for problem in report.problems:
        print(f"{problem.kind}: {problem.test} — {first_line(problem.message)}")
    print(f"건너뛴 테스트 {len(report.skipped)}개 (허용 {args.max_skipped}개)")

    summary_path = args.summary or (
        Path(os.environ["GITHUB_STEP_SUMMARY"]) if os.environ.get("GITHUB_STEP_SUMMARY") else None
    )
    if summary_path is not None:
        with summary_path.open("a", encoding="utf-8") as summary:
            summary.write(format_summary(report, args.title, args.max_skipped))

    return 1 if report.failed or len(report.skipped) > args.max_skipped else 0


if __name__ == "__main__":
    sys.exit(main())

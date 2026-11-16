"""화면에 보여 줄 문구를 만든다. tkinter 없이 테스트할 수 있게 화면 코드와 분리한다.

주민번호·비밀번호는 어떤 문구에도 넣지 않는다.
"""

from payslip.core.pipeline import Preview, Report


def format_preview_summary(preview: Preview) -> str:
    """미리보기 맨 위에 보여 줄 한 줄 요약."""
    match = preview.roster_match
    problem_count = len(match.missing) + len(match.duplicated) + len(match.invalid)
    summary = (
        f"직원 시트 {len(preview.sheets.employee_sheets)}개 · 명부와 일치 {len(match.matched)}명"
    )
    if problem_count:
        summary += f" · 확인 필요 {problem_count}명"
    return summary


def format_problem_lines(preview: Preview) -> list[str]:
    """PDF를 만들 수 없는 직원과 제외한 시트를 담당자가 읽을 문장으로 만든다."""
    match = preview.roster_match
    lines = [f"명부에 없음: {name}" for name in match.missing]
    lines += [f"명부에 같은 이름이 여러 명: {name}" for name in match.duplicated]
    lines += [f"주민번호 형식 확인 필요: {name}" for name in match.invalid]
    if preview.sheets.excluded_sheets:
        lines.append("직원이 아니라서 제외한 시트: " + ", ".join(preview.sheets.excluded_sheets))
    return lines


def format_progress(done: int, total: int, sheet_name: str | None) -> str:
    """진행 화면의 안내 문구."""
    if sheet_name is None:
        return f"{total}명 모두 처리했습니다."
    return f"{done + 1}/{total}  {sheet_name} 급여명세서를 만드는 중…"


def format_report_summary(report: Report) -> str:
    """완료 화면 맨 위의 결과 요약."""
    summary = f"{len(report.succeeded)}명의 급여명세서를 만들었습니다."
    if report.failed:
        summary += f"  {len(report.failed)}명은 만들지 못했습니다."
    return summary

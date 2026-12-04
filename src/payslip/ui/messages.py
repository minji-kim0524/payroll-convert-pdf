"""화면에 보여 줄 문구를 만든다. tkinter 없이 테스트할 수 있게 화면 코드와 분리한다.

주민번호·비밀번호는 어떤 문구에도 넣지 않는다.
"""

from payslip.core.naming import make_employee_label
from payslip.core.pipeline import Preview, Report
from payslip.core.roster import MatchedEmployee


def format_preview_summary(preview: Preview) -> str:
    """미리보기 맨 위에 보여 줄 한 줄 요약."""
    match = preview.roster_match
    problem_count = (
        len(match.missing) + len(match.duplicated) + len(match.invalid) + len(match.shared)
    )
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
    lines += [
        f"명부에 같은 이름이 여러 명인데 시트의 사번으로 구분하지 못함: {name}"
        for name in match.duplicated
    ]
    lines += [
        f"명부의 같은 사람에게 시트가 여러 개 짝지어짐(시트 이름·사번 확인 필요): {name}"
        for name in match.shared
    ]
    phone_needed = [employee for employee in match.matched if employee.needs_phone_suffix]
    if phone_needed:
        lines.append(
            "이름과 생년월일이 같은 직원이 있어 휴대폰번호 뒤 4자리로 구분합니다. "
            "'PDF 만들기'를 누르면 입력합니다: "
            + ", ".join(employee.sheet_name for employee in phone_needed)
        )
    lines += [f"주민번호 형식 확인 필요: {name}" for name in match.invalid]
    if preview.sheets.excluded_sheets:
        lines.append("직원이 아니라서 제외한 시트: " + ", ".join(preview.sheets.excluded_sheets))
    return lines


def format_employee_line(employee: MatchedEmployee) -> str:
    """'만들 직원' 목록의 한 줄. 동명이인은 파일명에 들어갈 이름을 함께 보여 준다."""
    if employee.needs_phone_suffix:
        return f"{employee.sheet_name}  → 휴대폰번호 뒤 4자리 입력 필요"
    if employee.name_suffix:
        label = make_employee_label(employee.name, employee.name_suffix)
        return f"{employee.sheet_name}  → {label}"
    return employee.sheet_name


def format_phone_prompt(employee: MatchedEmployee) -> str:
    """동명이인 휴대폰번호를 물을 때의 안내 문구. 사번이 있으면 함께 보여 준다."""
    who = employee.sheet_name
    if employee.employee_id:
        who += f" (사번 {employee.employee_id})"
    return (
        f"{who} 님은 이름과 생년월일이 같은 직원이 있습니다.\n"
        "구분하려면 휴대폰번호를 입력해 주세요. 파일명에는 뒤 4자리만 붙습니다."
    )


def format_progress(done: int, total: int, sheet_name: str | None) -> str:
    """진행 화면의 안내 문구."""
    if sheet_name is None:
        return f"{total}명 모두 처리했습니다."
    return f"{done + 1}/{total}  {sheet_name} 급여명세서를 만드는 중…"


STOPPING_TEXT = "지금 만드는 직원까지 마치고 멈춥니다…"


def format_report_summary(report: Report) -> str:
    """완료 화면 맨 위의 결과 요약. 멈춰서 만들지 않은 직원은 실패와 따로 센다."""
    not_started = sum(1 for failure in report.failed if failure.stopped)
    failed = len(report.failed) - not_started
    summary = f"{len(report.succeeded)}명의 급여명세서를 만들었습니다."
    if failed:
        summary += f"  {failed}명은 만들지 못했습니다."
    if not_started:
        summary += f"  멈춰서 {not_started}명은 만들지 않았습니다."
    return summary

"""화면에 보여 줄 문구를 만든다. tkinter 없이 테스트할 수 있게 화면 코드와 분리한다.

주민번호·비밀번호는 어떤 문구에도 넣지 않는다.
"""

import math
from collections.abc import Sequence

from payslip import config
from payslip.core.naming import make_employee_label
from payslip.core.pipeline import Preview, Report
from payslip.core.roster import MatchedEmployee

# 이름을 확인하지 못한 직원을 이만큼만 적고 나머지는 '외 N명'으로 줄인다.
UNVERIFIED_NAME_LIMIT = 10


def format_preview_summary(preview: Preview) -> str:
    """미리보기 맨 위에 보여 줄 한 줄 요약."""
    match = preview.roster_match
    problem_count = match.problem_count
    summary = (
        f"직원 시트 {len(preview.sheets.employee_sheets)}개 · 명부와 일치 {len(match.matched)}명"
    )
    if problem_count:
        summary += f" · 확인 필요 {problem_count}명"
    return summary


def format_problem_lines(preview: Preview) -> list[str]:
    """PDF를 만들 수 없는 직원과 제외한 시트, 시트가 없는 직원을 담당자가 읽을 문장으로 만든다."""
    match = preview.roster_match
    lines = [
        f"시트 안의 이름이 다름(다른 직원의 내용일 수 있음): {sheet_name} 시트에 '{name}'"
        for sheet_name, name in match.mismatched
    ]
    lines += [f"명부에 없음: {name}" for name in match.missing]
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
    if match.unverified:
        lines.append(_format_unverified(match.unverified, len(match.matched)))
    if preview.sheets.excluded_sheets:
        lines.append("직원이 아니라서 제외한 시트: " + ", ".join(preview.sheets.excluded_sheets))
    if match.without_sheet:
        lines.append(_format_without_sheet(match.without_sheet))
    return lines


def _format_unverified(sheet_names: Sequence[str], matched_count: int) -> str:
    """시트 안에서 이름을 찾지 못한 직원 안내. 만들기는 하므로 직접 보라고만 알린다."""
    if len(sheet_names) == matched_count:
        who = "모든 직원"
    else:
        who = ", ".join(sheet_names[:UNVERIFIED_NAME_LIMIT])
        if len(sheet_names) > UNVERIFIED_NAME_LIMIT:
            who += f" 외 {len(sheet_names) - UNVERIFIED_NAME_LIMIT}명"
    return (
        "시트 안에서 그 직원의 이름을 찾지 못해 내용이 맞는지 확인하지 못했습니다. "
        f"만들기는 하니 직접 확인해 주세요: {who}"
    )


def _format_without_sheet(employees: Sequence[tuple[str, str | None]]) -> str:
    """명부에는 있는데 시트가 없는 직원 안내.

    퇴사자가 많아도 정작 빠뜨린 직원이 가려지지 않게, 이름을 줄이지 않고 모두 적는다.
    """
    names = [
        f"{name} (사번 {employee_id})" if employee_id else name for name, employee_id in employees
    ]
    return (
        f"명부에는 있지만 급여대장에 시트가 없는 직원 {len(names)}명"
        f"(퇴사자 등이면 그대로 두세요): {', '.join(names)}"
    )


def format_reload_note(problems_before: int, problems_after: int) -> str:
    """'다시 읽기'를 누른 뒤의 안내. 고친 내용이 반영되었는지 직원 수로 알려 준다."""
    text = "급여대장과 명부를 다시 읽었습니다."
    if problems_before != problems_after:
        return (
            f"{text} 확인이 필요한 직원이 "
            f"{problems_before}명에서 {problems_after}명으로 바뀌었습니다."
        )
    if problems_after:
        return (
            f"{text} 확인이 필요한 직원은 그대로 {problems_after}명입니다. "
            "엑셀에서 저장했는지 확인해 주세요."
        )
    return text


def format_period_note(pay_year: int | None, pay_period: int | None, shown_year: int) -> str:
    """귀속연월 옆 안내. 파일명에서 연도·월을 찾지 못했을 때만 보인다. shown_year는 채워 둔 연도."""
    if pay_period is None:
        return "파일명에서 귀속월을 찾지 못했습니다. 연도와 월을 확인해 주세요."
    if pay_year is None:
        return f"파일명에 연도가 없어 {shown_year}년으로 채웠습니다. 맞는지 확인해 주세요."
    return ""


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


def estimate_seconds_left(marks: Sequence[float], total: int) -> float | None:
    """남은 시간(초)을 어림한다. 아직 어림할 수 없거나 다 끝났으면 None.

    marks[0]은 첫 직원을 시작한 때, marks[i]는 i번째 직원을 끝낸 때다. (단조 시계, 초)
    첫 직원에는 Excel·LibreOffice를 띄우는 시간이 섞이므로, 두 명 이상 끝나면 빼고 잰다.
    다만 LibreOffice는 여러 명을 묶어 변환해 묶음의 첫 직원에 시간이 몰린다. 첫 직원이 나머지
    평균보다 묶음 크기만큼 오래 걸렸으면 묶음으로 보고, 첫 직원까지 넣어 평균을 낸다.
    """
    done = len(marks) - 1
    if done < 1 or done >= total:
        return None
    if done == 1:
        per_employee = marks[1] - marks[0]
    else:
        per_employee = (marks[-1] - marks[1]) / (done - 1)
        if marks[1] - marks[0] >= per_employee * config.LIBREOFFICE_BATCH_SIZE:
            per_employee = (marks[-1] - marks[0]) / done
    return max(per_employee, 0.0) * (total - done)


def format_time_left(seconds: float) -> str:
    """진행 화면의 남은 시간 문구. 분 단위로 올려 말한다."""
    if seconds < 60:
        return "1분 안에 끝납니다."
    minutes = math.ceil(seconds / 60)
    if minutes < 60:
        return f"약 {minutes}분 남았습니다."
    hours, minutes = divmod(minutes, 60)
    if minutes == 0:
        return f"약 {hours}시간 남았습니다."
    return f"약 {hours}시간 {minutes}분 남았습니다."


def format_existing_question(existing_count: int) -> str:
    """이미 만들어진 PDF가 있을 때, 새로 만들지 묻는 문구."""
    return (
        f"이미 만들어진 PDF 파일이 {existing_count}개 있습니다.\n"
        "기존 파일도 초기화 후 새로 만드시겠습니까?"
    )


def format_existing_choices(existing_count: int, new_count: int) -> tuple[str, str]:
    """(기존 파일 유지, 새로 만들기)를 고르면 어떻게 되는지 설명하는 문장."""
    if new_count:
        keep = f"이미 있는 {existing_count}명은 건너뛰고, 나머지 {new_count}명만 만듭니다."
    else:
        keep = "고른 직원이 모두 이미 있어 새로 만들지 않습니다."
    replace = (
        f"{existing_count}명의 기존 PDF를 지우고 새 PDF로 바꿉니다. 지운 파일은 되돌릴 수 없습니다."
    )
    return keep, replace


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
    if report.kept_count:
        summary += f"  이미 있던 {report.kept_count}명은 건너뛰었습니다."
    return summary


def format_selected_count(total: int, selected: int, hidden_selected: int = 0) -> str:
    """직원 목록 아래의 고른 수. 이름을 찾는 동안 가려진 직원도 만들므로 함께 알려 준다."""
    text = f"{total}명 중 {selected}명 고름"
    if hidden_selected:
        text += f" (안 보이는 {hidden_selected}명 포함)"
    return text


def format_progress_title(done: int, total: int, window_title: str) -> str:
    """만드는 동안의 창 제목. 작업 표시줄에서 앞부분만 보여도 알 수 있게 수를 먼저 쓴다."""
    return f"{done}/{total} 만드는 중 - {window_title}"


def format_done_title(report: Report | None, window_title: str) -> str:
    """만들기가 끝난 뒤의 창 제목. 오류로 끝내지 못했으면 report에 None을 준다.

    만들지 못한 직원이 있으면 창을 열기 전에도 알 수 있게 '확인 필요'로 쓴다.
    """
    if report is None or (report.failed and not report.stopped):
        state = "확인 필요"
    else:
        state = "멈춤" if report.stopped else "완료"
    return f"{state} - {window_title}"

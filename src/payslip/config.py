"""프로그램 전체에서 쓰는 기본값. 상수는 이 파일에만 모은다."""

# 사용자 폴더(설정·문제 기록) 아래에 만들 이 프로그램의 폴더 이름.
APP_DIRNAME = "payslip"

# 임시 폴더·파일 이름 앞부분. 남은 것을 보면 이 프로그램이 만든 것임을 알 수 있게 한다.
TEMP_PREFIX = "payslip-"

# 출력 PDF 파일명 형식. 생성은 core/naming.py만 담당한다.
# 예: "10월 급여명세서(김민지).pdf"
PDF_FILENAME_TEMPLATE = "{month}월 급여명세서({name}).pdf"

# 결과 PDF를 모아 둘 폴더 이름. 담당자가 고른 위치 아래에 만든다.
# 연도를 넣어 다음 해 같은 달과 폴더가 겹치지 않게 한다. 예: "2026년 10월 급여명세서"
OUTPUT_DIRNAME_TEMPLATE = "{year}년 {month}월 급여명세서"

# 결과 압축 파일 안에 넣을 생성 결과 목록(엑셀)의 이름과 칸 제목.
RESULT_LIST_FILENAME = "생성 결과.xlsx"
RESULT_LIST_HEADERS = ("시트(직원)", "파일 이름", "결과", "이유")

# Windows 파일명에 쓸 수 없는 문자. 파일명을 만들 때 제거한다.
FORBIDDEN_FILENAME_CHARS = '\\/:*?"<>|'

# 직원이 아닌 시트로 보고 미리보기에서 기본으로 제외할 시트 이름.
# 실제 급여대장을 확인한 뒤 조정한다.
EXCLUDED_SHEET_NAMES = frozenset({"요약", "합계", "직원명부"})

# 시트 이름에 이 낱말이 들어가면 급여대장 안의 명부 시트로 보고 기본 선택한다.
ROSTER_SHEET_KEYWORDS = ("명부", "명단")

# 주민번호 명부의 헤더로 인식할 이름. 공백은 무시하고 비교한다.
# 이름 헤더는 직원 시트 안의 성명 칸을 찾아 시트 이름과 맞는지 확인할 때도 쓴다.
ROSTER_NAME_HEADERS = frozenset({"이름", "성명", "직원명", "사원명"})
ROSTER_ID_HEADERS = frozenset({"주민번호", "주민등록번호", "주민번호뒷자리", "주민등록번호뒷자리"})

# 명부와 급여명세서 시트에서 사번 칸으로 인식할 이름. 명부에 없어도 된다.
# 동명이인 시트는 시트 안의 사번으로 명부의 누구인지 찾는다.
EMPLOYEE_ID_HEADERS = frozenset({"사번", "사원번호", "직원번호"})

# 직원 시트에서 사번과 성명을 찾을 때 위에서부터 살펴볼 최대 줄 수.
SHEET_EMPLOYEE_ID_SEARCH_ROWS = 30

# 시트 안의 이름 뒤에 붙어 있으면 떼고 비교할 말. 예: "김민지 님"
NAME_HONORIFICS = ("님", "귀하")

# 동명이인 PDF 파일명에 넣을 이름. suffix는 생년월일(예: 980101) 또는 휴대폰번호 뒤 4자리.
# 예: "10월 급여명세서(김민지_980101).pdf"
DUPLICATE_NAME_TEMPLATE = "{name}_{suffix}"

# 명부에서 헤더 줄을 찾을 때 위에서부터 살펴볼 최대 줄 수 (제목 줄이 있는 경우 대비).
ROSTER_HEADER_SEARCH_ROWS = 10

# PDF 암호화 방식. 생략하면 pypdf가 안전하지 않은 RC4를 쓰므로 반드시 명시한다.
PDF_ENCRYPTION_ALGORITHM = "AES-256"

# LibreOffice 실행 파일(soffice)을 찾을 위치. PATH에 없으면 아래 경로를 차례로 확인한다.
LIBREOFFICE_COMMAND_NAMES = ("soffice", "libreoffice")
LIBREOFFICE_INSTALL_PATHS = (
    "/Applications/LibreOffice.app/Contents/MacOS/soffice",
    "C:/Program Files/LibreOffice/program/soffice.exe",
    "C:/Program Files (x86)/LibreOffice/program/soffice.exe",
)

# Mac에서 LibreOffice가 한글 글꼴을 찾을 폴더. (화면 없이 실행하면 이 폴더들을 스스로 보지 않는다)
MACOS_FONT_DIRS = ("/System/Library/Fonts", "/Library/Fonts", "~/Library/Fonts")

# Mac에서 글꼴 목록 캐시(약 26MB)를 둘 폴더. 실행마다 새로 만들지 않고 계속 다시 쓴다.
# 글꼴 파일 경로만 들어 있고 급여 데이터는 들어가지 않는다.
MACOS_FONT_CACHE_DIR = "~/Library/Caches/payslip/fontconfig"

# 시트 하나를 PDF로 바꿀 때 기다릴 최대 시간(초). 넘으면 그 직원은 실패로 처리한다.
LIBREOFFICE_TIMEOUT_SECONDS = 120

# LibreOffice를 한 번 켜서 이어서 변환할 최대 직원 수. 켜는 시간이 변환보다 길어 묶으면 빨라진다.
# 늘리면 조금 더 빨라지지만, 진행 표시가 멈춰 보이는 시간과 '멈추기'를 기다리는 시간이 길어진다.
LIBREOFFICE_BATCH_SIZE = 8

# LibreOffice 설정 폴더 이름 앞부분. 임시 폴더 안에 이 이름으로 만든다.
LIBREOFFICE_SETTINGS_PREFIX = TEMP_PREFIX + "libreoffice-settings-"
# 지우지 못하고 남은 설정 폴더는 이 시간(초)이 지나면 다음 실행 때 지운다.
# 다른 창에서 지금 만들고 있는 폴더를 지우지 않도록 넉넉히 하루로 둔다.
LIBREOFFICE_LEFTOVER_MAX_AGE_SECONDS = 24 * 60 * 60

# 지난번에 고른 위치를 기억해 둘 설정 파일. 사용자 설정 폴더의 APP_DIRNAME 폴더 아래에 만든다.
# 폴더·파일 경로와 명부 위치만 넣는다. 암호·주민번호·직원 이름·급여 내용은 넣지 않는다.
SETTINGS_FILENAME = "settings.json"

# 문제 해결용 기록(진단 기록). 실행마다 파일 하나를 만들고 최근 것만 남긴다.
# 이름·주민번호·암호·급여·시트 이름·파일 경로·오류 메시지 글자는 넣지 않는다.
# (단계, 개수, 걸린 시간, 오류 종류와 코드 위치만 넣는다)
LOG_SUBDIRNAME = "logs"
LOG_FILENAME_PREFIX = "payslip-"
LOG_FILENAME_SUFFIX = ".log"
LOG_KEEP_COUNT = 10
# 담당자가 '문제 기록 저장…'으로 저장할 때의 기본 이름. 예: "문제 기록 2026-12-09 1432.txt"
LOG_EXPORT_FILENAME_TEMPLATE = "문제 기록 {stamp}.txt"

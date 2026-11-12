"""프로그램 전체에서 쓰는 기본값. 상수는 이 파일에만 모은다."""

# 출력 PDF 파일명 형식. 생성은 core/naming.py만 담당한다.
# 예: "10월 급여명세서(김민지).pdf"
PDF_FILENAME_TEMPLATE = "{month}월 급여명세서({name}).pdf"

# Windows 파일명에 쓸 수 없는 문자. 파일명을 만들 때 제거한다.
FORBIDDEN_FILENAME_CHARS = '\\/:*?"<>|'

# 직원이 아닌 시트로 보고 미리보기에서 기본으로 제외할 시트 이름.
# 실제 급여대장을 확인한 뒤 조정한다.
EXCLUDED_SHEET_NAMES = frozenset({"요약", "합계", "직원명부"})

# PDF 암호화 방식. 생략하면 pypdf가 안전하지 않은 RC4를 쓰므로 반드시 명시한다.
PDF_ENCRYPTION_ALGORITHM = "AES-256"

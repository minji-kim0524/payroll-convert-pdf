---
name: payslip-conventions
description: 급여명세서 PDF 자동화 프로젝트(payroll-convert-pdf)의 네이밍·폴더·코드·보안 규칙. 이 저장소에서 파일·모듈·함수·테스트를 새로 만들거나 고칠 때, 출력 PDF 파일명을 다룰 때, 커밋 메시지를 쓸 때 먼저 읽는다.
---

# 급여명세서 PDF 자동화 – 프로젝트 규칙

엑셀 급여대장의 직원별 탭을 PDF로 변환하고, 주민번호 뒷자리로 암호를 거는 데스크톱 프로그램이다.
아래 규칙은 코드를 쓰기 전에 지킨다. 규칙과 다르게 해야 할 이유가 생기면 먼저 사용자에게 묻는다.

## 1. 폴더 구조

```
src/payslip/
├── core/        # 업무 로직. 화면(ui)·변환기(converters)를 import하지 않는다
├── converters/  # 탭 → PDF 변환. 환경별 구현을 교체 가능하게 둔다
└── ui/          # Tkinter 화면. 로직은 core에 위임한다
tests/
├── roster.test.py   # 테스트 파일은 [대상파일명].test.[확장자]
├── fixtures/        # 가짜 데이터만
scripts/         # 빌드·보조 스크립트
docs/            # 기획·검토 문서
```

- 의존 방향은 `ui → core → converters(인터페이스)` 한 방향만 허용한다.
- 새 기능은 먼저 `core`에 넣을 수 있는지 판단한다. 화면 코드에 계산·판단 로직을 두지 않는다.

## 2. 네이밍 규칙 (Python)

| 대상 | 규칙 | 예 |
| --- | --- | --- |
| 패키지·모듈 파일 | `snake_case`, 짧은 명사 | `workbook.py`, `roster.py`, `excel_com.py` |
| 클래스 | `PascalCase`, 명사 | `PayrollWorkbook`, `RosterEntry`, `ExcelConverter` |
| 변환기 클래스 | `<엔진>Converter` | `ExcelConverter`, `LibreOfficeConverter` |
| 함수·메서드 | `snake_case`, 동사로 시작 | `load_sheet_names()`, `match_employees()`, `encrypt_pdf()` |
| bool 반환 함수·변수 | `is_` / `has_` / `can_` 접두사 | `is_employee_sheet()`, `has_duplicates` |
| 상수 | `UPPER_SNAKE_CASE`, `config.py`에 모은다 | `EXCLUDED_SHEET_NAMES`, `PDF_FILENAME_TEMPLATE` |
| 비공개(모듈 내부) | 앞에 `_` 하나 | `_normalize_name()` |
| 예외 클래스 | `<원인>Error` | `RosterNotFoundError`, `ConversionError` |
| 테스트 파일 | `[대상파일명].test.[확장자]` | `roster.py` → `roster.test.py`, `calculator.ts` → `calculator.test.ts` |

### 도메인 용어 (코드에서는 항상 이 영어 단어를 쓴다)

| 한국어 | 코드 용어 | 비고 |
| --- | --- | --- |
| 급여대장 (엑셀 파일) | `workbook` | |
| 탭 / 시트 | `sheet` | `tab`은 쓰지 않는다 |
| 직원 | `employee` | |
| 주민번호 명부 | `roster` | |
| 비밀번호 | `password` | |
| 귀속월 | `pay_period` | |
| 귀속연도 | `pay_year` | |
| 급여명세서 PDF | `payslip` | |
| 미리보기 결과 | `preview` | |
| 생성 결과(성공/실패 목록) | `report` | |

- 한 개념에 한 단어만 쓴다. (`staff`, `worker`, `member` 혼용 금지 → `employee`)
- 축약어는 쓰지 않는다. (`emp`, `pwd`, `wb` 금지) 단, 널리 쓰이는 `pdf`, `ui`, `id`는 허용.

## 3. 출력 PDF 파일명

- 형식: `{월}월 급여명세서({직원이름}).pdf` → 예: `10월 급여명세서(김민지).pdf`
- 형식 문자열은 `config.PDF_FILENAME_TEMPLATE` 한 곳에서만 정의하고, 생성은 `core/naming.py`만 담당한다.
- 동명이인은 이름 뒤에 구분값을 붙인다. 형식은 `config.DUPLICATE_NAME_TEMPLATE`.
  - 생년월일(주민번호 앞 6자리): `10월 급여명세서(김민지_980101).pdf`
  - 생년월일까지 같으면 담당자가 입력한 휴대폰번호 뒤 4자리: `10월 급여명세서(김민지_1234).pdf`
  - 동명이인 시트가 명부의 누구인지는 시트 안의 사번과 명부의 사번으로 정한다.
- 결과 폴더: `{연도}년 {월}월 급여명세서` → 예: `2026년 10월 급여명세서`. 형식은 `config.OUTPUT_DIRNAME_TEMPLATE`.
- Windows 금지문자 `\ / : * ? " < > |`는 제거한다. 앞뒤 공백도 제거한다.
- 같은 이름의 파일이 이미 있으면 덮어쓰지 않고 실패 목록(`report`)에 올린다. 담당자가 만들기 전 창에서 '새로 만들기'를 고른 직원만, 새 PDF의 암호 확인이 끝난 뒤 기존 파일과 바꾼다.

## 4. 테스트

- 파일명: `[대상파일명].test.[확장자]` 형식으로 `tests/` 폴더에 둔다.
  - 예: `src/payslip/core/roster.py` → `tests/roster.test.py`
  - 예: `calculator.ts` → `calculator.test.ts`
  - `test_roster.py`, `roster_test.py` 형식은 쓰지 않는다.
  - 대상 파일 하나당 테스트 파일 하나. 대상 파일 이름이 바뀌면 테스트 파일 이름도 같이 바꾼다.
- pytest 기본 설정은 이 형식을 찾지 못하므로 `pyproject.toml`에 아래 설정을 반드시 둔다.
  ```toml
  [tool.pytest.ini_options]
  testpaths = ["tests"]
  python_files = ["*.test.py"]
  addopts = "--import-mode=importlib"   # 파일명에 점(.)이 있어도 불러올 수 있게 함
  ```
- 함수명: `test_<대상>_<상황>_<기대결과>` (예: `test_match_employees_duplicate_name_reports_conflict`)
- 변환기(Excel/LibreOffice)는 테스트에서 가짜(mock) 변환기로 바꿔 끼운다. `core` 테스트는 어떤 OS에서도 돌아야 한다.
- 픽스처는 `tests/make_fixtures.py`가 코드로 만든다. 직접 만든 엑셀 파일을 커밋하지 않는다.

## 5. 보안·개인정보 (반드시 지킨다)

- **실제 급여대장·명부·결과 PDF는 절대 커밋하지 않는다.** `.gitignore`에 `*.xlsx`, `*.xls`, `*.pdf`, `output/`을 둔다. (`tests/fixtures/`는 생성 스크립트로만 만든다)
- 가짜 데이터의 주민번호는 실제 형식과 다른 값을 쓴다. (예: `0000001`부터 순번)
- **주민번호·비밀번호는 로그, 예외 메시지, 화면에 출력하지 않는다.** 표시가 필요하면 `*******`로 가린다.
- PDF 암호화는 `pypdf`의 `algorithm="AES-256"`를 명시한다. 생략하면 RC4가 쓰이므로 기본값에 맡기지 않는다.
- 네트워크로 데이터를 보내는 코드(HTTP 요청, 외부 API, 원격 로그)를 넣지 않는다.
- 변환 중 만든 암호화 전 임시 PDF는 작업이 끝나거나 실패하면 반드시 지운다.

## 6. 코드 스타일

- Python 3.11 이상, 타입 힌트를 모든 공개 함수에 단다.
- 포매터·린터는 `ruff`(format + check)를 쓴다.
- 경로는 문자열 대신 `pathlib.Path`를 쓴다. (한글 파일명·Windows 경로 대응)
- 주석과 docstring은 한국어로 쓴다. 코드 식별자는 영어로 쓴다.
- 사용자에게 보이는 문구(화면, 오류 안내)는 한국어로, 담당자가 이해할 수 있는 말로 쓴다.
  - 나쁜 예: `KeyError: '박○○'` / 좋은 예: `박○○ 님의 비밀번호 정보를 명부에서 찾지 못했습니다.`

## 7. Git

- 브랜치: `feature/<내용>`, `fix/<내용>` (영어 kebab-case, 예: `feature/roster-matching`)
- 커밋 메시지: `<header>. <한국어 요약>` (header 뒤에 마침표와 공백 한 칸)
  - 예: `feat. 주민번호 명부와 시트 이름 매칭 추가`

| header | 쓰는 경우 |
| --- | --- |
| `init.` | 초기 설정 |
| `feat.` | 기능 추가, 변경 |
| `remove.` | 파일이나 코드 삭제 |
| `fix.` | 버그, 오류 수정 |
| `docs.` | README.md, json 파일 등 수정, 라이브러리 설치 (문서 관련, 코드 수정 없음) |
| `style.` | CSS 등 사용자 UI 디자인 변경 (제품 코드 수정 발생, 코드 형식, 정렬, 주석 등의 변경) |
| `refactor.` | 코드 리팩토링 |
| `test.` | 테스트 코드 추가, 삭제, 변경 등 (코드 수정 없음, 테스트 코드에 관련된 모든 변경에 해당) |
| `chore.` | 패키지 매니저 설정, 기타 |

- 라이브러리 설치(`pyproject.toml`에 의존성 추가 포함)는 `docs.`로 쓴다. `chore.`는 그 밖의 패키지 매니저·도구 설정에 쓴다.
- 한 커밋에는 한 종류의 변경만 담는다. 기능 추가와 테스트 추가가 섞이면 커밋을 나눈다.

### 버전

- 버전은 `src/payslip/__init__.py`의 `__version__` 한 곳에서만 정한다. (`pyproject.toml`은 이 값을 읽는다)
- 번호는 `주.부.수`: 급여대장·명부 형식이나 결과 파일 이름이 바뀌면 주, 기능이 생기면 부, 고치기만 하면 수를 올린다.
- 담당자가 느낄 변경은 `CHANGELOG.md`의 "다음 버전"에 담당자의 말로 적는다. 배포할 때 그 항목에 `## 0.2.0 — 2026-12-31` 형식으로 번호와 날짜를 붙이고 `__version__`도 같은 번호로 바꾼다. (`tests/version.test.py`가 둘이 같은지 확인한다)
- 배포한 커밋에는 `v0.1.0` 형식의 태그를 붙인다.

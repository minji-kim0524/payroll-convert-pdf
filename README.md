# payroll-convert-pdf

엑셀 급여대장의 **직원별 시트를 각각 PDF 급여명세서로 만들고, 주민등록번호 뒷자리 7자리로 암호를 거는** 데스크톱 프로그램입니다.

- 급여대장을 고르면 시트 이름을 읽어 주민번호 명부와 맞춰 봅니다.
- 만들기 전에 미리보기 화면에서 명부와 맞지 않는 직원을 먼저 보여 줍니다.
- PDF는 AES-256으로 암호화합니다.
- 데이터를 인터넷으로 보내지 않습니다. 모든 작업은 이 PC 안에서만 합니다.

## 동작 환경

| 구분 | 필요한 것 |
| --- | --- |
| 공통 | Python 3.11 이상 |
| Windows (추천) | Microsoft Excel 데스크톱 앱 — 지금 급여대장의 인쇄 모양 그대로 PDF를 만듭니다 |
| Mac 또는 Excel이 없는 Windows | [LibreOffice](https://www.libreoffice.org/) — 무료. 출력 모양이 Excel과 조금 다를 수 있습니다 |

### PDF 변환 프로그램 고르는 규칙

프로그램이 실행 환경을 보고 자동으로 고릅니다.

1. **Windows이고 Excel이 설치되어 있으면** → Excel
2. **Excel이 없고 LibreOffice가 설치되어 있으면** → LibreOffice
3. **Mac** → LibreOffice
4. 둘 다 없으면 → 직원마다 "설치되어 있는지 확인해 주세요"라는 안내와 함께 실패로 표시됩니다.

LibreOffice는 기본 설치 위치(`/Applications/LibreOffice.app`, `C:\Program Files\LibreOffice`)나 `PATH`에 있으면 찾습니다.
Mac에서는 Homebrew로도 설치할 수 있습니다.

```bash
brew install --cask libreoffice
```

## 설치

프로젝트 폴더에서 가상환경을 만들고 패키지를 설치합니다.

```bash
python3 -m venv .venv
```

```bash
source .venv/bin/activate
```

Windows(PowerShell)에서는 `.venv\Scripts\Activate.ps1`을 실행합니다.

```bash
pip install -e ".[dev]"
```

Windows에서는 Excel 조작에 필요한 `pywin32`가 함께 설치됩니다.
파일 끌어다 놓기에 쓰는 `tkinterdnd2`도 함께 설치됩니다. 불러오지 못하는 PC에서는 "찾아보기" 버튼만 쓸 수 있습니다.

## 실행

```bash
python -m payslip
```

> `No module named payslip`이 나오면 가상환경이 켜지지 않은 것입니다. `source .venv/bin/activate`를 먼저 실행하거나 `.venv/bin/python -m payslip`으로 실행하세요.

## Windows 실행 파일 만들기

담당자 PC에 Python 없이 쓰려면, 개발용 Windows PC에서 실행 파일(`.exe`) 하나로 묶습니다.

```powershell
scripts\build_exe.bat
```

- 패키지 설치 → 테스트 → PyInstaller 빌드를 차례로 하고, 테스트가 실패하면 만들지 않습니다.
- 결과: `dist\PayslipPDF.exe` 한 파일. 이 파일만 담당자 PC에 복사하면 됩니다.
- 담당자 PC에는 Excel(또는 LibreOffice)이 따로 설치되어 있어야 합니다.
- 서명하지 않은 실행 파일이라 처음 실행할 때 "Windows의 PC 보호" 창이 뜰 수 있습니다. "추가 정보" → "실행"을 누릅니다.
- 실행 파일 하나로 묶은 프로그램은 켤 때 임시 폴더에 풀리느라 몇 초 걸립니다.

## 사용 방법

1. **파일 선택** — 급여대장(`.xlsx`, `.xlsm`)을 고르고, 주민번호 명부 위치를 고릅니다.
   - 파일은 "찾아보기" 버튼으로 고르거나, 탐색기·Finder에서 각 칸으로 끌어다 놓습니다.
   - 명부 칸에 파일을 놓으면 "별도 엑셀 파일"로 바뀝니다.
   - 급여대장 안의 시트: 이름에 "명부"나 "명단"이 들어간 시트를 자동으로 골라 둡니다.
   - 별도 엑셀 파일: 그 파일의 첫 번째 시트를 읽습니다.
2. **미리보기** — 명부와 일치한 직원, 확인이 필요한 직원을 확인합니다.
   - 만들 직원을 골라 뺄 수 있습니다.
   - 귀속월은 파일명(예: `2026년 10월 급여대장.xlsx`)에서 찾아 채워 두며, 직접 고칠 수 있습니다.
   - 저장 위치는 기본으로 급여대장 옆의 `10월 급여명세서` 폴더이며, 바꿀 수 있습니다.
3. **생성** — 진행 상황을 보여 줍니다. 한 명이 실패해도 나머지는 계속 만듭니다.
4. **완료** — 만든 수와 만들지 못한 직원·이유를 보여 주고, 결과 폴더를 열 수 있습니다.

### 결과 파일

- 파일명: `{귀속월}월 급여명세서({직원 이름}).pdf` — 예: `10월 급여명세서(김민지).pdf`
- 암호: 그 직원의 주민등록번호 뒷자리 7자리
- 같은 이름의 파일이 이미 있으면 덮어쓰지 않고 실패 목록에 올립니다.

### 급여대장·명부 형식

- **직원 시트 이름 = 직원 이름**이어야 명부와 맞춰집니다. (이름 안의 공백은 무시합니다)
- `요약`, `합계`, `직원명부` 시트와 명부로 고른 시트는 직원 시트에서 뺍니다.
- 명부는 위쪽 10줄 안에 아래 이름의 헤더가 있어야 합니다. (헤더 위의 제목 줄은 괜찮습니다)

  | 열 | 헤더로 인식하는 이름 |
  | --- | --- |
  | 이름 | 이름, 성명, 직원명, 사원명 |
  | 주민번호 | 주민번호, 주민등록번호, 주민번호뒷자리, 주민등록번호뒷자리 |

- 주민번호는 `000000-0000000`, 하이픈 없는 13자리, 뒷자리 7자리만 적은 형식을 모두 받습니다.
- 명부에 같은 이름이 둘 이상이면 누구의 주민번호인지 알 수 없어 만들지 않고 "확인 필요"로 표시합니다.

## 보안·개인정보 주의

- **실제 급여대장·명부·결과 PDF는 저장소에 올리지 마세요.** `.gitignore`가 `*.xlsx`, `*.xlsm`, `*.xls`, `*.pdf`, `output/`을 막고 있습니다.
- 주민번호·암호는 화면, 오류 문구, 로그 어디에도 나오지 않습니다.
- 변환 중에 생기는 암호화 전 PDF와 급여대장 복사본은 임시 폴더에만 두고, 작업이 끝나거나 실패하면 바로 지웁니다.
- 결과 PDF의 암호는 주민번호 뒷자리이므로, 직원 외의 사람에게 전달되지 않도록 주의하세요.

## 개발

### 테스트

```bash
pytest
```

- 테스트 파일은 `tests/[대상파일명].test.py` 형식입니다.
- 테스트에 쓰는 급여대장·명부는 `tests/make_fixtures.py`가 가짜 데이터로 만듭니다. 가짜 주민번호는 뒷자리 `0000001`부터 순번입니다.
- Excel 변환기는 가짜 Excel로 테스트합니다. 실제 LibreOffice 변환 테스트는 LibreOffice가 설치된 PC에서만 돌고, 없으면 건너뜁니다.

열어 볼 샘플 파일이 필요하면 아래 명령으로 `tests/fixtures/`에 만듭니다. (커밋되지 않습니다)

```bash
python tests/make_fixtures.py
```

### 코드 검사

```bash
ruff check src tests
```

```bash
ruff format src tests
```

### 폴더 구조

```
src/payslip/
├── core/        # 업무 로직: 시트 분류, 명부 매칭, 귀속월, 파일명, 암호화, 전체 흐름
├── converters/  # 시트 → PDF 변환: Excel(Windows), LibreOffice
└── ui/          # Tkinter 화면: 파일 선택 → 미리보기 → 진행 → 완료
tests/           # pytest 테스트와 가짜 데이터 생성기
scripts/         # Windows 실행 파일 빌드 스크립트
docs/            # 기획·검토 문서
```

코드 규칙(네이밍, 테스트, 보안, 커밋 메시지)은 [.claude/skills/payslip-conventions/SKILL.md](.claude/skills/payslip-conventions/SKILL.md)에 있습니다.

## 알려진 한계

- Windows에서 Excel로 변환하는 부분은 아직 실제 Windows PC에서 확인하지 않았습니다. 확인 순서는 [Windows 확인 체크리스트](docs/Windows-확인-체크리스트.md)에 있습니다.
- LibreOffice로 만든 PDF는 Excel과 모양이 다를 수 있어, 실제 급여대장으로 비교가 필요합니다.
- 파일 끌어다 놓기는 테스트에서 놓였을 때의 처리만 확인했고, 실제 마우스로 끌어 놓는 동작은 Windows·Mac에서 직접 확인이 필요합니다.
- 암호가 걸린 급여대장·명부는 열 수 없습니다.
- 실행 파일 빌드 스크립트는 Mac에서 같은 옵션으로만 시험했습니다. Windows에서 만든 `.exe`는 아직 확인하지 않았습니다.

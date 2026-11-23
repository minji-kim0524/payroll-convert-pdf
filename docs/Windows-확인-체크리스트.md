# Windows 확인 체크리스트

Mac에서는 확인할 수 없었던 부분을 Windows PC에서 확인하는 순서입니다. 위에서부터 차례로 진행하고, 결과를 맨 아래 표에 적습니다.

| 확인할 것 | 왜 Windows에서 확인해야 하나 |
| --- | --- |
| Excel 감지 | 레지스트리(`HKEY_CLASSES_ROOT\Excel.Application`)로 Excel이 있는지 판단합니다. Mac에는 없습니다. |
| Excel 변환 | pywin32로 Excel을 조작하는 부분은 지금까지 가짜 Excel로만 테스트했습니다. |
| Excel이 없을 때 LibreOffice 변환 | Windows용 LibreOffice 경로와 명령 창 숨김을 확인하지 않았습니다. |
| 끌어다 놓기 | 탐색기에서 끌어 놓는 동작과 Windows 경로(`C:\...`) 처리를 확인하지 않았습니다. |
| 실행 파일(.exe) | 빌드 스크립트를 Mac에서 같은 옵션으로만 시험했습니다. |

> GitHub Actions(Windows 자동 테스트)가 2단계 자동 테스트, 3단계의 "Excel 없음" 두 경우, 7단계의 LibreOffice 변환 테스트, 8단계 빌드와 실행 파일 켜짐을 push할 때마다 확인합니다. 최근 실행이 통과했다면 이 PC에서는 **Excel이 필요한 단계(3·4·6)와 직접 손으로 하는 단계(5, 8의 다른 PC 실행·백신)** 를 중심으로 보면 됩니다.

## 0. 지켜야 할 것

- **1~5단계는 가짜 데이터로만 진행합니다.** 실제 급여대장은 6단계(모양 비교)에서만 씁니다.
- 실제 급여대장·명부·결과 PDF는 저장소 폴더 밖에 두고, 커밋하지 않습니다.
- 결과를 기록할 때 주민번호·암호를 적지 않습니다. 필요하면 `*******`로 가립니다.

## 1. 준비

**필요한 것**

- [ ] Windows 10 또는 11
- [ ] Python 3.11 이상 — [python.org](https://www.python.org/downloads/windows/) 설치 시 **"Add python.exe to PATH"** 체크
- [ ] Microsoft Excel 데스크톱 앱 (Microsoft 365 또는 2016 이상)
- [ ] (3단계용) LibreOffice — Excel이 없는 경우를 확인할 때만

**설치** (PowerShell, 프로젝트 폴더에서)

```powershell
py -m venv .venv
```

```powershell
.venv\Scripts\Activate.ps1
```

> "스크립트를 실행할 수 없습니다"가 나오면 먼저 `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`를 실행합니다.

```powershell
pip install -e ".[dev]"
```

- [ ] 설치 중 오류 없음
- [ ] `pywin32`, `tkinterdnd2`, `msoffcrypto-tool`이 설치됨 — `pip show pywin32 tkinterdnd2 msoffcrypto-tool`로 확인

**가짜 데이터 만들기**

```powershell
python tests\make_fixtures.py
```

- [ ] `tests\fixtures\`에 `2026년 10월 급여대장.xlsx`, `직원명부.xlsx`가 생김
  - 직원 시트: 김철수, 이영희, 박민수 / 그 밖의 시트: 요약, 직원명부
  - 가짜 주민번호 뒷자리: 김철수 `0000001`, 이영희 `0000002`, 박민수 `0000003`

## 2. 자동 테스트

```powershell
pytest
```

- [ ] 모두 통과 (Mac 기준 170개)
- [ ] LibreOffice가 없으면 실제 LibreOffice 테스트 1개는 건너뜀 — 정상입니다

## 3. Excel 감지

```powershell
python -c "from payslip.converters import get_converter; print(type(get_converter()).__name__)"
```

| 이 PC의 상태 | 나와야 하는 결과 | 확인 |
| --- | --- | --- |
| Excel 있음 | `ExcelConverter` | [ ] |
| Excel 없음, LibreOffice 있음 | `LibreOfficeConverter` | [ ] |
| 둘 다 없음 | `ExcelConverter` (생성할 때 직원마다 "Excel 또는 LibreOffice가 설치되어 있는지 확인해 주세요."로 실패) | [ ] |

Excel이 없는 경우는 Excel이 없는 PC나 가상 머신에서 확인합니다. Excel을 지울 필요는 없습니다.

## 4. Excel로 PDF 만들기

```powershell
python -m payslip
```

**파일 선택 화면**

- [ ] 창 제목이 "급여명세서 PDF 만들기"이고 한글이 깨지지 않음
- [ ] "찾아보기…"로 `tests\fixtures\2026년 10월 급여대장.xlsx`를 고를 수 있음
- [ ] 명부 시트로 "직원명부"가 자동으로 골라짐

**미리보기 → 생성 → 완료**

- [ ] 일치한 직원 3명(김철수, 이영희, 박민수)이 보임
- [ ] 귀속월이 `10`으로 채워짐
- [ ] 저장 위치가 `tests\fixtures\10월 급여명세서`
- [ ] 생성 중 진행 막대가 움직이고, 창이 멈추지(응답 없음) 않음
- [ ] 생성 중 Excel 창이 화면에 나타나지 않음
- [ ] 완료 화면에 "3명의 급여명세서를 만들었습니다."가 보이고, "결과 폴더 열기"로 탐색기가 열림

**결과 PDF**

- [ ] 파일 3개: `10월 급여명세서(김철수).pdf` 등
- [ ] PDF를 열면 암호를 묻고, 틀린 암호(예: `1234567`)로는 열리지 않음
- [ ] 그 직원의 뒷자리 7자리로 열림 (김철수 `0000001`)
- [ ] 그 직원의 시트 하나만 들어 있음 (다른 직원·요약·직원명부 시트 없음)

**Excel 정리**

- [ ] 작업 관리자(Ctrl+Shift+Esc) → 세부 정보에 `EXCEL.EXE`가 남아 있지 않음 (완료 후 몇 초 안에 사라짐)
- [ ] 원본 급여대장의 수정한 날짜가 바뀌지 않음
- [ ] `%TEMP%` 폴더(탐색기 주소창에 입력)에 `payslip-`로 시작하는 폴더나 암호화 전 PDF가 남아 있지 않음

**담당자가 Excel을 쓰는 중일 때**

- [ ] 다른 엑셀 파일을 열어 둔 채 생성해도 그 파일이 닫히거나 바뀌지 않음
- [ ] 급여대장을 Excel로 열어 둔 채 생성해도 PDF가 만들어짐
- [ ] 생성 후에도 담당자가 열어 둔 Excel이 정상 동작함

**동명이인** (가짜 데이터: `tests\make_fixtures.py`의 함수로 사번이 든 급여대장·명부를 만들어 씀)

- [ ] 미리보기 목록에 `김민지(2)  → 김민지_980101`처럼 파일명에 들어갈 이름이 보임
- [ ] 생년월일이 같은 직원은 "PDF 만들기"를 누르면 휴대폰번호 입력 창이 뜨고, 한글 안내가 깨지지 않음
- [ ] 입력 창에서 취소하면 생성이 시작되지 않음
- [ ] 결과 파일이 `10월 급여명세서(김민지_980101).pdf`, `10월 급여명세서(김민지_1234).pdf`처럼 만들어지고, 각자의 뒷자리로 열림

**암호가 걸린 급여대장** (가짜 급여대장을 Excel → 파일 → 정보 → 통합 문서 보호 → "암호 설정"으로 잠가서 씀)

- [ ] 파일을 고르면 암호 입력 창이 뜨고, 입력한 글자가 `*`로 보임
- [ ] 틀린 암호를 넣으면 "암호가 맞지 않습니다"가 뜨고 다시 물음 / 취소하면 파일이 골라지지 않음
- [ ] 맞는 암호로 미리보기 → 생성까지 되고, 결과 PDF는 직원 뒷자리 7자리로 열림
- [ ] 생성 중 Excel 창이나 "암호" 입력 창이 Excel에서 따로 뜨지 않음
- [ ] 끝난 뒤 `%TEMP%`에 `payslip-`로 시작하는 폴더(암호를 푼 사본)가 남아 있지 않음

**오류 상황**

- [ ] 이미 결과 PDF가 있는 폴더에 다시 만들면, 덮어쓰지 않고 "만들지 못한 직원" 목록에 "같은 이름의 파일이 이미 있습니다"로 나옴
- [ ] 실패 사유에 주민번호나 암호가 보이지 않음

## 5. 끌어다 놓기

파일 선택 화면에서 탐색기의 파일을 각 칸으로 끌어다 놓습니다.

- [ ] 두 칸에 "파일을 여기에 끌어다 놓거나 '찾아보기'를 누르세요."가 보임 (안 보이면 tkdnd를 못 불러온 것)
- [ ] 파일을 칸 위로 끌고 오면 제목 끝에 "— 여기에 놓으세요"가 붙고, 칸을 벗어나면 사라짐
- [ ] 급여대장 칸에 놓으면 파일 이름이 보이고 명부 시트가 자동으로 골라짐
- [ ] 명부 칸에 `직원명부.xlsx`를 놓으면 "별도 엑셀 파일"로 바뀌고 파일 이름이 보임
- [ ] 칸 안의 글자·버튼 위에 놓아도 똑같이 동작함
- [ ] **공백과 한글이 든 경로**: `C:\급여 자료\2026년 10월 급여대장.xlsx`처럼 복사해 두고 놓아도 동작함
- [ ] **바탕화면·OneDrive 폴더**의 파일을 놓아도 동작함
- [ ] 여러 파일을 한꺼번에 놓으면 그중 첫 엑셀 파일이 골라짐
- [ ] `.txt`나 `.xls` 파일을 놓으면 "엑셀 파일이 아닙니다" 안내가 뜨고, 안내를 닫은 뒤 탐색기가 멈추지 않음
- [ ] 놓은 뒤 "다음 ›"으로 미리보기까지 넘어감

## 6. 실제 급여대장으로 모양 비교

실제 급여대장으로 PDF 모양을 확인합니다. **결과 PDF는 확인 후 지웁니다.**

- [ ] 급여대장을 저장소 폴더 밖(예: `문서\급여명세서 확인`)에 복사해서 씀
- [ ] Excel로 만든 PDF가 Excel에서 직접 "PDF로 내보내기"한 결과와 같음 (용지 크기, 여백, 한 장에 들어가는지, 글꼴, 테두리)
- [ ] 인쇄 영역이 정해진 시트는 그 영역만 나옴
- [ ] 직원이 아닌 시트(요약·합계 등)가 자동으로 빠지는지, 빠져야 하는데 남는 시트 이름이 있는지 확인 → 있으면 `src/payslip/config.py`의 `EXCLUDED_SHEET_NAMES`에 추가
- [ ] 명부의 헤더 이름이 인식되는지 확인 → 안 되면 `ROSTER_NAME_HEADERS`, `ROSTER_ID_HEADERS`에 추가
- [ ] 동명이인이 있으면: 시트 안의 사번 위치와 제목이 인식되는지 확인 → 안 되면 `EMPLOYEE_ID_HEADERS`, `SHEET_EMPLOYEE_ID_SEARCH_ROWS` 조정
- [ ] (LibreOffice가 있으면) 같은 시트를 LibreOffice로 만든 결과와 비교:

```powershell
python -c "from pathlib import Path; from payslip.converters.libreoffice import LibreOfficeConverter as C; c = C(); c.convert(Path(r'급여대장 경로'), '시트 이름', Path(r'결과.pdf')); c.close()"
```

  이 PDF는 암호가 걸리지 않으므로 비교한 뒤 바로 지웁니다.

## 7. Excel 없이 LibreOffice로 만들기 (선택)

Excel이 없는 PC에 LibreOffice를 설치하고 4단계를 다시 합니다.

- [ ] 3단계 결과가 `LibreOfficeConverter`
- [ ] 생성 중 검은 명령 창이 잠깐씩 뜨지 않음
- [ ] 결과 PDF에 한글이 제대로 보임
- [ ] 한 명에 걸리는 시간 (Mac 기준 약 1.5초): ____초

## 8. 실행 파일(.exe) 만들기

```powershell
scripts\build_exe.bat
```

- [ ] [1/3]~[3/3]이 오류 없이 끝나고 "완료: ...\dist\PayslipPDF.exe"가 나옴
- [ ] 탐색기에서 `scripts\build_exe.bat`을 더블클릭해도 같게 동작하고, 끝난 뒤 창이 바로 닫히지 않음
- [ ] 안내 문구의 한글이 깨지지 않음

`dist\PayslipPDF.exe`를 **Python이 없는 다른 폴더나 PC**에 복사해서 실행합니다.

- [ ] 더블클릭하면 검은 명령 창 없이 프로그램 창만 뜸
- [ ] "Windows의 PC 보호" 창이 뜨면 "추가 정보" → "실행"으로 켜짐 (백신이 막으면 그 이름을 메모)
- [ ] 켜지는 데 걸리는 시간: ____초
- [ ] 4단계(Excel로 PDF 만들기)와 5단계(끌어다 놓기)를 실행 파일로 다시 해도 같게 동작함
- [ ] 프로그램을 닫은 뒤 `%TEMP%`에 `_MEI`로 시작하는 폴더가 남지 않음

## 결과 기록

| 단계 | 결과 (통과 / 실패 / 건너뜀) | 메모 (실패한 항목, 오류 문구, 화면 캡처 위치) |
| --- | --- | --- |
| 1. 준비 | | |
| 2. 자동 테스트 | | |
| 3. Excel 감지 | | |
| 4. Excel로 PDF 만들기 | | |
| 5. 끌어다 놓기 | | |
| 6. 실제 급여대장 비교 | | |
| 7. LibreOffice (선택) | | |
| 8. 실행 파일(.exe) | | |

- 확인한 날짜:
- Windows 버전:
- Excel 버전 (Excel → 파일 → 계정 → Excel 정보):
- Python 버전 (`python --version`):

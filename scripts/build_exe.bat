@echo off
rem 급여명세서 PDF 프로그램을 Windows 실행 파일(dist\PayslipPDF.exe) 하나로 만든다.
rem 사용법: 프로젝트 폴더에서 scripts\build_exe.bat 을 실행한다. (탐색기에서 더블클릭해도 된다)
rem 미리 필요한 것: Python 3.11 이상, 프로젝트 폴더의 가상환경(.venv)
rem 끝나면 창이 닫히지 않게 멈춘다. 자동 빌드(CI 환경 변수가 있을 때)에서는 멈추지 않는다.
chcp 65001 >nul
setlocal

rem 어디서 실행해도 프로젝트 폴더(이 파일의 상위 폴더)에서 작업한다.
cd /d "%~dp0.."
set "PYTHON=.venv\Scripts\python.exe"

if not exist "%PYTHON%" (
    echo [오류] 가상환경을 찾지 못했습니다. 프로젝트 폴더에서 먼저 아래 명령을 실행해 주세요.
    echo        py -m venv .venv
    goto :fail
)

echo [1/4] 필요한 패키지를 설치합니다...
"%PYTHON%" -m pip install --quiet -e ".[dev,build]"
if errorlevel 1 goto :fail

echo [2/4] 테스트를 실행합니다...
"%PYTHON%" -m pytest -q
if errorlevel 1 (
    echo [오류] 테스트가 실패해서 실행 파일을 만들지 않았습니다.
    goto :fail
)

echo [3/4] 아이콘과 버전 정보를 만듭니다...
rem 버전은 src\payslip\__init__.py의 __version__에서 읽는다. 만든 파일은 build 폴더에 둔다.
"%PYTHON%" scripts\make_build_assets.py build
if errorlevel 1 goto :fail

echo [4/4] 실행 파일을 만듭니다... (몇 분 걸릴 수 있습니다)
rem --onefile  : 실행 파일 하나로 묶는다
rem --windowed : 검은 명령 창 없이 프로그램 창만 띄운다
rem --specpath : 빌드 설정 파일(.spec)을 build 폴더에 둔다
rem --icon / --version-file : 탐색기에 보이는 아이콘과 파일 속성(버전). 경로는 전체 경로로 준다
rem 끌어다 놓기에 필요한 tkdnd 파일은 tkinterdnd2에 들어 있는 PyInstaller hook이 함께 묶는다.
"%PYTHON%" -m PyInstaller --noconfirm --clean --onefile --windowed ^
    --name PayslipPDF ^
    --icon "%CD%\build\PayslipPDF.ico" ^
    --version-file "%CD%\build\version_info.txt" ^
    --paths "%CD%\src" ^
    --distpath dist --workpath build --specpath build ^
    src\payslip\__main__.py
if errorlevel 1 goto :fail

echo.
echo 완료: %CD%\dist\PayslipPDF.exe
echo 이 파일 하나만 담당자 PC에 복사하면 됩니다. (Excel 또는 LibreOffice는 그 PC에 따로 설치되어 있어야 합니다)
endlocal
if not defined CI pause
exit /b 0

:fail
echo.
echo 실행 파일을 만들지 못했습니다. 위의 메시지를 확인해 주세요.
endlocal
if not defined CI pause
exit /b 1

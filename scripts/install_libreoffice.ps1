# GitHub Actions(Windows)에서만 쓰는 LibreOffice 설치 스크립트. 프로그램에는 들어가지 않는다.
#
# choco로 설치하면 미러에서 MSI를 받다가 10분 넘게 멈추는 일이 있었다.
# 그래서 MSI를 직접 받는다.
# - 너무 느리면(60초 동안 초당 100KB 미만) 끊고 다시 받는다. 다시 받을 때마다 다른 미러로 연결된다.
# - 받은 MSI는 공식 SHA-256과 비교한다.
# - MSI를 담는 폴더는 워크플로가 actions/cache로 남겨 두므로, 다음 실행부터는 내려받지 않는다.
param(
    [Parameter(Mandatory = $true)][string]$Version,
    [Parameter(Mandatory = $true)][string]$Directory
)

$ErrorActionPreference = "Stop"

$fileName = "LibreOffice_${Version}_Win_x86-64.msi"
# 최신 버전은 stable, 새 버전이 나오면 old 아래(downloadarchive)로 옮겨진다.
$sources = @(
    "https://download.documentfoundation.org/libreoffice/stable/$Version/win/x86_64/$fileName",
    "https://downloadarchive.documentfoundation.org/libreoffice/old/$Version/win/x86_64/$fileName"
)
$attemptsPerSource = 3

New-Item -ItemType Directory -Force -Path $Directory | Out-Null
$msi = Join-Path $Directory $fileName
$hashFile = "$msi.sha256"

function Get-File([string]$Url, [string]$OutFile) {
    # -f: 404 등은 실패로 본다. --speed-limit/--speed-time: 멈춘 미러를 1분 만에 포기한다.
    & curl.exe -fsSL --connect-timeout 30 --speed-limit 100000 --speed-time 60 `
        --max-time 600 -o $OutFile $Url
    return $LASTEXITCODE -eq 0
}

function Get-ExpectedHash {
    if (-not (Test-Path $hashFile)) {
        foreach ($source in $sources) {
            if (Get-File "$source.sha256" $hashFile) { break }
            Remove-Item -Force -ErrorAction SilentlyContinue $hashFile
        }
    }
    if (-not (Test-Path $hashFile)) { throw "$fileName 의 SHA-256 파일을 받지 못했습니다." }
    return ((Get-Content $hashFile -Raw).Trim() -split "\s+")[0].ToLowerInvariant()
}

function Test-Msi([string]$Expected) {
    if (-not (Test-Path $msi)) { return $false }
    $actual = (Get-FileHash -Algorithm SHA256 $msi).Hash.ToLowerInvariant()
    return $actual -eq $Expected
}

$expected = Get-ExpectedHash

if (Test-Msi $expected) {
    Write-Output "캐시에 있는 $fileName 을 씁니다."
} else {
    $downloaded = $false
    foreach ($source in $sources) {
        for ($attempt = 1; $attempt -le $attemptsPerSource -and -not $downloaded; $attempt++) {
            Write-Output "내려받기 ($attempt/$attemptsPerSource): $source"
            Remove-Item -Force -ErrorAction SilentlyContinue $msi
            if ((Get-File $source $msi) -and (Test-Msi $expected)) {
                $downloaded = $true
            } else {
                Write-Output "  실패 또는 SHA-256 불일치. 다시 시도합니다."
            }
        }
        if ($downloaded) { break }
    }
    if (-not $downloaded) { throw "$fileName 을 받지 못했습니다." }
}

Write-Output "설치: $fileName"
$log = Join-Path $env:RUNNER_TEMP "libreoffice-install.log"
$process = Start-Process msiexec.exe -Wait -PassThru `
    -ArgumentList "/i", "`"$msi`"", "/qn", "/norestart", "/l*v", "`"$log`""
# 3010: 설치는 끝났고 재부팅만 필요하다는 뜻이다.
if ($process.ExitCode -ne 0 -and $process.ExitCode -ne 3010) {
    Get-Content $log -Tail 50 -ErrorAction SilentlyContinue
    throw "LibreOffice 설치 실패 (msiexec 종료 코드 $($process.ExitCode))"
}

$soffice = "C:\Program Files\LibreOffice\program\soffice.exe"
if (-not (Test-Path $soffice)) { throw "설치 후에도 $soffice 가 없습니다." }
Write-Output "설치 완료: $soffice"

# 마지막 curl 종료 코드가 단계 결과로 쓰이지 않게 한다.
exit 0

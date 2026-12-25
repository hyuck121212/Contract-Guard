# 처음 한 번 실행: 가상환경, 패키지, 화면 빌드
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$env:PYTHONUTF8 = "1"
if (-not (Test-Path .venv)) { py -3.11 -m venv .venv; if ($LASTEXITCODE) { throw "Python 3.11이 필요합니다." } }
& .\.venv\Scripts\python.exe -m pip install --disable-pip-version-check -r requirements-dev.txt
if ($LASTEXITCODE) { throw "Python 패키지를 설치하지 못했습니다." }
Push-Location frontend
npm ci --no-audit --no-fund; if ($LASTEXITCODE) { Pop-Location; throw "Node 20.19 이상이 필요합니다." }
npm run build; $code = $LASTEXITCODE
Pop-Location
if ($code) { throw "화면을 빌드하지 못했습니다." }
Write-Host "준비가 끝났습니다. 실행: powershell -ExecutionPolicy Bypass -File .\run.ps1"

# 서버 실행 후 http://127.0.0.1:8765 접속. 종료는 Ctrl+C
Set-Location $PSScriptRoot
$env:PYTHONUTF8 = "1"; $env:PYTHONPATH = "backend"
if (-not (Test-Path .venv\Scripts\python.exe)) { Write-Host "먼저 설치하세요: powershell -ExecutionPolicy Bypass -File .\setup.ps1"; exit 1 }
if (-not (Test-Path frontend\dist\index.html)) { Write-Host "화면 빌드가 없습니다. 다시 설치하세요: powershell -ExecutionPolicy Bypass -File .\setup.ps1"; exit 1 }
Write-Host "http://127.0.0.1:8765"
& .\.venv\Scripts\python.exe -m contract_guard.api

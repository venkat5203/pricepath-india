$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ProjectRoot

if (-not (Test-Path ".venv\Scripts\python.exe")) {
    Write-Host "Creating Python virtual environment..." -ForegroundColor Cyan
    py -3.13 -m venv .venv
}
$Python = Join-Path $ProjectRoot ".venv\Scripts\python.exe"

if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    Write-Host "Created .env from .env.example. Review it when you need to adjust settings." -ForegroundColor Yellow
}

Write-Host "Installing project dependencies..." -ForegroundColor Cyan
& $Python -m pip install --upgrade pip
& $Python -m pip install -r requirements.txt
& $Python -m pricepath.cli init

Write-Host "Starting PRICEPATH API on http://127.0.0.1:8000 ..." -ForegroundColor Green
Start-Process -FilePath $Python -ArgumentList @("-m", "uvicorn", "pricepath.api:app", "--host", "127.0.0.1", "--port", "8000") -WorkingDirectory $ProjectRoot
$ApiReady = $false
for ($Attempt = 0; $Attempt -lt 30; $Attempt++) {
    try {
        $null = Invoke-RestMethod -Uri "http://127.0.0.1:8000/health" -TimeoutSec 2
        $ApiReady = $true
        break
    }
    catch {
        Start-Sleep -Seconds 1
    }
}
if (-not $ApiReady) {
    Write-Warning "The API did not report healthy within 30 seconds. Check the API PowerShell window before using the dashboard."
}

Write-Host "Starting explicitly labelled synthetic event simulator..." -ForegroundColor Green
Start-Process -FilePath $Python -ArgumentList @("-m", "pricepath.cli", "simulate", "--interval", "10") -WorkingDirectory $ProjectRoot

Write-Host "Starting PRICEPATH dashboard on http://localhost:8501 ..." -ForegroundColor Green
& $Python -m streamlit run dashboard/app.py --server.port 8501

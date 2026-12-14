$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
if (git status --porcelain) { throw 'Working tree is not clean; refresh skipped.' }
git pull --ff-only origin main
if ($LASTEXITCODE -ne 0) { throw 'Pull failed' }
& .\.venv\Scripts\python.exe scripts\refresh_market_snapshot.py
if ($LASTEXITCODE -ne 0) { throw 'Source refresh failed; existing published snapshot retained.' }
git diff --quiet -- web/data/market_prices_latest.json
if ($LASTEXITCODE -eq 0) { exit 0 }
git add web/data/market_prices_latest.json
git commit -m 'Refresh validated market snapshot from local fallback'
if ($LASTEXITCODE -ne 0) { throw 'Commit failed' }
git push origin main
if ($LASTEXITCODE -ne 0) { throw 'Push failed' }

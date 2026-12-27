$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot

Set-Location $Root

$Python = Join-Path $Root ".venv\Scripts\python.exe"

& $Python -m uvicorn backend.main:app `
    --host 127.0.0.1 `
    --port 8080 `
    --reload
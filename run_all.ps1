<#
.SYNOPSIS
  Runs the ingestion phases (load -> chunk -> embed) and then starts the web app.

.PARAMETER NoServe   Run ingestion only; do not start the server.
.PARAMETER Refresh   Re-fetch the 5 pages even if data/clean already exists.
.PARAMETER Port      Port for the web app (default 8000).

.EXAMPLE
  .\run_all.ps1
  .\run_all.ps1 -Refresh
  .\run_all.ps1 -NoServe

Set $env:PYTHON to use a specific interpreter; otherwise .venv\Scripts\python.exe, then `python`.
#>
param(
    [switch]$NoServe,
    [switch]$Refresh,
    [int]$Port = 8000
)

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

if ($env:PYTHON) { $py = $env:PYTHON }
elseif (Test-Path ".venv\Scripts\python.exe") { $py = ".venv\Scripts\python.exe" }
else { $py = "python" }

function Invoke-Step([string]$Title, [string[]]$PyArgs) {
    Write-Host "`n=== $Title ===" -ForegroundColor Green
    & $py @PyArgs
    if ($LASTEXITCODE -ne 0) { throw "Step failed: $Title (exit code $LASTEXITCODE)" }
}

if (-not (Test-Path ".env") -and -not $env:GROQ_API_KEY) {
    Write-Host "Note: GROQ_API_KEY is not set (copy .env.example to .env). Answers will use the offline fallback." -ForegroundColor Yellow
}

$loadArgs = @("-m", "src.loading.run")
if ($Refresh) { $loadArgs += "--refresh" }

Invoke-Step "Phase 1: Loading (5 allow-listed pages)" $loadArgs
Invoke-Step "Phase 2: Chunking" @("-m", "src.chunking.run")
Invoke-Step "Phase 3: Embedding into ChromaDB" @("-m", "src.embedding.run", "--reset")

if ($NoServe) {
    Write-Host "`nIngestion complete. Start the app with:  $py -m uvicorn src.api.main:app --port $Port" -ForegroundColor Green
    return
}

Write-Host "`n=== Starting the app at http://localhost:$Port (Ctrl+C to stop) ===" -ForegroundColor Green
& $py -m uvicorn src.api.main:app --port $Port

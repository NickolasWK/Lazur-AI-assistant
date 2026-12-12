param([int]$Port = 8000)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot

try {
    $lazurVenv = Join-Path $PSScriptRoot '.venv'
    $workspaceVenv = Join-Path (Split-Path (Split-Path $PSScriptRoot -Parent) -Parent) '.venv'
    if (Test-Path -LiteralPath (Join-Path $workspaceVenv 'Scripts\python.exe')) {
        $lazurVenv = $workspaceVenv
    }
    $lazurPython = Join-Path $lazurVenv 'Scripts\python.exe'
    if (-not (Test-Path -LiteralPath $lazurPython)) {
        $candidates = @()
        if (Get-Command py -ErrorAction SilentlyContinue) {
            $candidates += (& py -3 -c 'import sys; print(sys.executable)' 2>$null)
        }
        $pythonCommand = Get-Command python -ErrorAction SilentlyContinue
        if ($pythonCommand -and $pythonCommand.Source -notlike '*\Microsoft\WindowsApps\*') {
            $candidates += $pythonCommand.Source
        }
        $basePython = $candidates | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
        if (-not $basePython) { throw 'Python 3.10+ is required. Install Python, then run start.cmd again.' }
        & $basePython -m venv $lazurVenv
        if ($LASTEXITCODE -ne 0) { throw 'Cannot create Python virtual environment.' }
    }
    $requirements = Join-Path $PSScriptRoot 'requirements.txt'
    $dependencyHash = [System.Security.Cryptography.SHA256]::Create()
    try { $signature = [BitConverter]::ToString($dependencyHash.ComputeHash([System.IO.File]::ReadAllBytes($requirements))) }
    finally { $dependencyHash.Dispose() }
    $marker = Join-Path $lazurVenv 'lazur-requirements.sha256'
    if (-not (Test-Path -LiteralPath $marker) -or (Get-Content -LiteralPath $marker -Raw).Trim() -ne $signature) {
        & $lazurPython -m pip install -r $requirements
        if ($LASTEXITCODE -ne 0) { throw 'Cannot install dependencies. Check the network connection.' }
        Set-Content -LiteralPath $marker -Value $signature -Encoding ASCII
    }
    Write-Host "Open http://127.0.0.1:$Port in your browser. Stop: Ctrl+C."
    & $lazurPython -m uvicorn app.main:app --app-dir $PSScriptRoot --host 127.0.0.1 --port $Port
    exit $LASTEXITCODE
}
catch {
    Write-Host $_ -ForegroundColor Red
    exit 1
}

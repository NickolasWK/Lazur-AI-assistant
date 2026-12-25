param([int]$Port = 8000)

$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot

function Find-BasePython {
    $candidates = @()
    if (Get-Command py -ErrorAction SilentlyContinue) {
        $candidates += (& py -3 -c 'import sys; print(sys.executable)' 2>$null)
    }
    $pythonCmd = Get-Command python -ErrorAction SilentlyContinue
    if ($pythonCmd -and $pythonCmd.Source -notlike '*\Microsoft\WindowsApps\*') {
        $candidates += $pythonCmd.Source
    }
    return $candidates | Where-Object { $_ -and (Test-Path -LiteralPath $_) } | Select-Object -First 1
}

function Get-OllamaTags([string]$Uri, [bool]$BypassProxy) {
    # PowerShell 5.1 has no Invoke-RestMethod -NoProxy flag, so bypass proxy via HttpWebRequest.
    $request = [System.Net.HttpWebRequest]::Create($Uri)
    $request.Method = 'GET'
    $request.Timeout = 2000
    $request.ReadWriteTimeout = 2000
    if ($BypassProxy) { $request.Proxy = $null }

    $response = $request.GetResponse()
    try {
        $reader = New-Object System.IO.StreamReader($response.GetResponseStream())
        try { return ($reader.ReadToEnd() | ConvertFrom-Json) }
        finally { $reader.Dispose() }
    }
    finally { $response.Dispose() }
}

function Ensure-Venv {
    $rootVenv = Join-Path (Split-Path (Split-Path $PSScriptRoot -Parent) -Parent) '.venv'
    $venvDir = if (Test-Path -LiteralPath (Join-Path $rootVenv 'Scripts\python.exe')) {
        $rootVenv
    } else {
        Join-Path $PSScriptRoot '.venv'
    }
    $venvPython = Join-Path $venvDir 'Scripts\python.exe'

    if (-not (Test-Path -LiteralPath $venvPython)) {
        $basePython = Find-BasePython
        if (-not $basePython) {
            throw 'Python 3.10+ not found. Install it and run start.cmd again.'
        }
        & $basePython -m venv $venvDir
        if ($LASTEXITCODE -ne 0) { throw 'Failed to create virtual environment.' }
    }

    $reqFile = Join-Path $PSScriptRoot 'requirements.txt'
    $reqHash = (Get-FileHash -LiteralPath $reqFile -Algorithm SHA256).Hash
    $markerFile = Join-Path $venvDir 'lazur-requirements.sha256'

    if (-not (Test-Path -LiteralPath $markerFile) -or (Get-Content -LiteralPath $markerFile -Raw).Trim() -ne $reqHash) {
        & $venvPython -m pip install -r $reqFile
        if ($LASTEXITCODE -ne 0) { throw 'Failed to install dependencies.' }
        Set-Content -LiteralPath $markerFile -Value $reqHash -Encoding ASCII
    }

    return $venvPython
}

function Check-Ollama {
    $ollamaUrl = if ($env:LAZUR_OLLAMA_URL) { $env:LAZUR_OLLAMA_URL } else { 'http://127.0.0.1:11434/api/chat' }
    $modelName = if ($env:LAZUR_OLLAMA_MODEL) { $env:LAZUR_OLLAMA_MODEL } else { 'gemma4:e4b' }
    $uri = [System.Uri]$ollamaUrl
    $tagsUrl = "$($uri.Scheme)://$($uri.Authority)/api/tags"
    $isLocal = $uri.Host -in @('127.0.0.1', 'localhost', '::1')

    $tags = $null
    try {
        $tags = Get-OllamaTags -Uri $tagsUrl -BypassProxy $isLocal
    } catch {
        $ollamaCmd = Get-Command ollama -ErrorAction SilentlyContinue
        $ollamaExe = if ($ollamaCmd) { $ollamaCmd.Source } else { Join-Path $env:LOCALAPPDATA 'Programs\Ollama\ollama.exe' }

        if ($isLocal -and (Test-Path -LiteralPath $ollamaExe)) {
            Write-Host 'Starting Ollama server...'
            $prevCuda = $env:CUDA_VISIBLE_DEVICES
            $prevVulkan = $env:OLLAMA_VULKAN
            if (-not $env:CUDA_VISIBLE_DEVICES -and -not $env:LAZUR_OLLAMA_USE_CUDA) {
                $env:CUDA_VISIBLE_DEVICES = '-1'
                if (-not $env:OLLAMA_VULKAN) { $env:OLLAMA_VULKAN = '1' }
            }
            try {
                Start-Process -FilePath $ollamaExe -ArgumentList 'serve' -WindowStyle Hidden
            } finally {
                $env:CUDA_VISIBLE_DEVICES = $prevCuda
                $env:OLLAMA_VULKAN = $prevVulkan
            }

            for ($i = 0; $i -lt 20; $i++) {
                Start-Sleep -Milliseconds 500
                try {
                    $tags = Get-OllamaTags -Uri $tagsUrl -BypassProxy $true
                    break
                } catch {}
            }
        }
    }

    if ($null -eq $tags) {
        Write-Warning "Ollama is not reachable at $tagsUrl."
    } elseif (-not ($tags.models | Where-Object { $_.name -eq $modelName -or $_.model -eq $modelName })) {
        Write-Warning "Model '$modelName' is missing. Run: ollama pull $modelName"
    }
}

try {
    $pythonExe = Ensure-Venv

    try { Check-Ollama }
    catch { Write-Warning "Ollama check skipped: $_" }

    $probe = New-Object System.Net.Sockets.TcpListener([System.Net.IPAddress]::Loopback, $Port)
    try { $probe.Start() }
    catch { throw "Port $Port is already in use on 127.0.0.1. Stop the process or pass -Port <port>." }
    finally { $probe.Stop() }

    Write-Host "Lazur: http://127.0.0.1:$Port (Ctrl+C to stop)"
    & $pythonExe -m uvicorn app.main:app --app-dir $PSScriptRoot --host 127.0.0.1 --port $Port
    exit $LASTEXITCODE
} catch {
    Write-Host $_ -ForegroundColor Red
    exit 1
}

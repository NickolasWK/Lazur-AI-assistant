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
    $ollamaUrl = if ($env:LAZUR_OLLAMA_URL) { $env:LAZUR_OLLAMA_URL } else { 'http://127.0.0.1:11434/api/chat' }
    $ollamaModel = if ($env:LAZUR_OLLAMA_MODEL) { $env:LAZUR_OLLAMA_MODEL } else { 'gemma4:e4b' }
    function Invoke-OllamaTags([string]$Uri, [bool]$BypassProxy) {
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
    try {
        $ollamaUri = [System.Uri]$ollamaUrl
        $tagsUrl = "$($ollamaUri.Scheme)://$($ollamaUri.Authority)/api/tags"
        $isLocalOllama = $ollamaUri.Host -in @('127.0.0.1', 'localhost', '::1')
        $tagsResponse = $null
        try {
            $tagsResponse = Invoke-OllamaTags -Uri $tagsUrl -BypassProxy $isLocalOllama
        }
        catch {
            if ($isLocalOllama) {
                $ollamaCmd = Get-Command ollama -ErrorAction SilentlyContinue
                $ollamaExe = if ($ollamaCmd) { $ollamaCmd.Source } else { Join-Path $env:LOCALAPPDATA 'Programs\Ollama\ollama.exe' }
                if (Test-Path -LiteralPath $ollamaExe) {
                    Write-Host 'Starting Ollama server (ollama serve)...'
                    $prevCuda = $env:CUDA_VISIBLE_DEVICES
                    $prevVulkan = $env:OLLAMA_VULKAN
                    if (-not $env:CUDA_VISIBLE_DEVICES -and -not $env:LAZUR_OLLAMA_USE_CUDA) {
                        $env:CUDA_VISIBLE_DEVICES = '-1'
                        if (-not $env:OLLAMA_VULKAN) { $env:OLLAMA_VULKAN = '1' }
                    }
                    try {
                        Start-Process -FilePath $ollamaExe -ArgumentList 'serve' -WindowStyle Hidden
                    }
                    finally {
                        $env:CUDA_VISIBLE_DEVICES = $prevCuda
                        $env:OLLAMA_VULKAN = $prevVulkan
                    }
                    for ($i = 0; $i -lt 20; $i++) {
                        Start-Sleep -Milliseconds 500
                        try {
                            $tagsResponse = Invoke-OllamaTags -Uri $tagsUrl -BypassProxy $isLocalOllama
                            break
                        }
                        catch {}
                    }
                }
            }
        }
        if ($null -eq $tagsResponse) {
            Write-Warning "Ollama is not reachable at $tagsUrl. Start Ollama before submitting works."
        }
        elseif (-not ($tagsResponse.models | Where-Object { $_.name -eq $ollamaModel -or $_.model -eq $ollamaModel })) {
            Write-Warning "Model '$ollamaModel' is not found in Ollama. Run: ollama pull $ollamaModel"
        }
    }
    catch {
        Write-Warning "Could not check Ollama status: $_"
    }

    $portProbe = New-Object System.Net.Sockets.TcpListener([System.Net.IPAddress]::Loopback, $Port)
    try {
        $portProbe.Start()
    }
    catch {
        throw "Port $Port on 127.0.0.1 is already in use. Stop the other server or pass -Port <port>."
    }
    finally {
        $portProbe.Stop()
    }

    Write-Host "Open http://127.0.0.1:$Port in your browser. Stop: Ctrl+C."
    & $lazurPython -m uvicorn app.main:app --app-dir $PSScriptRoot --host 127.0.0.1 --port $Port
    exit $LASTEXITCODE
}
catch {
    Write-Host $_ -ForegroundColor Red
    exit 1
}

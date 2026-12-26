# Resolve-McCodePython.ps1 — machine-aware Python resolution for McCode².
#
# A venv is machine-local by nature: pyvenv.cfg hard-codes one absolute base-
# interpreter path, which can only exist on one computer. The historic shared
# .venv in this tree therefore breaks on every machine except the one that
# created it. These helpers instead:
#   1. reuse a healthy per-machine venv at %LOCALAPPDATA%\McCode\venv
#   2. fall back to the legacy shared .venv when it works on this machine
#   3. otherwise find the best Python on the Windows PATH (plus standard
#      per-user install roots) and build the per-machine venv from it.

$script:McCodeMinPythonVersion = [version]'3.12'

function Get-McCodePythonCandidates {
    $candidates = [System.Collections.Generic.List[string]]::new()
    $seen = @{}
    foreach ($dir in ($env:PATH -split ';')) {
        if (-not $dir) { continue }
        if ($dir -match 'WindowsApps') { continue }  # Microsoft Store shims
        foreach ($name in @('python.exe', 'python3.exe')) {
            $p = Join-Path $dir $name
            if (Test-Path -LiteralPath $p -ErrorAction SilentlyContinue) {
                $key = $p.ToLowerInvariant()
                if (-not $seen.ContainsKey($key)) { $seen[$key] = $true; $candidates.Add($p) }
            }
        }
    }
    foreach ($pattern in @(
        "$env:LOCALAPPDATA\Programs\Python\Python*\python.exe",
        "$env:LOCALAPPDATA\Python\pythoncore-*\python.exe",
        "$env:LOCALAPPDATA\Python\bin\python.exe")) {
        foreach ($hit in (Get-Item $pattern -ErrorAction SilentlyContinue)) {
            $key = $hit.FullName.ToLowerInvariant()
            if (-not $seen.ContainsKey($key)) { $seen[$key] = $true; $candidates.Add($hit.FullName) }
        }
    }
    return $candidates
}

function Test-McCodePythonExe {
    param([Parameter(Mandatory)][string]$Exe)
    try {
        $out = & $Exe -c "import sys;print('{}.{}.{}'.format(*sys.version_info[:3]))" 2>$null
        if ($LASTEXITCODE -eq 0 -and $out) { return [version]($out | Select-Object -First 1).Trim() }
    } catch {}
    return $null
}

function Get-McCodeBestPython {
    $best = $null
    $bestVer = $null
    foreach ($exe in (Get-McCodePythonCandidates)) {
        $ver = Test-McCodePythonExe -Exe $exe
        if ($ver -and $ver -ge $script:McCodeMinPythonVersion) {
            if (-not $bestVer -or $ver -gt $bestVer) { $bestVer = $ver; $best = $exe }
        }
    }
    if ($best) { return @{Exe = $best; Version = $bestVer} }
    return $null
}

function Test-McCodeVenvHealthy {
    param([Parameter(Mandatory)][string]$VenvPython)
    if (-not (Test-Path -LiteralPath $VenvPython)) { return $false }
    & $VenvPython -c "import sys" *>$null
    if ($LASTEXITCODE -ne 0) { return $false }
    & $VenvPython -c "import httpx, fastapi, uvicorn, PySide6, websockets, bs4, google.auth, google_auth_oauthlib" *>$null
    return ($LASTEXITCODE -eq 0)
}

function Resolve-McCodePython {
    param([Parameter(Mandatory)][string]$Root)

    # 1. per-machine venv on local disk
    $localVenvDir = Join-Path $env:LOCALAPPDATA 'McCode\venv'
    $localPy = Join-Path $localVenvDir 'Scripts\python.exe'
    if (Test-McCodeVenvHealthy -VenvPython $localPy) { return $localPy }

    # 2. legacy shared venv, when it works on this machine
    $legacyPy = Join-Path $Root '.venv\Scripts\python.exe'
    if (Test-McCodeVenvHealthy -VenvPython $legacyPy) { return $legacyPy }

    # 3. build the per-machine venv from the best discoverable Python
    $best = Get-McCodeBestPython
    if (-not $best) {
        throw "McCode needs Python $($script:McCodeMinPythonVersion)+ on the Windows PATH (or a standard per-user install location); none was found."
    }
    if (Test-Path -LiteralPath $localVenvDir) {
        $stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
        Rename-Item -LiteralPath $localVenvDir -NewName "venv.broken-$stamp" -ErrorAction SilentlyContinue
        if (Test-Path -LiteralPath $localVenvDir) { Remove-Item -LiteralPath $localVenvDir -Recurse -Force -ErrorAction Stop }
    }
    Write-Host "McCode: building per-machine Python environment from $($best.Exe) ($($best.Version)) ..."
    & $best.Exe -m venv $localVenvDir
    if ($LASTEXITCODE -ne 0) { throw "venv creation failed using $($best.Exe)" }
    & $localPy -m pip install --disable-pip-version-check -r (Join-Path $Root 'requirements.txt')
    if ($LASTEXITCODE -ne 0) { throw 'pip install of requirements.txt failed' }
    & $localPy -m playwright install chromium
    if ($LASTEXITCODE -ne 0) { throw 'playwright chromium install failed' }
    if (-not (Test-McCodeVenvHealthy -VenvPython $localPy)) { throw 'freshly built venv failed health check' }
    return $localPy
}

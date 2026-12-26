$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
New-Item -ItemType Directory -Force -Path (Join-Path $PSScriptRoot 'data') | Out-Null
. (Join-Path $PSScriptRoot 'Resolve-McCodePython.ps1')
$pythonExe = Resolve-McCodePython -Root $PSScriptRoot
try { $null = Invoke-WebRequest -Uri 'http://127.0.0.1:5123/api/chats' -TimeoutSec 2 } catch {
    Start-Process -FilePath $pythonExe -ArgumentList '-m mccode' -WorkingDirectory $PSScriptRoot -WindowStyle Hidden -RedirectStandardOutput "$PSScriptRoot\data\server.log" -RedirectStandardError "$PSScriptRoot\data\server-error.log"
    Start-Sleep -Seconds 2
}
Start-Process -FilePath $pythonExe -ArgumentList '-m mccode.desktop' -WorkingDirectory $PSScriptRoot -WindowStyle Hidden -RedirectStandardOutput "$PSScriptRoot\data\desktop.log" -RedirectStandardError "$PSScriptRoot\data\desktop-error.log"

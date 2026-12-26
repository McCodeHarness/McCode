param([switch]$Install,[switch]$Clean,[switch]$NoLaunch)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
. (Join-Path $PSScriptRoot 'Resolve-McCodePython.ps1')
$mcPython = Resolve-McCodePython -Root $PSScriptRoot
function Get-McCodeDriveFreeBytes([string]$DriveRoot) {
    $mcDriveLetter = $DriveRoot.TrimEnd('\').TrimEnd(':')
    $mcVolume = Get-Volume -DriveLetter $mcDriveLetter -ErrorAction SilentlyContinue
    if ($mcVolume) { return [int64]$mcVolume.SizeRemaining }
    # Network-mapped drives are not Win32 volumes on the client, but PSDrive
    # still exposes the share's free space.
    $mcPsDrive = Get-PSDrive -Name $mcDriveLetter -ErrorAction SilentlyContinue
    if ($mcPsDrive -and $null -ne $mcPsDrive.Free) { return [int64]$mcPsDrive.Free }
    return $null
}
if ($env:MCCODE_BUILD_ROOT) {
    $mcBuildRoot = [System.IO.Path]::GetFullPath($env:MCCODE_BUILD_ROOT)
} else {
    $mcSourceDrive = [System.IO.Path]::GetPathRoot($PSScriptRoot).TrimEnd('\').TrimEnd(':')
    $mcSourceFree = Get-McCodeDriveFreeBytes $mcSourceDrive
    if ($null -ne $mcSourceFree -and $mcSourceFree -ge 8GB) {
        $mcBuildRoot = Join-Path $PSScriptRoot 'build'
    } else {
        $mcBuildVolume = Get-Volume | Where-Object {
            $_.DriveLetter -and $_.DriveLetter -ne $mcSourceDrive -and
            $_.DriveType -eq 'Fixed' -and $_.HealthStatus -eq 'Healthy' -and
            $_.SizeRemaining -ge 8GB
        } | Sort-Object SizeRemaining -Descending | Select-Object -First 1
        if (-not $mcBuildVolume) {
            throw "The McCode drive has less than 8 GB free and no other healthy fixed drive has enough space. Set MCCODE_BUILD_ROOT explicitly."
        }
        $mcBuildRoot = Join-Path ($mcBuildVolume.DriveLetter + ':\') 'McCode-build'
    }
}
$mcStageRoot = Join-Path $mcBuildRoot 'release'
function Get-McCodeSourceFingerprint {
    $mcInputs = @(Get-ChildItem -LiteralPath (Join-Path $PSScriptRoot 'mccode') -Filter '*.py' -File -Recurse) + @(Get-ChildItem -LiteralPath (Join-Path $PSScriptRoot 'web') -File -Recurse) + @(Get-Item -LiteralPath (Join-Path $PSScriptRoot 'McCodeApp.spec'))
    $mcInputs += @(Get-ChildItem -LiteralPath (Join-Path $PSScriptRoot 'mccode\guides') -Filter 'ToolUse.md' -File -Recurse)
    $mcInputs += @(Get-ChildItem -LiteralPath (Join-Path $PSScriptRoot 'tools\file_crawler') -File -Recurse | Where-Object { $_.FullName -notmatch '\\__pycache__(\\|$)' -and $_.Extension -ne '.pyc' })
    foreach ($mcRuntimeInput in @('Resolve-McCodePython.ps1', 'Start-File-Scout.ps1', 'requirements.txt')) {
        $mcInputPath = Join-Path $PSScriptRoot $mcRuntimeInput
        if (Test-Path -LiteralPath $mcInputPath) { $mcInputs += @(Get-Item -LiteralPath $mcInputPath) }
    }
    $mcLines = @($mcInputs | ForEach-Object { $_.FullName.Substring($PSScriptRoot.Length) + ':' + (Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash })
    [System.Array]::Sort($mcLines, [System.StringComparer]::OrdinalIgnoreCase)
    return ($mcLines -join "`n")
}
$mcFingerprint = Get-McCodeSourceFingerprint
$mcManifest = Join-Path $PSScriptRoot 'build\release-source.sha256'
$mcCandidate = Join-Path $mcStageRoot 'McCodeApp\McCodeApp.exe'
$mcRuntimeDll = Join-Path $mcStageRoot 'McCodeApp\_internal\python314.dll'
if ((Test-Path -LiteralPath $mcCandidate) -and -not (Test-Path -LiteralPath $mcRuntimeDll)) {
    # A prior interrupted PyInstaller COLLECT can leave a plausible EXE with
    # an incomplete _internal directory. Force a clean rebuild from the
    # generated stage and cache only; never touch the installed application.
    if (Test-Path -LiteralPath $mcStageRoot) { Remove-Item -LiteralPath $mcStageRoot -Recurse -Force }
    $mcCandidate = Join-Path $mcStageRoot 'McCodeApp\McCodeApp.exe'
    $Clean = $true
}
if (-not ((Test-Path -LiteralPath $mcCandidate) -and (Test-Path -LiteralPath $mcManifest) -and ((Get-Content -LiteralPath $mcManifest -Raw).TrimEnd() -eq $mcFingerprint))) {
    # PyInstaller validates cached dependency/source entries. Reuse that graph
    # for ordinary edits instead of rediscovering the entire Qt distribution.
    $mcWorkPath = Join-Path $mcBuildRoot 'compile-cache'
    $mcPreviousCache = Get-ChildItem -LiteralPath $mcBuildRoot -Directory -Filter 'compile-*' -ErrorAction SilentlyContinue |
        Where-Object { Test-Path -LiteralPath (Join-Path $_.FullName 'McCodeApp\Analysis-00.toc') } |
        Sort-Object LastWriteTime -Descending | Select-Object -First 1
    if ($mcPreviousCache -and -not $Clean) { $mcWorkPath = $mcPreviousCache.FullName }
    $mcBuildArgs = @('-m','PyInstaller','--noconfirm','--workpath',$mcWorkPath,'--distpath',$mcStageRoot,'McCodeApp.spec')
    if ($Clean) {
        $mcWorkPath = Join-Path $mcBuildRoot ('compile-' + [guid]::NewGuid().ToString('N').Substring(0,12))
        $mcBuildArgs = @('-m','PyInstaller','--clean','--noconfirm','--workpath',$mcWorkPath,'--distpath',$mcStageRoot,'McCodeApp.spec')
    }
    & $mcPython @mcBuildArgs
    if ($LASTEXITCODE -ne 0) { throw 'PyInstaller build failed; installed EXE was not changed.' }
}
if ((Get-McCodeSourceFingerprint) -ne $mcFingerprint) { throw 'Source changed during compilation. Rerun the build; installed EXE was not changed.' }
$env:MCCODE_ROOT = $PSScriptRoot
$mcCandidate = Join-Path $mcStageRoot 'McCodeApp\McCodeApp.exe'
$mcCheckTimeoutMs = 1200000
$mcCheck = Start-Process -FilePath $mcCandidate -ArgumentList '--self-test' -PassThru -WindowStyle Hidden
if (-not $mcCheck.WaitForExit($mcCheckTimeoutMs)) {
    $mcCheck.Kill(); $mcCheck.WaitForExit()
    $mcCheckReport = Join-Path $PSScriptRoot 'data\packaged-check.json'
    if (Test-Path -LiteralPath $mcCheckReport) { Get-Content -LiteralPath $mcCheckReport }
    throw 'Packaged smoke check timed out after 20 minutes; installed EXE was not changed.'
}
if ($mcCheck.ExitCode -ne 0) {
    $mcCheckReport = Join-Path $PSScriptRoot 'data\packaged-check.json'
    if (Test-Path -LiteralPath $mcCheckReport) { Get-Content -LiteralPath $mcCheckReport }
    throw 'Packaged smoke check failed; the current report is printed above and the installed EXE was not changed.'
}
& $mcPython (Join-Path $PSScriptRoot 'scripts\verify_packaged_source.py') --exe $mcCandidate --module mccode.harness2.engine --module mccode.harness2.rollout --module mccode.agent --module mccode.model_pacing --module mccode.server --module mccode.runpod_control --module mccode.desktop --module mccode.voicestudio --module mccode.bot_roster --module mccode.innovation_routes --module mccode.capsules --module mccode.creative_studio --module mccode.localization --module mccode.agent_docs --module mccode.egm_rea --module mccode.colorlab --module mccode.insights --module mccode.collaboration --module mccode.evolution --module mccode.core_powerups --module mccode.improvements --module mccode.team_assignments --module mccode.build_identity --report (Join-Path $PSScriptRoot 'data\packaged-source-report.json')
if ($LASTEXITCODE -ne 0) { throw 'Packaged source verification failed; installed EXE was not changed.' }
if ((Get-McCodeSourceFingerprint) -ne $mcFingerprint) { throw 'Source changed during verification. Rerun the build; installed EXE was not changed.' }
$mcSourceHash = (& $mcPython -c "import sys; sys.path.insert(0, r'$PSScriptRoot'); from mccode.build_identity import source_sha256; print(source_sha256())").Trim()
if (-not $mcSourceHash) { throw 'Could not compute the source identity for the build manifest.' }
@{
    release = Get-Date -Format 'yyyy.MM.dd-HHmm'
    built_at = (Get-Date).ToString('o')
    built_by = $env:COMPUTERNAME
    source_sha256 = $mcSourceHash
} | ConvertTo-Json | ForEach-Object { [System.IO.File]::WriteAllText((Join-Path $PSScriptRoot 'mccode\build_manifest.json'), $_, [System.Text.UTF8Encoding]::new($false)) }
New-Item -ItemType Directory -Path (Split-Path -LiteralPath $mcManifest) -Force | Out-Null
Set-Content -LiteralPath $mcManifest -Value $mcFingerprint -NoNewline
Get-Content -LiteralPath (Join-Path $PSScriptRoot 'data\packaged-check.json')
if (-not $Install) { Write-Output "Verified build: $mcCandidate. Run with -Install to replace the installed app."; exit }
$mcRuns = $null
try { $mcRuns = Invoke-RestMethod 'http://127.0.0.1:5123/api/runs' -TimeoutSec 3 } catch { }
if ($mcRuns -and $mcRuns.Count -gt 0) { throw 'McCode has active work. Finish or stop it before installing the build.' }
$mcInstalled = Join-Path $PSScriptRoot 'dist\McCodeApp'
$mcBackupName = 'McCodeApp.previous-' + (Get-Date -Format 'yyyyMMdd-HHmmss')
$mcBackup = Join-Path (Split-Path $mcInstalled) $mcBackupName
$mcBackupRoot = Join-Path $mcBuildRoot 'rollback'
$mcExe = Join-Path $mcInstalled 'McCodeApp.exe'
$mcCandidateFiles = Get-ChildItem -LiteralPath (Join-Path $mcStageRoot 'McCodeApp') -File -Recurse -Force | Measure-Object -Property Length -Sum
$mcRequiredBytes = [int64]$mcCandidateFiles.Sum
$mcCandidateHash = (Get-FileHash -LiteralPath (Join-Path $mcStageRoot 'McCodeApp\McCodeApp.exe') -Algorithm SHA256).Hash
$mcInstallReserveBytes = 12MB
$mcMovedBackupOffDrive = $false
$mcInstallDrive = [System.IO.Path]::GetPathRoot($mcInstalled).TrimEnd('\\')
$mcBackupDrive = [System.IO.Path]::GetPathRoot($mcBackupRoot).TrimEnd('\\')
if ($mcBackupDrive -eq $mcInstallDrive) {
    $mcArchiveVolume = Get-Volume | Where-Object {
        $_.DriveLetter -and $_.DriveLetter -ne $mcInstallDrive.TrimEnd(':') -and
        $_.DriveType -eq 'Fixed' -and $_.HealthStatus -eq 'Healthy' -and
        $_.SizeRemaining -ge ($mcRequiredBytes + $mcInstallReserveBytes)
    } | Sort-Object SizeRemaining -Descending | Select-Object -First 1
    if ($mcArchiveVolume) {
        $mcBackupRoot = Join-Path ($mcArchiveVolume.DriveLetter + ':\\') 'McCode-build\\rollback'
        $mcBackupDrive = [System.IO.Path]::GetPathRoot($mcBackupRoot).TrimEnd('\\')
    }
}
Get-CimInstance Win32_Process -Filter "Name='McCodeApp.exe'" | Where-Object {
    $_.ExecutablePath -and [System.StringComparer]::OrdinalIgnoreCase.Equals(
        [System.IO.Path]::GetFullPath($_.ExecutablePath), [System.IO.Path]::GetFullPath($mcExe))
} | ForEach-Object {
    $mcProcess = Get-Process -Id $_.ProcessId -ErrorAction SilentlyContinue
    if ($mcProcess) { $mcProcess.Kill(); $mcProcess.WaitForExit() }
}
if (Test-Path -LiteralPath $mcInstalled) {
    $mcInstallFree = Get-McCodeDriveFreeBytes $mcInstallDrive
    if ($null -eq $mcInstallFree) { throw "Could not determine free space on install drive $mcInstallDrive." }
    $mcMovedBackupOffDrive = $mcBackupDrive -ne $mcInstallDrive
    if ($mcMovedBackupOffDrive -or $mcInstallFree -lt ($mcRequiredBytes + $mcInstallReserveBytes)) {
        if (-not $mcMovedBackupOffDrive) { throw 'The install drive lacks free space for a replacement and no other healthy fixed drive has enough room for rollback. Set MCCODE_BUILD_ROOT to a different drive before installing.' }
        New-Item -ItemType Directory -Path $mcBackupRoot -Force | Out-Null
        $mcBackup = Join-Path $mcBackupRoot $mcBackupName
        if (Test-Path -LiteralPath $mcBackup) { throw "Rollback path already exists: $mcBackup" }
        # Preserve rollback packages away from the install volume when a
        # healthy fixed volume has room, preventing repeated installs from
        # filling P: with full historical package trees.
        Move-Item -LiteralPath $mcInstalled -Destination $mcBackup
        if (-not (Test-Path -LiteralPath (Join-Path $mcBackup 'McCodeApp.exe'))) {
            throw 'The prior package was not preserved at the rollback path; refusing to install.'
        }
        $mcInstallFree = Get-McCodeDriveFreeBytes $mcInstallDrive
        if ($null -eq $mcInstallFree -or $mcInstallFree -lt ($mcRequiredBytes + $mcInstallReserveBytes)) {
            Move-Item -LiteralPath $mcBackup -Destination $mcInstalled
            throw 'Even after moving the prior package to the build drive, the install drive has insufficient free space.'
        }
    } else {
        # Keep the local rollback only when no healthy archive volume is available.
        Rename-Item -LiteralPath $mcInstalled -NewName $mcBackupName
    }
}
try { Move-Item -LiteralPath (Join-Path $mcStageRoot 'McCodeApp') -Destination $mcInstalled }
catch {
    if ($mcMovedBackupOffDrive -and (Test-Path -LiteralPath $mcBackup)) {
        if (Test-Path -LiteralPath $mcInstalled) {
            $mcFailedName = 'McCodeApp.failed-install-' + (Get-Date -Format 'yyyyMMdd-HHmmss')
            Move-Item -LiteralPath $mcInstalled -Destination (Join-Path $mcBackupRoot $mcFailedName)
        }
        Move-Item -LiteralPath $mcBackup -Destination $mcInstalled
    } elseif (Test-Path -LiteralPath $mcBackup) {
        Move-Item -LiteralPath $mcBackup -Destination $mcInstalled
    }
    throw
}
$mcInstalledFiles = Get-ChildItem -LiteralPath $mcInstalled -File -Recurse -Force | Measure-Object -Property Length -Sum
$mcInstalledHash = (Get-FileHash -LiteralPath (Join-Path $mcInstalled 'McCodeApp.exe') -Algorithm SHA256).Hash
if ($mcInstalledFiles.Count -ne $mcCandidateFiles.Count -or [int64]$mcInstalledFiles.Sum -ne $mcRequiredBytes -or $mcInstalledHash -ne $mcCandidateHash) {
    throw 'Installed package does not match the verified candidate by file count, byte size, and executable SHA-256.'
}
if (-not $NoLaunch) { Start-Process -FilePath (Join-Path $PSScriptRoot 'McCode.exe') -WorkingDirectory $PSScriptRoot -WindowStyle Hidden }

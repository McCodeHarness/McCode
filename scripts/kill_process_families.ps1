# McCode's explicit process cleanup action. This is separate from the hourly
# orphan sweeper so an interactive click cannot change scheduled cleanup policy.
# MCP processes are included and may need to be restarted by their owner.
# The current request ancestry stays alive so the HTTP call can return its result.
$ErrorActionPreference = 'Stop'
$logFile = Join-Path $PSScriptRoot '../data/process-cleanup.log'

try {
    $processes = @(Get-CimInstance Win32_Process -ErrorAction Stop)
} catch {
    Write-Error "Could not enumerate processes: $($_.Exception.Message)"
    exit 2
}

$byPid = @{}
foreach ($process in $processes) { $byPid[[int]$process.ProcessId] = $process }

$protected = @{}
$ancestor = $byPid[[int]$PID]
while ($ancestor) {
    $ancestorPid = [int]$ancestor.ProcessId
    if ($protected.ContainsKey($ancestorPid)) { break }
    $protected[$ancestorPid] = $true
    $ancestor = $byPid[[int]$ancestor.ParentProcessId]
}

$families = @{
    node = @('node.exe', 'node_repl.exe', 'nodejs.exe')
    python = @('python.exe', 'pythonw.exe', 'python3.exe', 'python3w.exe', 'py.exe', 'pyw.exe', 'pypy.exe', 'pypy3.exe')
    dart = @('dart.exe')
    bash = @('bash.exe')
    cmd = @('cmd.exe')
    jdk = @('java.exe', 'javaw.exe', 'jshell.exe', 'jcmd.exe', 'jconsole.exe', 'jdb.exe', 'jdeps.exe', 'jinfo.exe', 'jmap.exe', 'jps.exe', 'jrunscript.exe', 'jstack.exe', 'jstat.exe', 'jstatd.exe', 'keytool.exe', 'javac.exe', 'javadoc.exe', 'jar.exe', 'jarsigner.exe', 'jlink.exe', 'jmod.exe', 'jpackage.exe')
    console = @('conhost.exe', 'openconsole.exe')
}

function Get-ProcessDepth($process) {
    $depth = 0
    $parentId = [int]$process.ParentProcessId
    $seen = @{}
    while ($parentId -and $byPid.ContainsKey($parentId) -and -not $seen.ContainsKey($parentId)) {
        $seen[$parentId] = $true
        $depth++
        $parentId = [int]$byPid[$parentId].ParentProcessId
    }
    return $depth
}

function Get-ProcessFamily($process) {
    foreach ($name in $families.Keys) {
        if ($families[$name] -contains [string]$process.Name) { return $name }
    }
    if ([string]$process.Name -match '^(?:python(?:\d+(?:\.\d+)?)?w?|pypy(?:\d+(?:\.\d+)?)?)\.exe$') {
        return 'python'
    }
    if ($process.ExecutablePath -and $process.ExecutablePath -match '(?i)\\(openjdk|jdk[^\\]*)\\') {
        return 'jdk'
    }
    return $null
}

# Only consider descendants of the McCode server that launched this script.
$serverId = [int]$byPid[[int]$PID].ParentProcessId
function Test-McCodeChild($process) {
    $seen = @{}
    while ($process) {
        $parentId = [int]$process.ParentProcessId
        if (-not $parentId -or $seen.ContainsKey($parentId)) { return $false }
        $seen[$parentId] = $true
        $parent = $byPid[$parentId]
        if (-not $parent -or $parent.CreationDate -gt $process.CreationDate) { return $false }
        if ($parentId -eq $serverId) { return $true }
        $process = $parent
    }
    return $false
}
$targets = @()
foreach ($process in $processes) {
    $family = Get-ProcessFamily $process
    if ($family -and (Test-McCodeChild $process)) { $targets += [pscustomobject]@{ Process = $process; Family = $family; Depth = (Get-ProcessDepth $process) } }
}

$counts = @{}
$failed = 0
$protectedCount = 0
foreach ($target in ($targets | Sort-Object Depth -Descending)) {
    $processId = [int]$target.Process.ProcessId
    if ($protected.ContainsKey($processId)) { $protectedCount++; continue }
    try {
        Stop-Process -Id $processId -Force -ErrorAction Stop
        if (-not $counts.ContainsKey($target.Family)) { $counts[$target.Family] = 0 }
        $counts[$target.Family]++
    } catch {
        $failed++
    }
}

$remaining = @{}
$enumerationError = ''
Start-Sleep -Milliseconds 300
try {
    foreach ($process in @(Get-CimInstance Win32_Process -ErrorAction Stop)) {
        $family = Get-ProcessFamily $process
        if ($family -and (Test-McCodeChild $process)) {
            if (-not $remaining.ContainsKey($family)) { $remaining[$family] = 0 }
            $remaining[$family]++
        }
    }
} catch {
    $enumerationError = $_.Exception.Message
}
$stoppedSummary = @($families.Keys | Sort-Object | ForEach-Object { "${_}=$([int]$counts[$_])" }) -join ', '
$remainingSummary = if ($remaining.Count) {
    @($remaining.Keys | Sort-Object | ForEach-Object { "${_}=$([int]$remaining[$_])" }) -join ', '
} else { 'none' }
$summary = "Stopped: $stoppedSummary; remaining at check: $remainingSummary; protected request-chain=$protectedCount; failed attempts=$failed"
if ($enumerationError) { $summary += "; remaining-process check failed: $enumerationError" }
$line = "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') $summary"
try { Add-Content -LiteralPath $logFile -Value $line -ErrorAction Stop } catch { }
Write-Output $summary
if ($failed -gt 0) { exit 1 }
exit 0

Get-Process McCode,McCodeApp -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
$listener = Get-NetTCPConnection -LocalPort 5123 -State Listen -ErrorAction SilentlyContinue
if ($listener) {
    $serverProcess = Get-CimInstance Win32_Process -Filter "ProcessId=$($listener.OwningProcess)"
    if ($serverProcess.CommandLine -match 'mccode') {
        taskkill /PID $listener.OwningProcess /T /F
    }
}

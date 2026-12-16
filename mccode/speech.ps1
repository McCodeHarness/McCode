param([string]$WaveFile = '')
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName System.Speech
$engine = [System.Speech.Recognition.SpeechRecognitionEngine]::new()
try {
    $engine.LoadGrammar([System.Speech.Recognition.DictationGrammar]::new())
    if ($WaveFile) {
        $engine.SetInputToWaveFile($WaveFile)
        [Console]::WriteLine('{"type":"ready"}')
        $result = $engine.Recognize([TimeSpan]::FromSeconds(30))
        if ($null -ne $result) {
            [Console]::WriteLine((@{type='text';text=$result.Text;confidence=$result.Confidence} | ConvertTo-Json -Compress))
        }
        return
    }
    $engine.SetInputToDefaultAudioDevice()
    [Console]::WriteLine('{"type":"ready"}')
    $script:lastLevel = -1
    Register-ObjectEvent -InputObject $engine -EventName AudioLevelUpdated -Action {
        $l = $Event.SourceEventArgs.AudioLevel
        if ([Math]::Abs($l - $script:lastLevel) -ge 4 -or (($l -eq 0) -ne ($script:lastLevel -eq 0))) {
            $script:lastLevel = $l
            [Console]::WriteLine((@{type='level';audio=$l} | ConvertTo-Json -Compress))
        }
    } | Out-Null
    Register-ObjectEvent -InputObject $engine -EventName AudioSignalProblemOccurred -Action {
        [Console]::WriteLine((@{type='signal';problem=[string]$Event.SourceEventArgs.AudioSignalProblem} | ConvertTo-Json -Compress))
    } | Out-Null
    Register-ObjectEvent -InputObject $engine -EventName SpeechDetected -Action {
        [Console]::WriteLine('{"type":"detected"}')
    } | Out-Null
    Register-ObjectEvent -InputObject $engine -EventName SpeechRecognized -Action {
        $r = $Event.SourceEventArgs.Result
        [Console]::WriteLine((@{type='text';text=$r.Text;confidence=$r.Confidence} | ConvertTo-Json -Compress))
    } | Out-Null
    $engine.RecognizeAsync([System.Speech.Recognition.RecognizeMode]::Multiple)
    while ($true) { Start-Sleep -Milliseconds 500 }
} catch {
    [Console]::WriteLine((@{type='error';message=$_.Exception.Message} | ConvertTo-Json -Compress))
    exit 1
} finally { $engine.Dispose() }

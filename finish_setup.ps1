$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$log = Join-Path $PSScriptRoot 'setup-status.log'
try {
    'Waiting for Ollama installation...' | Set-Content -LiteralPath $log
    $exe = Join-Path $env:LOCALAPPDATA 'Programs\Ollama\ollama.exe'
    $deadline = (Get-Date).AddHours(6)
    while (-not (Test-Path -LiteralPath $exe)) {
        if ((Get-Date) -gt $deadline) { throw 'Ollama installation did not finish within six hours.' }
        Start-Sleep -Seconds 10
    }
    $ready = $false
    for ($i = 0; $i -lt 30; $i++) {
        try {
            $null = Invoke-RestMethod 'http://127.0.0.1:11434/api/tags' -TimeoutSec 3
            $ready = $true
            break
        } catch {
            if ($i -eq 0) { Start-Process -FilePath $exe -ArgumentList 'serve' -WindowStyle Hidden }
            Start-Sleep -Seconds 3
        }
    }
    if (-not $ready) { throw 'Ollama service could not start.' }
    'Downloading Qwen3 1.7B...' | Add-Content -LiteralPath $log
    $python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
    $task = Start-Process -FilePath $python -ArgumentList 'setup_model.py' -WorkingDirectory $PSScriptRoot -WindowStyle Hidden -Wait -PassThru -RedirectStandardOutput (Join-Path $PSScriptRoot 'model-download.log') -RedirectStandardError (Join-Path $PSScriptRoot 'model-error.log')
    $task.ExitCode | Out-Null
    if ($task.ExitCode -ne 0) { throw 'Qwen setup failed. See model-download.log and model-error.log.' }
    'SUCCESS: Qwen is ready. Restart Jarvis with run.bat.' | Add-Content -LiteralPath $log
    $message = 'Qwen3 1.7B is downloaded and its planning test passed. Restart Jarvis with run.bat.'
} catch {
    $message = 'Jarvis setup needs attention: ' + $_.Exception.Message
    $message | Add-Content -LiteralPath $log
}
$shell = New-Object -ComObject WScript.Shell
$null = $shell.Popup($message, 0, 'Jarvis setup', 64)

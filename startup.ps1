param([switch]$Disable)
$shortcutPath = Join-Path ([Environment]::GetFolderPath('Startup')) 'Jarvis Voice Assistant.lnk'
if ($Disable) {
    if (Test-Path -LiteralPath $shortcutPath) { Remove-Item -LiteralPath $shortcutPath }
    Write-Output 'Jarvis automatic startup disabled.'
} else {
    $shell = New-Object -ComObject WScript.Shell
    $shortcut = $shell.CreateShortcut($shortcutPath)
    $shortcut.TargetPath = Join-Path $PSScriptRoot '.venv\Scripts\pythonw.exe'
    $shortcut.Arguments = '"' + (Join-Path $PSScriptRoot 'app.py') + '"'
    $shortcut.WorkingDirectory = $PSScriptRoot
    $shortcut.Description = 'Start Jarvis voice assistant after Windows sign-in'
    $shortcut.Save()
    Write-Output 'Jarvis will start after Windows sign-in. Run startup.ps1 -Disable to undo.'
}

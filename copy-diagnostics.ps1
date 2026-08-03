$ErrorActionPreference = "Stop"

$runtimeDirectory = Join-Path $env:LOCALAPPDATA "LanguagePet"
$logPath = Join-Path $runtimeDirectory "english-pet-v2.log"
$lineLimit = 160

$header = @(
    "Language Pet Windows diagnostics"
    "Package: v3.3-checkpoint"
    "Generated: $([DateTime]::Now.ToString('yyyy-MM-dd HH:mm:ss zzz'))"
    "Windows: $([Environment]::OSVersion.VersionString)"
    "64-bit OS: $([Environment]::Is64BitOperatingSystem)"
    "Log path: %LOCALAPPDATA%\LanguagePet\english-pet-v2.log"
    ""
    "Recent log (last $lineLimit lines):"
)

if (Test-Path -LiteralPath $logPath) {
    $lines = @(Get-Content -LiteralPath $logPath -Tail $lineLimit -Encoding UTF8)
} else {
    $lines = @("[log file not found]")
}

$text = ($header + $lines) -join [Environment]::NewLine

# Defensive redaction. The application does not intentionally log API keys or
# translated text, but a tester should still be able to copy diagnostics safely.
$text = $text -replace '(?i)\bsk-[A-Za-z0-9_-]{12,}\b', 'sk-<redacted>'
$text = $text -replace '(?i)(DEEPSEEK_API_KEY\s*=\s*)\S+', '$1<redacted>'
$text = $text -replace '(?i)(Authorization:\s*Bearer\s+)\S+', '$1<redacted>'
if ($env:USERPROFILE) {
    $text = $text.Replace($env:USERPROFILE, '%USERPROFILE%')
}

$text | clip.exe
Write-Host "Language Pet diagnostics copied to the clipboard."

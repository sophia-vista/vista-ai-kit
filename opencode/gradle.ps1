$wrapper = Join-Path $PWD 'gradlew.bat'
if (!(Test-Path -LiteralPath $wrapper -PathType Leaf)) {
    throw "Run from the Gradle project root: missing $wrapper"
}
$lock = [Threading.Mutex]::new($false, 'Local\OpenCodeGradle')
$queueDir = "$env:LOCALAPPDATA\OpenCode\gradle-$([Diagnostics.Process]::GetCurrentProcess().SessionId)"
$entry = "$queueDir\$PID.job"
function Write-BuildStatus($state, $path = $entry) {
    try {
        [IO.Directory]::CreateDirectory($queueDir) | Out-Null
        [IO.File]::WriteAllText($path, "$state $($PWD.ProviderPath | Split-Path -Leaf)")
    } catch {}
}
$held = $false
try {
    try {
        $held = $lock.WaitOne(0)
        if (!$held) {
            Write-BuildStatus 'Waiting'
            Write-Host 'Waiting for another OpenCode Gradle build to finish...'
            $held = $lock.WaitOne()
        }
    } catch [Threading.AbandonedMutexException] {
        $held = $true
    }
    Write-BuildStatus 'Running'
    & $wrapper '--max-workers=2' '--no-parallel' '--build-cache' '-Dorg.gradle.daemon.idletimeout=600000' @args
    $code = $LASTEXITCODE
    $result = if ($code -eq 0) { 'Passed' } else { "Failed($code)" }
    Write-BuildStatus $result "$queueDir\last.txt"
} finally {
    try { [IO.File]::Delete($entry) } catch {}
    if ($held) { $lock.ReleaseMutex() }
    $lock.Dispose()
}
exit $code

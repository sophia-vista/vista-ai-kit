$wrapper = Join-Path $PWD 'gradlew.bat'
if (!(Test-Path -LiteralPath $wrapper -PathType Leaf)) {
    throw "Run from the Gradle project root: missing $wrapper"
}
$lock = [Threading.Mutex]::new($false, 'Local\OpenCodeGradle')
$held = $false
try {
    try {
        $held = $lock.WaitOne(0)
        if (!$held) {
            Write-Host 'Waiting for another OpenCode Gradle build to finish...'
            $held = $lock.WaitOne()
        }
    } catch [Threading.AbandonedMutexException] {
        $held = $true
    }
    & $wrapper '--max-workers=2' '--no-parallel' '--build-cache' '-Dorg.gradle.daemon.idletimeout=600000' @args
    $code = $LASTEXITCODE
} finally {
    if ($held) { $lock.ReleaseMutex() }
    $lock.Dispose()
}
exit $code

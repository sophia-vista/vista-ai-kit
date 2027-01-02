param([switch]$Once)

Add-Type -AssemblyName Microsoft.VisualBasic
$memory = New-Object Microsoft.VisualBasic.Devices.ComputerInfo
$queueDir = "$env:LOCALAPPDATA\OpenCode\gradle-$([Diagnostics.Process]::GetCurrentProcess().SessionId)"

function Get-BuildStatus {
    $running = 'Idle'
    $waiting = @()
    foreach ($file in (Get-ChildItem -LiteralPath $queueDir -Filter '*.job' -ErrorAction Ignore | Sort-Object LastWriteTimeUtc)) {
        if ($file.BaseName -notmatch '^\d+$') { continue }
        $owner = Get-Process -Id $file.BaseName -ErrorAction Ignore
        if (!$owner -or $owner.StartTime.ToUniversalTime() -gt $file.LastWriteTimeUtc) { continue }
        try { $line = [IO.File]::ReadAllText($file.FullName) } catch { continue }
        $age = [DateTime]::UtcNow - $file.LastWriteTimeUtc
        $elapsed = '{0:00}:{1:00}' -f [math]::Floor($age.TotalMinutes), $age.Seconds
        if ($line -match '^Running (.+)$') { $running = "$elapsed  $($Matches[1])" }
        if ($line -match '^Waiting (.+)$') { $waiting += "  $elapsed  $($Matches[1])" }
    }
    if ($running -eq 'Idle') {
        $lock = [Threading.Mutex]::new($false, 'Local\OpenCodeGradle')
        try {
            try { $free = $lock.WaitOne(0) } catch [Threading.AbandonedMutexException] { $free = $true }
            if ($free) {
                $lock.ReleaseMutex()
            } else {
                $running = 'Busy (unreported build)'
                $session = [Diagnostics.Process]::GetCurrentProcess().SessionId
                $cmd = @(Get-CimInstance Win32_Process -Filter "Name='cmd.exe' AND SessionId=$session" -ErrorAction Ignore |
                    Where-Object { $_.CommandLine -match '\\gradlew\.bat\b' })
                if ($cmd.Count -eq 1 -and $cmd[0].CommandLine -match '\\([^\\"]+)\\gradlew\.bat\b') {
                    $age = (Get-Date) - $cmd[0].CreationDate
                    $running = '{0:00}:{1:00}  {2} (estimated)' -f [math]::Floor($age.TotalMinutes), $age.Seconds, $Matches[1]
                }
            }
        } finally { $lock.Dispose() }
    }
    $last = 'No reported results'
    try {
        $result = [IO.File]::ReadAllText("$queueDir\last.txt")
        if ($result) { $last = "$([IO.File]::GetLastWriteTime("$queueDir\last.txt").ToString('HH:mm'))  $result" }
    } catch {}
    'GRADLE                       {0:N1} GiB free RAM' -f ($memory.AvailablePhysicalMemory / 1GB)
    "Active    $running"
    "Waiting   $($waiting.Count) reported"
    $waiting | Select-Object -First 5
    if ($waiting.Count -gt 5) { "  + $($waiting.Count - 5) more" }
    "Last      $last"
}

if ($Once -or [Console]::IsOutputRedirected) { Get-BuildStatus; return }
$Host.UI.RawUI.WindowTitle = 'OpenCode | Gradle'
try { [Console]::SetWindowSize(56, 13) } catch {}
Clear-Host
try {
    [Console]::CursorVisible = $false
    while ($true) {
        $lines = @(Get-BuildStatus)
        $width = [Math]::Max(1, [Console]::WindowWidth - 1)
        for ($i = 0; $i -lt [Math]::Min(12, [Console]::WindowHeight - 1); $i++) {
            $text = if ($i -eq 11) { 'Q  Quit' } else { [string]$lines[$i] }
            $color = if ($i -eq 0) { 'Cyan' } elseif ($text -like 'Last *Failed(*') { 'Red' } elseif ($text -like 'Last *Passed *') { 'Green' } else { 'Gray' }
            [Console]::SetCursorPosition(0, $i)
            Write-Host -NoNewline -ForegroundColor $color $text.PadRight($width).Substring(0, $width)
        }
        if ([Console]::KeyAvailable -and [Console]::ReadKey($true).Key -eq 'Q') { break }
        Start-Sleep -Seconds 1
    }
} finally {
    [Console]::CursorVisible = $true
}

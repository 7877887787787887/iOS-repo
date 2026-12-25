# Read existing Windows build logs without starting WSL.
param(
    [switch]$Once,
    [string]$LogRoot = "$env:USERPROFILE\.cache\j72-android-work",
    [string]$LogPrefix = 'build-background',
    [string]$KernelPrefix = 'j72t-update-v3',
    [string]$StatusFile,
    [ValidateSet('full', 'direct', 'resume')][string]$Mode = 'full',
    [ValidateRange(1, 2147483647)][int]$Baseline = 171284
)
$ErrorActionPreference = 'Stop'
$LogRoot = (Resolve-Path -LiteralPath $LogRoot).Path
if (-not $StatusFile) { $StatusFile = Join-Path $LogRoot "$LogPrefix.status.json" }
$buildLog = Join-Path $LogRoot "$LogPrefix.stdout.log"
$errorLog = Join-Path $LogRoot "$LogPrefix.stderr.log"
$kernelLog = Join-Path $LogRoot "$KernelPrefix.stdout.log"
$commandPattern = switch ($Mode) {
    'full' { '*build-android16-local.sh*' }
    'direct' { '*direct-j72t.py*' }
    'resume' { '*direct-j72t.py*--resume*' }
}
$success = if ($Mode -eq 'full') { 'Verified J72t images exported' } else { 'J72t incremental image checks passed' }
$position = 0L
$progressLine = $null
$progressDone = 0
$progressTotal = 0
$created = $null
while ($true) {
    $tail = @(Get-Content -LiteralPath $buildLog -Tail 150 -ErrorAction SilentlyContinue)
    $errors = @(Get-Content -LiteralPath $errorLog -Tail 30 -ErrorAction SilentlyContinue)
    $log = Get-Item -LiteralPath $buildLog -ErrorAction SilentlyContinue
    if ($log -and ($created -ne $log.CreationTimeUtc -or $log.Length -lt $position)) {
        $position = 0L
        $progressLine = $null
        $progressDone = 0
        $progressTotal = 0
        $created = $log.CreationTimeUtc
    }
    # Cancellation can shrink Ninja's displayed denominator to completed work.
    # Keep the largest denominator in this invocation; do not report that as 100%.
    if ($log -and $log.Length -gt $position) {
        # Read appended bytes with sharing enabled. Keep the last partial line
        # until a newline arrives. Avoid copying the entire build log each minute.
        $stream = $null
        $reader = $null
        try {
            $stream = [IO.File]::Open($buildLog, 'Open', 'Read', [IO.FileShare]::ReadWrite -bor [IO.FileShare]::Delete)
            $stream.Position = $position
            $reader = New-Object IO.StreamReader($stream)
            while ($null -ne ($line = $reader.ReadLine())) {
            if ($line -match '\[\s*\d+%\s+(\d+)/(\d+)\]') {
                $candidateDone = [int]$Matches[1]
                $candidateTotal = [int]$Matches[2]
                if ($candidateTotal -gt 0 -and $candidateDone -le $candidateTotal -and $candidateTotal -ge $progressTotal) {
                    $progressTotal = $candidateTotal
                    $progressDone = $candidateDone
                    $progressLine = $line.ToString()
                }
            }
            }
            $position = $stream.Position
            if ($position -gt 0) {
                # Re-read an incomplete line next time without rescanning long log lines.
                $stream.Position = $position - 1
                if ($stream.ReadByte() -ne 10) {
                    $stream.Position = [Math]::Max(0L, $position - 4096L)
                    $offset = $stream.Position
                    $block = New-Object byte[] ($position - $offset)
                    $n = $stream.Read($block, 0, $block.Length)
                    if ($n -gt 0) { $position = $offset + [Array]::LastIndexOf($block, [byte]10, $n - 1) + 1 }
                }
            }
        } finally {
            if ($reader) { $reader.Dispose() }
            if ($stream) { $stream.Dispose() }
        }
    }
    $done = $null
    if ($progressLine -and $progressTotal -le $Baseline) { $done = $Baseline - $progressTotal + $progressDone }
    $kernel = Get-Item -LiteralPath $kernelLog -ErrorAction SilentlyContinue
    $phase = if ($progressLine) { 'main' } elseif ($tail -match 'Running globs|bootstrap blueprint') { 'planning' } else { 'startup' }
    $running = @(Get-CimInstance Win32_Process -Filter "Name='wsl.exe'" | Where-Object { $_.CommandLine -like $commandPattern }).Count -gt 0
    $failed = @(($tail + $errors) | Where-Object { $_ -match '^FAILED:|^ninja: (error|build stopped)|^(fatal )?error:|:\s+(fatal )?error:\s|^Killed\s*$|out of memory' } | ForEach-Object { $_.ToString() })
    $complete = @($tail | Where-Object { $_ -match $success }).Count -gt 0
    $state = if ($complete) {'exported'} elseif (-not $running) {'stopped'} elseif ($failed.Count) {'running-with-error-lines'} else {'running'}
    [ordered]@{
        checked_at = (Get-Date).ToString('o')
        state = $state
        completed_steps_estimate = $done
        baseline_total_steps = $Baseline
        latest_progress = $progressLine
        phase = $phase
        current_run_done = $(if ($progressLine) { $progressDone } else { $null })
        current_run_total = $(if ($progressLine) { $progressTotal } else { $null })
        current_run_remaining = $(if ($progressLine) { $progressTotal - $progressDone } else { $null })
        log_last_write = $(if ($log) { $log.LastWriteTime.ToString('o') } else { $null })
        kernel_last_write = $(if ($kernel) { $kernel.LastWriteTime.ToString('o') } else { $null })
        kernel_latest = $(if ($kernel) { ([string](Get-Content -LiteralPath $kernelLog -Tail 1)).Trim() } else { $null })
        error_lines = $failed
        note = 'Local estimate only. Verify the exported images separately.'
    } | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $statusFile -Encoding UTF8
    if ($Once -or $complete -or -not $running) { break }
    Start-Sleep -Seconds 60
}

param([ValidateSet('Desktop','Mirror','Check')][string]$Mode='Desktop')
$ErrorActionPreference='Stop'
$bin=Join-Path $PSScriptRoot 'scrcpy-win64-v5.2'
$adb=Join-Path $bin 'adb.exe'
$client=Join-Path $bin 'scrcpy.exe'
if (!(Test-Path $client) -or !(Test-Path $adb)) {throw 'Extract the complete Windows kit first.'}
$devices=@(& $adb devices | ForEach-Object {
    if ($_ -match '^([A-Za-z0-9_.-]+)\s+device\s*$') {$Matches[1]}
})
if ($LASTEXITCODE -ne 0 -or $devices.Count -ne 1) {
    throw 'Connect exactly one authorized Android USB device directly to the PC. Orchard Linux and DFU cannot run this client.'
}
$serial=$devices[0]
function Read-J72Property([string]$Name) {
    $value=& $adb -s $serial shell getprop $Name
    if ($LASTEXITCODE -ne 0) {throw "Cannot read $Name"}
    return ([string]$value).Trim()
}
if ((Read-J72Property 'ro.product.vendor.device') -ne 'j72t-port' -or
    (Read-J72Property 'ro.board.platform') -ne 's8003' -or
    (Read-J72Property 'ro.build.version.sdk') -ne '36') {throw 'Expected the J72t S8003 Android 16 build.'}
if ((Read-J72Property 'sys.boot_completed') -ne '1') {throw 'Wait for Android startup to complete.'}
$desktop=(Read-J72Property 'ro.config.low_ram') -eq 'false' -and
    ((& $adb -s $serial shell pm has-feature android.software.freeform_window_management) -eq 'true')
if ($Mode -eq 'Check') {Write-Output "J72t Android connected. Desktop features reported = $desktop";exit 0}
$options=@("--serial=$serial",'--no-audio','--max-fps=30','--video-bit-rate=4M','--window-title=J72t Android')
if ($Mode -eq 'Desktop') {
    if (!$desktop) {throw 'Use Mirror for the low-memory tablet image. Desktop requires the desktop product.'}
    $options+=@('--new-display=1280x800/160','--start-app=com.android.launcher3')
} else {
    $options+='--max-size=1280'
}
& $client @options
exit $LASTEXITCODE

#!/bin/bash
set -u
printf '\nBLUETOOTH SCAN\n'
was_powered=$(bluetoothctl show | awk '/Powered:/ {print $2}')
restore_bt() { bluetoothctl scan off >/dev/null 2>&1; if [ "$was_powered" = no ]; then bluetoothctl power off >/dev/null 2>&1; fi; }
trap restore_bt EXIT
bluetoothctl power on
timeout 12 bluetoothctl --timeout 8 scan on > /run/j72t-bt-scan.log 2>&1
echo "bluetooth_scan_exit=$?"
grep -E 'Discovery started|Failed|not available|SetDiscoveryFilter' /run/j72t-bt-scan.log
printf 'discovered_device_event_count='
grep -c '\[NEW\] Device' /run/j72t-bt-scan.log
restore_bt
trap - EXIT
printf '\nSENSOR READINGS\n'
for d in /sys/bus/iio/devices/iio:device*; do
    [ -d "$d" ] || continue
    cat "$d/name"
    for p in "$d"/in_*_raw "$d"/in_*_input "$d"/in_*_scale; do
        if [ -f "$p" ]; then printf '%s=' "${p##*/}"; timeout 2 cat "$p"; fi
    done
done
printf '\nMICROPHONE DEVICES\n'
arecord -l
printf '\nCAMERA DEVICES\n'
for d in /sys/class/video4linux/*; do [ ! -d "$d" ] || { echo "$d"; cat "$d/name"; }; done
printf '\nISOLATED SLEEP RESULT\n'
cat /run/j72t-sleep-isolated.log
systemctl is-active omarchy-powerd

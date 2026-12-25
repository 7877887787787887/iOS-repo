#!/bin/bash
set -u
printf '\n=== Identity ===\n'
date -Is
uname -a
tr '\0' '\n' < /proc/device-tree/compatible
printf '\n=== Touch controller ===\n'
cat /proc/bus/input/devices
printf '\n=== Graphics ===\n'
ls -l /dev/dri
readlink -f /sys/class/drm/card*/device/driver
for p in /sys/class/drm/card*-*/status /sys/class/drm/card*-*/modes; do test ! -r "$p" || { echo "$p"; cat "$p"; }; done
printf '\n=== Wifi scan ===\n'
prior_radio=$(nmcli radio wifi)
restore_radio() { if [ "$prior_radio" = disabled ]; then sudo -n nmcli radio wifi off; fi; }
trap restore_radio EXIT
sudo -n nmcli radio wifi on
sleep 5
timeout 20 nmcli device wifi rescan ifname wld0
echo "wifi_rescan_exit=$?"
nmcli -t -f SIGNAL,SECURITY device wifi list ifname wld0
nmcli device status
restore_radio
trap - EXIT
printf '\n=== Audio capability ===\n'
aplay -l
printf '\n=== Battery and charger ===\n'
for p in /sys/class/power_supply/*/uevent; do cat "$p"; done
printf '\n=== Sleep capability ===\n'
cat /sys/power/state /sys/power/mem_sleep
ls -l /sys/class/rtc/rtc0/wakealarm
command -v rtcwake
printf '\n=== Recent kernel warnings ===\n'
sudo -n dmesg --level=err,warn | tail -15

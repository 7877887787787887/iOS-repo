#!/bin/bash
set -u
printf '\nTouchscreen axis queries\n'
python3 - <<'PY'
import os, fcntl, struct, json
fd=os.open('/dev/input/event2',os.O_RDONLY|os.O_NONBLOCK)
try:
    for code in (0x35,0x36,0x39):
        buf=bytearray(24)
        fcntl.ioctl(fd,0x80184540+code,buf,True)
        print(json.dumps({'axis':code,'value_min_max_fuzz_flat_resolution':struct.unpack('6i',buf)}))
finally: os.close(fd)
PY
printf '\nWi-Fi longer packet check\n'
prior_radio=$(nmcli radio wifi)
restore_radio() { if [ "$prior_radio" = disabled ]; then sudo -n nmcli radio wifi off; fi; }
trap restore_radio EXIT
sudo -n nmcli radio wifi on
sleep 8
gateway=$(ip -4 route show default dev wld0 | awk 'NR==1 {print $3}')
if [ -n "$gateway" ]; then ping -I wld0 -c 10 -W 2 "$gateway"; else echo no_wifi_gateway; fi
restore_radio
trap - EXIT
printf '\nBluetooth\n'
timeout 5 bluetoothctl show
printf '\nSensors\n'
for p in /sys/bus/iio/devices/iio:device*/name; do test ! -r "$p" || cat "$p"; done
printf '\nStorage\n'
findmnt -n -o SOURCE,FSTYPE /
df -h /
printf '\nPower after tests\n'
cat /sys/class/power_supply/battery/status /sys/class/power_supply/battery/capacity
printf '\nSuspend counters\n'
sudo -n cat /sys/power/suspend_stats/success /sys/power/suspend_stats/fail 2>/dev/null

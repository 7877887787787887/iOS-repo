#!/bin/bash
set -euo pipefail
original_radio=$(nmcli radio wifi)
original_ps=$(iw dev wld0 get power_save | awk '{print $NF}')
restore() {
    iw dev wld0 set power_save "$original_ps"
    if [ "$original_radio" = disabled ]; then nmcli radio wifi off; fi
    echo "restored_wifi_power_save=$original_ps radio=$original_radio"
}
trap restore EXIT
nmcli radio wifi on
sleep 8
gateway=$(ip -4 route show default dev wld0 | awk 'NR==1 {print $3}')
test -n "$gateway"
for mode in on off; do
    iw dev wld0 set power_save "$mode"
    sleep 1
    echo "wifi_power_save=$mode"
    ping -I wld0 -c 30 -i 0.2 -W 2 "$gateway" || true
done

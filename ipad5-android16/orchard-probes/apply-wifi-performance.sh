#!/bin/bash
set -euo pipefail
original_radio=$(nmcli radio wifi)
restore_radio() { if [ "$original_radio" = disabled ]; then nmcli radio wifi off; fi; }
trap restore_radio EXIT
nmcli radio wifi on
sleep 8
uuid=$(nmcli -g GENERAL.CON-UUID device show wld0)
test -n "$uuid"
test "$uuid" != --
previous=$(nmcli -g 802-11-wireless.powersave connection show uuid "$uuid")
printf 'connection_uuid=%s\nprevious_powersave=%s\n' "$uuid" "$previous" > "${J72T_PROBE_DIR:?Set the local probe directory}"/wifi-performance-previous.txt
nmcli connection modify uuid "$uuid" 802-11-wireless.powersave 2
iw dev wld0 set power_save off
printf 'saved_wifi_powersave='
nmcli -g 802-11-wireless.powersave connection show uuid "$uuid"
iw dev wld0 get power_save

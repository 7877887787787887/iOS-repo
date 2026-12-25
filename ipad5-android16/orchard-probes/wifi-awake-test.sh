#!/bin/bash
sudo -n systemd-inhibit --what=sleep --mode=block --who=J72t-diagnostics --why='Bounded Wi-Fi reliability test' bash -s <<'PROBE'
set -u
prior_radio=$(nmcli radio wifi)
restore() { if [ "$prior_radio" = disabled ]; then nmcli radio wifi off; fi; }
trap restore EXIT
printf '\nSUSPEND COUNT BEFORE\n'
cat /sys/power/suspend_stats/success
nmcli radio wifi on
sleep 8
nmcli device status
iw dev wld0 get power_save
gateway=$(ip -4 route show default dev wld0 | awk 'NR==1 {print $3}')
if [ -z "$gateway" ]; then echo NO_GATEWAY; exit 1; fi
printf '\nAWAKE NETWORK TEST\n'
ping -I wld0 -c 20 -i 0.5 -W 2 "$gateway"
printf '\nSUSPEND COUNT AFTER\n'
cat /sys/power/suspend_stats/success
printf '\nRECENT POWER LOG\n'
journalctl -u omarchy-powerd --since '-40 sec' --no-pager -n 8
PROBE

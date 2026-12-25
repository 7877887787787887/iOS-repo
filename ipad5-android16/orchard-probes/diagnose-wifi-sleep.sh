#!/bin/bash
printf '\nSYSTEM SERVICES\n'
systemctl --no-pager --plain list-units --type=service --state=running
printf '\nUSER SERVICES\n'
systemctl --user --no-pager --plain list-units --type=service --state=running
printf '\nSLEEP LOG\n'
sudo -n journalctl --since '-8 min' --no-pager -o short-monotonic | grep -Ei 'suspend|sleep|wakeup|idle|wld0|brcmf' | tail -100
printf '\nPOWER CONFIG\n'
systemd-analyze cat-config systemd/logind.conf
printf '\nWAKEUP COUNTERS\n'
sudo -n cat /sys/kernel/debug/wakeup_sources
printf '\nWIFI POWERSAVE\n'
iw dev wld0 get power_save
printf '\nCURRENT RADIO\n'
nmcli radio all

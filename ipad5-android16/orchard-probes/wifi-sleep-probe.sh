#!/bin/bash
set -u
prior_radio=$(nmcli radio wifi)
restore_radio() { if [ "$prior_radio" = disabled ]; then sudo -n nmcli radio wifi off; fi; }
trap restore_radio EXIT
sudo -n nmcli radio wifi on
sleep 5
sudo -n timeout 20 nmcli device wifi rescan ifname wld0
echo "privileged_wifi_scan_exit=$?"
nmcli -t -f SIGNAL,SECURITY device wifi list ifname wld0
gateway=$(ip -4 route show default dev wld0 | awk 'NR==1 {print $3}')
if [ -n "$gateway" ]; then ping -I wld0 -c 3 -W 2 "$gateway"; fi
restore_radio
trap - EXIT
printf '\nRTC auto-wake capability test\n'
sudo -n rtcwake -m no -s 20
alarm_result=$?
echo "rtc_alarm_setup_exit=$alarm_result"
if [ "$alarm_result" -eq 0 ]; then
    sudo -n rtcwake -m disable
    printf '\nSuspend and automatic wake test\n'
    sudo -n timeout 45 rtcwake -m mem -s 15
    echo "suspend_test_exit=$?"
    date -Is
    sudo -n dmesg | tail -35
fi

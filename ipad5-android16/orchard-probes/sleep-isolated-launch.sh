#!/bin/bash
set -eu
sudo -n tee /run/j72t-sleep-isolated.sh >/dev/null <<'TEST'
#!/bin/bash
set -eu
exec > /run/j72t-sleep-isolated.log 2>&1
restore() { systemctl start omarchy-powerd.service; }
trap restore EXIT
systemctl stop omarchy-powerd.service
python3 - <<'PY'
import time, subprocess, json
start_boot=time.clock_gettime(time.CLOCK_BOOTTIME)
start_mono=time.monotonic()
r=subprocess.run(['rtcwake','-m','mem','-s','15'],capture_output=True,text=True,timeout=40)
end_boot=time.clock_gettime(time.CLOCK_BOOTTIME)
end_mono=time.monotonic()
print(json.dumps({'exit':r.returncode,'elapsed_seconds':end_boot-start_boot,'suspended_seconds':(end_boot-start_boot)-(end_mono-start_mono),'stdout':r.stdout,'stderr':r.stderr}),flush=True)
PY
cat /sys/power/pm_wakeup_irq
TEST
sudo -n systemd-run --unit=j72t-sleep-isolated --on-active=5s --collect /bin/bash /run/j72t-sleep-isolated.sh

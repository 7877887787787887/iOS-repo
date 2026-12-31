#!/system/bin/sh
# Appended to the VM battery sampler after its 120 s reading. Use Android's
# log reader to check transitions even when logd no longer holds a plain
# contiguous copy. Only fixed labels and the server PID leave the pipeline.
set -eu
read -r now rest < /proc/uptime
delay=$((162 - ${now%%.*}))
if [ "$delay" -gt 0 ]; then sleep "$delay"; fi
fail_audit() {
    log -p i -t J72VMPmAudit "error $1"
    exit 1
}
server=$(pidof -s system_server) || fail_audit pidof
case "$server" in ''|*[!0-9]*) fail_audit pidof ;; esac
events=$(logcat -b system -d -v brief --pid="$server" --uid=1000 -s PowerManagerService:I) || fail_audit logcat
pair=$(printf '%s\n' "$events" | awk -v pid="$server" '
    /^I\/PowerManagerService\(/ {
        if (!sub("^I/PowerManagerService[(] *" pid "[)]: ", "")) {bad=1;next}
        if (/^Going to sleep due to /) {
            if (!/^Going to sleep due to power_button [(]uid [0-9]+, screenOffTimeout=/) bad=1
            order=order "S"
        }
        if (/^Waking up from /) {
            if (!/^Waking up from Asleep [(]uid=[0-9]+, reason=WAKE_REASON_POWER_BUTTON,/) bad=1
            order=order "W"
        }
    }
    END {
        if (bad || length(order)>2) print "conflict"
        else if (!length(order)) print "none"
        else print order
    }') || fail_audit classify
read -r now rest < /proc/uptime
# Read through Bionic after wake, before the host inspects the property
# area. Check init's state and a unique service PID independently.
sf=$(pidof surfaceflinger) || fail_audit surfaceflinger
case "$sf" in ''|*[!0-9]*) fail_audit surfaceflinger ;; esac
state=$(getprop init.svc.surfaceflinger) || fail_audit getprop
[ "$state" = running ] || fail_audit getprop
log -p i -t J72VMPmAudit "$server $now $pair $sf $state"

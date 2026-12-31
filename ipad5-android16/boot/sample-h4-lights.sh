#!/system/bin/sh
# VM-only display service exercise. Never write a sysfs attribute from shell.
set -eu
[ "${1:-}" = j72t-kvm-lights ] || exit 2
wait_until() {
    read -r now rest < /proc/uptime
    delay=$(($1 - ${now%%.*}))
    if [ "$delay" -gt 0 ]; then sleep "$delay"; fi
}
sample() {
    actual=$(/system/bin/cmd display get-brightness 0)
    writer=$(/system/bin/pidof android.hardware.light-service.j72s)
    case "$writer" in ''|*[!0-9]*) exit 1 ;; esac
    read -r now rest < /proc/uptime
    /system/bin/log -p i -t J72VMLight "$1 $now $2 $actual $writer"
    /system/bin/log -p i -t J72VMDwiCopy "$1 $now $2 $actual $writer"
}
restore() {
    /system/bin/cmd display set-brightness "$saved"
}
wait_until 95
saved=$(/system/bin/cmd display get-brightness 0)
case "$saved" in
    0.*|1.0) ;;
    *) exit 1 ;;
esac
sample 1 "$saved"
trap restore EXIT
wait_until 102
/system/bin/cmd display set-brightness 0.2
sleep 5
sample 2 0.2
wait_until 118
/system/bin/cmd display set-brightness 0.8
sleep 5
sample 3 0.8
wait_until 134
restore
trap - EXIT
sleep 5
sample 4 "$saved"

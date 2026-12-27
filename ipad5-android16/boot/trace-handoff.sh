# Optional end of the J72t storage trace, running as PID 1.
# Report a cleanup failure before the existing recovery path is invoked.
handoff_failure() {
    trap - EXIT
    echo "J72t handoff failed: $stage" >&2
    # Recreate only mounts we removed ourselves. A failed configfs cleanup
    # may leave the gadget busy. Never bind a second gadget in that case.
    if [ "$dev_removed" = 1 ]; then
        "$bb" mount -t devtmpfs devtmpfs /dev || :
    fi
    if [ "$sys_removed" = 1 ]; then
        "$bb" mount -t sysfs sysfs /sys || :
    fi
    if [ "$proc_removed" = 1 ]; then
        "$bb" mount -t proc proc /proc || :
    fi
    if [ "$usb_owned" = 0 ] && [ "$usb_mounted" = 0 ] && [ "$usb_bound" = 0 ]; then
        start_status serial || :
    fi
    progress "failed-$stage" || :
    "$bb" sleep 5 || :
    stop_status || :
    if [ -f /orchard/armed ]; then
        exec /orchard/return return
    fi
    while :; do "$bb" sleep 60; done
}
proc_removed=0
sys_removed=0
dev_removed=0
trap handoff_failure EXIT
stage=usb-cleanup
stop_status
stage=proc-unmount
"$bb" umount /proc
proc_removed=1
stage=sys-unmount
"$bb" umount /sys
sys_removed=1
stage=dev-unmount
"$bb" umount /dev
dev_removed=1
# stdout is the original kernel console. Avoid opening a node on /dev.
stage=init-exec
echo "J72t handoff: cleanup complete, executing Android init next"
"$bb" sleep 2
exec /init

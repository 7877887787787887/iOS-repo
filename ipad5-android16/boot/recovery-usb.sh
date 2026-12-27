# PID 1 only. A late USB observer can miss the first error. Repeat the
# original checkpoint without ever starting a shell or exporting storage.
recovery_report() {
    trap - EXIT
    failed_stage=$stage
    if [ "$usb_bound" = 0 ] && [ "$usb_owned" = 0 ] && [ "$usb_mounted" = 0 ]; then
        start_status serial || :
    fi
    for attempt in 1 2 3; do
        progress "failed-$failed_stage" || :
        "$bb" sleep 1 || :
    done
    if [ -f /orchard/armed ]; then
        progress return-orchard || :
        "$bb" usleep 600000 || :
        stop_status || :
        exec /orchard/return return
    fi
    # Never attempt a reboot without a loaded and verified Linux return.
    # Leave a working diagnostic port available even if the Pi reconnects.
    while :; do
        progress recovery-unavailable || :
        "$bb" sleep 5
        progress "failed-$failed_stage" || :
        "$bb" sleep 5
    done
}

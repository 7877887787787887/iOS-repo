# Source only from the RAM sender. No input channel or storage export.
usb_mounted=0
usb_owned=0
usb_bound=0
controller=20c100000.usbdev
gadget=/sys/kernel/config/usb_gadget/j72t-status
ram_usb() {
    if [ "$usb_bound" = 1 ] && [ -c /dev/ttyGS0 ] &&
       [ "$("$bb" cat "/sys/class/udc/$controller/state")" = configured ]; then
        "$bb" timeout -s KILL 1 "$bb" sh -c 'echo "J72T ram-$1" >/dev/ttyGS0' sh "$1" || :
    fi
}
ram_start() {
    if [ "$usb_bound" = 0 ] && [ "$usb_owned" = 0 ] && [ "$usb_mounted" = 0 ]; then
        start_status serial || stop_status || :
    fi
}

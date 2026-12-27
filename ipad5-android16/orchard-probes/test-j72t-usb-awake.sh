#!/usr/bin/bash
set -eu
guard=$(dirname "$0")/j72t-usb-awake
root=$(mktemp -d)
trap 'rm -rf -- "$root"' EXIT
mkdir -p "$root"/{firmware/devicetree/base,class/udc/20c100000.usbdev,class/net/usb0,class/power_supply/battery}
board=$root/firmware/devicetree/base/compatible
state=$root/class/udc/20c100000.usbdev/state
carrier=$root/class/net/usb0/carrier
charge=$root/class/power_supply/battery/capacity
check() { bash "$guard" --check "$root"; }
released() { if check 2>/dev/null; then echo "Unexpected inhibition" >&2; exit 1; fi; }
printf 'apple,j72t\0apple,s8003\0' > "$board"
echo configured > "$state"
echo 1 > "$carrier"
released
for value in 0 25 101 invalid; do echo "$value" > "$charge"; released; done
echo 26 > "$charge"
check
echo 0 > "$carrier"
released
echo 1 > "$carrier"
echo disconnected > "$state"
released
echo configured > "$state"
check
printf 'apple,j72s\0' > "$board"
released
echo "PASS USB guard conditions"

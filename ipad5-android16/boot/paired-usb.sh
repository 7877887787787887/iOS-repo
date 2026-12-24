#!/usr/bin/env bash
# Run on the paired Pi over SSH. Require the physical USB path and J72t identity.
set -euo pipefail
port=${1:?USB topology required}
shift
[[ $port =~ ^[0-9]+-[0-9]+(\.[0-9]+)*$ ]]
select_transport(){
    local node=/sys/bus/usb/devices/$port
    [[ $(cat "$node/idVendor") == 18d1 && $(cat "$node/idProduct") == 4ee7 &&
       $(cat "$node/product") == 'iPad 5 Android' ]] || return 1
    local id
    id=$(adb devices -l | awk -v p="usb:$port" '$2=="device" {
        for(i=3;i<=NF;i++) if($i==p) for(j=3;j<=NF;j++)
            if($j~/^transport_id:[0-9]+$/) print substr($j,14)
    }')
    [[ $id =~ ^[0-9]+$ ]] || return 1
    transport=(-t "$id")
    local identity
    identity=$(timeout 5 adb "${transport[@]}" shell 'getprop ro.product.vendor.device; getprop ro.board.platform; getprop ro.build.version.sdk; getprop ro.adb.secure; getprop ro.debuggable' | tr -d '\r') || return 1
    [[ $identity == $'j72t-port\ns8003\n36\n1\n1' ]]
}
select_transport || { echo "Paired J72t Android USB transport unavailable" >&2; exit 1; }
if [[ $(adb "${transport[@]}" shell id -u) != 0 ]]; then
    timeout 12 adb "${transport[@]}" root
    for _ in {1..20}; do
        sleep 1
        if select_transport && [[ $(adb "${transport[@]}" shell id -u) == 0 ]]; then break; fi
    done
fi
select_transport
[[ $(adb "${transport[@]}" shell id -u) == 0 ]] || exit 1
case "${1:-shell}" in
    shell|pull|push) exec adb "${transport[@]}" "${@:-shell}" ;;
    *) echo "Expected shell, pull or push" >&2; exit 2 ;;
esac

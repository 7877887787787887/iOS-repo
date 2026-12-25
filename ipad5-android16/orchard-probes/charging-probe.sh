#!/bin/bash
set -euo pipefail
battery=/sys/class/power_supply/battery
charger=/sys/class/power_supply/lightning
original=$(cat "$battery/charge_control_start_threshold")
end=$(cat "$battery/charge_control_end_threshold")
capacity=$(cat "$battery/capacity")
test "$(cat "$charger/online")" = 1
test "$end" = 100
test "$capacity" -lt 99
grep -Fq '[auto]' "$battery/charge_behaviour"
restore() {
    printf '%s\n' "$original" > "$battery/charge_control_start_threshold"
    printf 'restored_start_threshold='
    cat "$battery/charge_control_start_threshold"
}
trap restore EXIT
printf 'original_start_threshold=%s\n' "$original"
printf '99\n' > "$battery/charge_control_start_threshold"
printf 'test_start_threshold='
cat "$battery/charge_control_start_threshold"
for sample in 1 2 3 4 5 6; do
    date -Is
    for field in status capacity current_now charge_now voltage_now temp; do
        printf '%s=' "$field"; cat "$battery/$field"
    done
    printf 'usb_input_current_limit='; cat "$charger/input_current_limit"
    sleep 5
done

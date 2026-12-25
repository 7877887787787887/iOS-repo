#!/bin/bash
set -euo pipefail
device=${J72T_WORK:?Set J72T_WORK to the Android workspace}/aosp/device/apple/j72t-port
output=${J72T_PROBE_DIR:?Set the local probe directory}
here=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$output/native-probes"
aarch64-linux-gnu-g++ -std=c++17 -O2 -static -Wall -Wextra \
    -I"$device/android-hal/power" "$here/power-reader-probe.cpp" \
    -o "$output/native-probes/power-reader-probe"
aarch64-linux-gnu-g++ -std=c++17 -O2 -static -Wall -Wextra -pthread \
    "$device/android-stage/sensors/iio_probe.cpp" \
    "$device/android-stage/sensors/iio_sensors.cpp" \
    -o "$output/native-probes/iio-probe"
sha256sum "$device/android-hal/power/power_supply.h" \
    "$device/android-stage/sensors/iio_probe.cpp" \
    "$device/android-stage/sensors/iio_sensors.cpp" > "$output/native-probes/SOURCE-SHA256SUMS"
cd "$output/native-probes"
sha256sum power-reader-probe iio-probe > SHA256SUMS
file power-reader-probe iio-probe

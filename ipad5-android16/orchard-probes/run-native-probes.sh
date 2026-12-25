#!/bin/bash
set -u
failures=0
# The runner holds a bounded sleep inhibitor. Preserve the existing sensor service.
probe_dir="${J72T_PROBE_DIR:?Set the local probe directory}"
cd "$probe_dir" || exit 1
sha256sum -c SHA256SUMS || exit 1
printf '\nANDROID PORT POWER READER\n'
./power-reader-probe
result=$?; echo "power_reader_exit=$result"
if [ "$result" -ne 0 ]; then failures=$((failures+1)); fi
printf '\nANDROID PORT SENSOR DISCOVERY\n'
./iio-probe
result=$?; echo "sensor_discovery_exit=$result"
if [ "$result" -ne 0 ]; then failures=$((failures+1)); fi
was_active=$(systemctl is-active iio-sensor-proxy.service)
restore() { if [ "$was_active" = active ]; then systemctl start iio-sensor-proxy.service; fi; }
trap restore EXIT
if [ "$was_active" = active ]; then systemctl stop iio-sensor-proxy.service; fi
for sensor in light accel gyro pressure; do
    printf '\nSENSOR %s\n' "$sensor"
    timeout 6 ./iio-probe "$sensor"
    result=$?; echo "sensor_${sensor}_exit=$result"
    if [ "$result" -ne 0 ]; then failures=$((failures+1)); fi
done
restore
trap - EXIT
test "$failures" -eq 0

#!/usr/bin/env bash
# Image-free checks for the H4 observer and the host-side driver fixtures.
set -euo pipefail
cd "$(dirname "$(realpath -e "$0")")"
tmp=$(mktemp -d)
trap 'rm -f "$tmp/test-output" "$tmp/test-mapper-wait" "$tmp/test-panel" "$tmp/test-bands" "$tmp/test-copy-release"; rmdir "$tmp"' EXIT
c++ -pthread -std=c++17 -O2 -Wall -Wextra -Werror test-h4-bands.cpp -o "$tmp/test-bands"
timeout 30 "$tmp/test-bands"
c++ -std=c++17 -Wall -Wextra -Werror test-h4-copy-release.cpp -o "$tmp/test-copy-release"
"$tmp/test-copy-release"
c++ -std=c++17 -Wall -Wextra -Werror test-h4-panel-check.cpp -o "$tmp/test-panel"
"$tmp/test-panel"
c++ -std=c++17 -Wall -Wextra -Werror test-pvr-mapper5-wait.cpp -o "$tmp/test-mapper-wait"
"$tmp/test-mapper-wait"
bash -n build-pvr-mapper5-declared.sh
bash -n build-vm-startup-overlay.sh
bash -n run-h4-standalone-tcg.sh
cc -std=gnu11 -Wall -Werror -pthread test-h4-output.c -o "$tmp/test-output"
"$tmp/test-output"
for script in build-h4-settings-timing.sh build-vm-fence.sh test-android-ipc.sh ipc-init.sh build-h4-output.sh build-h4-scan.sh build-h4-monopipe.sh build-h4-tap.sh build-h4-composer.sh build-h4-video-probe.sh build-h4-panel.sh build-h4-allocator.sh build-pvr-vendor.sh test-h4-pcm-position.sh test-staged-nvme.sh test-h4-kvm.sh run-h4-reduced-motion.sh build-vm-touch.sh sample-h4-power.sh sample-h4-ui.sh sample-h4-lights.sh sample-h4-sleep.sh; do
    bash -n "$script"
done
for suite in test-ipc-preview test-audit-h4 test-h4-apps test-h4-cycle test-h4-dropbox test-h4-frequency test-host-h4-kvm test-h4-hid test-h4-lights test-h4-pcm test-h4-power test-h4-scan test-h4-scheduling test-h4-systemui test-h4-tour test-h4-wakeup test-home-launch \
             test-h4-extservices test-h4-feedback test-h4-history test-h4-response test-h4-settings test-h4-keyboard test-h4-motion test-h4-navigation-timing test-h4-preopt test-h4-pressure test-j72t-panel test-j72t-report test-j72t-service test-observe-staged \
             test-profile-h4 test-pvr-pitch-vm test-export-h4-search test-ram-boot test-graphics-services test-orchard-selection test-vkms-panel test-vkms-preview; do
    echo "Running $suite"
    python3 -IB "$suite.py"
done

#!/usr/bin/env bash
# Run the private responsive VM archive plus H4 files on ARM64 KVM.
set -euo pipefail
umask 077
[[ $# == 2 && $(uname -m) == aarch64 && -r /dev/kvm && -w /dev/kvm ]] || {
    echo "Expected an ARM64 KVM host and two extracted directories, RESPONSIVE_VM H4_FILES" >&2
    exit 2
}
src=$(dirname "$(realpath -e "$0")")
base=$(realpath -e "$1")
panel=$(realpath -e "$2")
cd "$panel"
sha256sum -c - <<'HASH'
ad08da87c17c9432e673c81bd472b041ed0f77a23221190abb1a4066ba08d1eb  vkms.ko
9d703d3846e8ec4f541b119265ae4f1c42fa6c814ddea78bb2381e0286079765  j72t-bgra-engine
56d08ffbb9427607b9da0586e6e608f5cda6abe6ea918780d2f1fd54d9e555cd  j72t-adbe-local.so
HASH
cd "$base"
read -r verify_begin _ < /proc/uptime
if [[ ${J72T_VM_PREPARED:-} =~ ^[0-9a-f]{64}$ ]]; then
    echo "H4 archive verification paired with prepared disk"
else
    python3 -IB "$src/verify-h4-archive.py"
fi
read -r verify_end _ < /proc/uptime
if [[ ${J72T_VM_BOUND_TABLET:-0} == 1 && ${J72T_VM_RECORD_TOUR:-0} == 1 ]]; then
    results=$(mktemp -d /dev/shm/h4-result-XXXXXXXX)
else
    results=$(mktemp -d "$PWD/h4-result-XXXXXXXX")
fi
echo "Private results $results"
if [[ -n ${J72T_VM_LAUNCH_START:-} ]]; then
    echo "H4 host timing entry $J72T_VM_LAUNCH_START"
    echo "H4 host timing verify $verify_begin"
    echo "H4 host timing verified $verify_end"
fi
unset VM_CHUNK_CHECK VM_SWITCH_INPUTS ANS_VM_BUILD J72T_VM_INTERACTIVE J72T_VM_HOLD_DEV
export J72T_VM_ACCEL=kvm J72T_VM_KMS_ALLOCATOR=1 J72T_VM_HOME=1 J72T_VM_INPUT=1
export J72T_VM_TOUCH="$PWD/j72t-vm-touch.ko" J72T_VM_RESTORE="$PWD/verify-images"
if [[ -n ${J72T_VM_CLASSIC_TOUCH+x} ]]; then
    [[ $J72T_VM_CLASSIC_TOUCH == /* && -f $J72T_VM_CLASSIC_TOUCH && ! -L $J72T_VM_CLASSIC_TOUCH ]] || exit 2
    export J72T_VM_TOUCH="$J72T_VM_CLASSIC_TOUCH"
fi
export VM_PL061="$PWD/gpio-pl061.ko" VM_DISPLAY_DONOR="$PWD/overlays"
export J72T_VM_MOTION=1 J72T_VM_SETTINGS=1 J72T_VM_DIAG=1 J72T_VM_PANEL_PROPS=1
export J72T_VM_ADBE="$panel/j72t-adbe-local.so" J72T_VM_BGRA="$panel/j72t-bgra-engine"
export J72T_VM_OVERLAP="${J72T_VM_OVERLAP:-1}"
export J72T_VM_DOTS=2 J72T_VM_H4_CHECK="$results/touch"
# Parse launch and reporting together before waiting on the guest.
{
if [[ -n ${J72T_VM_PACKAGE:-} ]]; then
    [[ $J72T_VM_PACKAGE == /* ]] || exit 2
    if [[ ${J72T_VM_PACKAGE_DOTS:-0} != 0 ]]; then
        [[ $J72T_VM_PACKAGE_DOTS == 1 && ${J72T_VM_PACKAGE_DEVICES:-0} == 1 ]] || exit 2
    fi
    case ${J72T_VM_PACKAGE_DEVICES:-0} in
        0) unset J72T_VM_RESTORE ;;
        1) export J72T_VM_PACKAGE_DEVICES=1 ;;
        *) exit 2 ;;
    esac
    case ${J72T_VM_DIRECT_INIT:-0} in
        0) pin=ea703e58237a08a473065a8c194cfe35e2b49a1d1d61d53c1730de595e138495 ;;
        1) pin=39fdd299bd62e59d804f946e6bca2e365794951a633b37c27663a2bf4cf4c350 ;;
        *) exit 2 ;;
    esac
    if [[ ${J72T_VM_BOUND_LAUNCH:-0} == 1 ]]; then
        [[ ${J72T_VM_DIRECT_INIT:-0} == 1 ]] || exit 2
        pin=65acc02e1d3533b42a787e50c2f33a06d51082d126c306d4b316eaa97a44986c
    fi
    if [[ ${J72T_VM_BOUND_TABLET:-0} == 1 ]]; then
        [[ ${J72T_VM_BOUND_LAUNCH:-0} == 1 ]] || exit 2
        tablet_mode=--tablet
        if [[ ${J72T_VM_TAP:-} == packaged || ${J72T_VM_TAP:-} == packaged-pcm ]]; then
            tablet_mode=--codec-tablet
            pin=db8617831c863193bd0ee2405b3eb5c6a3e46894b844a2417de16f7963a7a02c
        else
            pin=23ea92c3363d922199275c1a667fff0d4f1c74eac262a79dcc6437de9f613c85
        fi
        if [[ ${J72T_VM_PREPARED:-} =~ ^[0-9a-f]{64}$ && ${J72T_VM_NATIVE_SCAN:-0} == 1 ]]; then
            # Independent read-only checks. Join both before staging even on failure.
            python3 -IB "$src/test-h4-scan.py" &
            scan_pid=$!
            checks=0
            python3 -IB "$src/test-h4-dual.py" "$tablet_mode" "$J72T_VM_PACKAGE/trial" || checks=1
            wait "$scan_pid" || checks=1
            (( checks == 0 )) || exit 1
            echo "H4 scanner and tablet checks passed"
        else
            python3 -IB "$src/test-h4-dual.py" "$tablet_mode" "$J72T_VM_PACKAGE/trial"
        fi
    fi
    if [[ ${J72T_VM_PREPARED:-} == panel-* || ${J72T_VM_PREPARED:-} == sync-* ]]; then
        [[ ${J72T_VM_SUBMITTED_PCM:-} == active && ${J72T_VM_BOUND_TABLET:-} == 1 ]]
        python3 -IB "$src/derive-h4-panel.py"
        exit 0
    fi
    if [[ ${J72T_VM_PREPARED:-} == init-* ]]; then
        [[ ${J72T_VM_SUBMITTED_PCM:-} == active && ${J72T_VM_BOUND_TABLET:-} == 1 ]]
        python3 -IB "$src/derive-h4-init.py"
        exit 0
    fi
    bash "$src/test-staged-nvme.sh" --vm-j72t "$J72T_VM_PACKAGE/trial" "$J72T_VM_PACKAGE/pair" \
        pci/pci-host-generic.ko "$pin" \
        "$panel/vkms.ko" 2>&1 | tee "$results/guest.log"
else
    bash "$src/test-staged-nvme.sh" --vm-j72t trial pair pci/pci-host-generic.ko \
        40e0d80b9fcfad1133544820d26e2f2ac60abb7d6cc5d5d8285616934709fa47 \
        "$panel/vkms.ko" vm-vendor.img 2>&1 | tee "$results/guest.log"
fi
if [[ ${J72T_VM_PREPARED:-} == create ]]; then exit 0; fi
python3 -B "$src/report-j72t-vm.py" "$results/guest.log"
}

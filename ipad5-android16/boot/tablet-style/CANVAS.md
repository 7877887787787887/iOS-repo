# J72t Android 16 tablet launcher with software Canvas

Private add-on for the H4 ARM64 KVM test environment. It requires the
original bound H4 Android package, the responsive VM and the H4 hardware
profile files. It contains no phone firmware, physical GPU driver or
complete Android image. Keep the three test-signed launcher files
together. Do not install a single file or flash this archive to an iPad.

The layout uses the project's original tablet style. Launcher3 requests
software drawing for its windows and uses the AOSP software paths for
the white icon shadow and notification dot. Other apps keep their
rendering settings. Android still runs the packaged graphics driver and
compositor. The boot animation stays enabled. When this package includes
a progress directory, the temporary startup screen uses the localized
title without a looping progress bar. The optional apps directory
contains matching AOSP Settings and DocumentsUI packages that also
request software window drawing. These replace only their corresponding
APKs in a scratch copy for the duration of the test.

## Run on the ARM64 KVM host

Use the boot scripts on the codex/j72t-android16 branch of
7877887787787887/iOS-repo. Extract the add-on in a new private directory.
From that directory run the commands below in a fresh shell configured
for the same QEMU build as the original H4 tests. Set BOOT to the
absolute path of ipad5-android16/boot. PACKAGE, RESPONSIVE_VM and
H4_FILES are the original private directories. NEW_LOG_DIR must be
a new directory path.

```bash
sha256sum -c SHA256SUMS
export CANVAS_BUNDLE="$PWD/bundle"
layout=()
if [[ -f progress/J72tVmfallback.apk ]]; then
    layout=("$PWD/progress/J72tVmfallback.apk")
fi
variant=(--tablet-canvas "$CANVAS_BUNDLE" "${layout[@]}")
if [[ -d apps ]]; then
    variant=(--tablet-apps "$CANVAS_BUNDLE" "${layout[@]}" "$PWD/apps")
fi
bash "$BOOT/repeat-h4-kvm.sh" 3 "$PACKAGE" "$RESPONSIVE_VM" "$H4_FILES" "$NEW_LOG_DIR" "${variant[@]}"
```

For one disposable guest instead, keep the same QEMU environment.

```bash
export J72T_VM_PACKAGE="$PACKAGE"
export J72T_VM_SPLIT_CPUS=1 J72T_VM_SETTINGS_TEST=1 J72T_VM_FILES_TEST=1
export J72T_VM_PACKAGE_DEVICES=1 J72T_VM_RETAIN_SYSTEM=1 J72T_VM_PACING=check
export J72T_VM_BOUND_LAUNCH=1 J72T_VM_DIRECT_INIT=1
export J72T_VM_TABLET_STYLE="$CANVAS_BUNDLE"
export J72T_VM_CPU_ICONS=1 J72T_VM_LAUNCHER_CANVAS=1
if (( ${#layout[@]} )); then export J72T_VM_STATIC_PROGRESS="${layout[0]}"; fi
if [[ -d apps ]]; then export J72T_VM_APP_CANVAS="$PWD/apps"; fi
bash "$BOOT/test-h4-kvm.sh" "$RESPONSIVE_VM" "$H4_FILES"
```

The single-guest runner reports the visible Home deadline. Use
`report-h4-apps.py --require-drawer` on the complete captured output for
the first interaction deadline. The repeated runner performs this
check automatically. The test continues through Settings and Files
after the first swipe. Each launch starts a fresh, temporary VM.
Return to the original launcher by using the original H4 commands in
a clean shell. No change persists in the source images.

## Measurements

The included trials.json records boot milestones in seconds from guest
start and Android's launcher activity duration in milliseconds.
The actions_ms fields measure from each synthetic input to the first
frame matching the target region. The first drawer time from boot
includes test preparation and the swipe. A working software-rendered
virtual display does not establish physical graphics or touch support.

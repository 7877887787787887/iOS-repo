# J72t VM 660 to 662 and device archive 663

## Results

Shortening SystemUI's splash animation exposed app screens earlier. Delay
before the first visible response is still measurable. Repeated swipes
sometimes take two display intervals between changes.

The test uses the Pi ARM64 KVM guest, two vCPUs, 2 GiB RAM, software
rendering and a 1536 by 2048 virtual display at 60 Hz. Measurements start
before input injection. A local change is the first change near the
touched icon in the 384 by 512 preview. A matching screen is the first
frame meeting the app layout checks. Neither establishes physical touch
latency or when every control accepts input.

| Run | Home s | Drawer s | Settings ms | Files ms | Clock ms | Longest swipe gap ms | Combined audit |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 660 A | 25.574 | 26.930 | 1641 | 1175 | 1000 | 18.16 | Split log ring report |
| 660 B | 25.302 | 26.610 | 1459 | 1245 | 961 | 18.76 | SystemUI records |
| 660 C | 24.482 | 25.716 | 1507 | 1117 | 966 | 32.76 | ART record overlap |
| 660 D | 24.358 | 25.595 | 1447 | 1198 | 1054 | 21.26 | SurfaceFlinger property tree |
| 661 A | 25.820 | 27.050 | 1144 | 1128 | 780 | 24.75 | Pass |
| 661 B | 24.755 | 26.004 | 1089 | 958 | 763 | 34.92 | First boot record |
| 662 A | 26.524 | 27.779 | 1142 | 1186 | 819 | 46.34 | Incomplete preopt evidence |
| 662 B | 24.655 | 25.967 | 1224 | 1164 | 921 | 33.14 | Pass |
| 662 C | 24.523 | 25.752 | 1292 | 1095 | 819 | 35.62 | Pass |

App columns report time to matching screen. Gaps are measured within
six Settings swipes, excluding gaps across lost samples. Four navigation
previews were missed in 662 B, including two during Settings launch.
The visual tour passed in all nine runs. Only three had enough evidence
for the combined boot and navigation audit. In those three the enforcing
boot check succeeded by 19.963, 19.780 and 20.001 s respectively. The
launcher had focus by 26.010, 24.702 and 24.719 s. These observations
include automated unlock. The boot check is an upper bound.

## Where the pause happened

* 660 adds half-scale window and transition defaults to [659](h4-reuse659.md).
  The audit checks both ABX values. The animator duration scale was left
  alone. The interval from the first stacked launch layers to the first
  fade in Settings still ranged from 431 to 683 ms.
* 661 keeps those changes. The SystemUI overlay sets app reveal duration
  to 16 ms from 84 ms and icon fade to 16 ms from 50 ms. The same measured
  interval fell to 168 and 136 ms. Those are composition observations,
  independent of the configured resource values. In 661 A the first
  stacked layers appeared at 947 ms, fade at 1115 ms, layout at 1144 ms.
  The first local response took 66, 51 and 66 ms for Settings, Files and
  Clock. First scroll movement took 66.6 to 73.7 ms. Active swipes showed
  57.82 to 59.90 changes per second.
* 662 applies only the new launch overlay to [656](h4-lift656.md). It
  retains stock window scales and the original mapper and compositor
  timing. Settings reached the fade 101 to 180 ms after the first stacked
  layers. The device package uses this isolated change.

| First launch | 656 C local / layout ms | 662 C local / layout ms |
| --- | ---: | ---: |
| Settings | 78.55 / 1523.4 | 81.60 / 1292.2 |
| Files | 50.94 / 1163.1 | 48.80 / 1094.8 |
| Clock | 58.75 / 1120.6 | 53.80 / 818.9 |

Single-run comparisons include scheduler variation. Even in the focused
comparison, Settings responded to the initial tap slightly later. The next
measurements should separate input dispatch, launcher redraw and present,
and check recurring long gaps during direction changes.

## Audit and recording

The launch stage report was computed from the retained compositor and
preview logs. Split ring reports require a unique continuation with
matching identities, times and consecutive events and system reports.
The combined audit retains Settings start and bind records and uses the
server already verified by the same boot's policy check. A standalone
preopt audit still verifies SystemUI itself. Compressed ART evidence
requires a complete live result and two matching daemon and two matching
result records on one stopped page. Conflicts remain fatal. None of the
earlier incomplete runs were promoted. The final host run passed 581
tests in 36 suites plus the native checks.

The 661 A recording retained all 156 startup and 590 navigation previews.
The 60 fps export buffers navigation by at most one extra video tick to
keep 17 otherwise colliding previews. The 68.52 s video has 4,111 frames.
The 19 s excerpt spans seconds 22 to 41. The two 12 s comparisons align
each gesture to the same time, showing original previews without generated
motion. The 659 C to 661 A comparison changes both window scale and fade.
The 656 C to 662 C comparison isolates the new overlay. Private recordings
and checks are in `outputs/ipad5-android16/VM-661` through `VM-663`.

## J72t archive 663

The complete archive was built twice with identical bytes. Relative to
[657](h4-lift657.md), the vendor image changed in only three 4 KiB blocks
(28884 through 28886). The verified 8,339 byte launch APK appears once.
The initrd and two hash lists were rebound. Kernel, DTB, system image,
arguments, host marker and composer are unchanged. The trial stage is
`j72t-android-stage-d191ed72-938aff52`. It uses volatile data and metadata.
The 420 second recovery timer cannot cover an earlier hang.

All nine members passed the package audit, including signatures for
121 APKs and 38 APEX packages, 21 firmware files, 41 reachable modules,
11,854 ELF references and 5,890 segment alignments. Sixteen optional or
runtime link targets are absent offline. Mocked preflight passed. All
210 mismatched combinations across 15 profiles failed. A disposable 512
MiB FAT32 volume passed rollback at four writes and after publication,
entry verification, collision rejection and a read-only filesystem check.
Its synthetic Omarchy default was preserved.

No physical iPad was contacted. Boot time, panel output, PowerVR, input,
charging and recovery still need hardware verification. This is a host
diagnostic package. It has not been installed.

## Reproduction

Use fresh output paths and the private inputs from 656, 657 and 659.
The two target APKs are the pinned SettingsProvider and SystemUI APKs.
Each derived disk, guest and image list was rebuilt and compared.

```sh
builder="$BOOT/build-vm-startup-overlay.sh"
tool="$BOOT/derive-h4-motion-vm.py"
bash "$builder" "$AOSP" "$SETTINGS_PROVIDER" "$VENDOR659" halfdir half
python3 -IB "$tool" pack --half "$VENDOR659" halfdir/vm-vendor.img half.blk
python3 -IB "$tool" derive --half "$DISK659" "$GUEST659" half.blk trial660
bash "$builder" "$AOSP" "$SYSTEMUI" halfdir/vm-vendor.img fadedir fade
python3 -IB "$tool" pack --fade halfdir/vm-vendor.img fadedir/vm-vendor.img fade.blk
python3 -IB "$tool" derive --fade trial660/disk1.qcow2 trial660/guest.gz fade.blk trial661
bash "$builder" "$AOSP" "$SYSTEMUI" "$VENDOR656" onlydir fade-only
python3 -IB "$tool" pack --fade-only "$VENDOR656" onlydir/vm-vendor.img only.blk
python3 -IB "$tool" derive --fade-only "$DISK656" "$GUEST656" only.blk trial662
python3 -IB "$BOOT/export-h4-fade.py" build "$DEVICE657" onlydir/J72tVmLaunch.apk release.zip
python3 -IB "$BOOT/export-h4-fade.py" verify release.zip
python3 -IB "$BOOT/audit-h4-package.py" --fade-diagnostic release.zip "$AOSP/prebuilts"
```

Use the 656 recorder with J72T_VM_REPEAT_SCROLL and J72T_VM_QUICK_CONTACTS
both set to 1 and the corresponding trial name. For the full tour use the
expanded recording directory.

```sh
python3 -IB "$BOOT/render-h4-tour.py" fade661a full.mp4 --keyguard --paced
python3 -IB "$BOOT/compare-h4-taps.py" --screens phase659c-frames.zip fade661a-frames.zip --compare both.mp4
python3 -IB "$BOOT/compare-h4-taps.py" --screens lift656c-frames.zip stock662c-frames.zip --compare isolated.mp4
```

| Artifact | SHA-256 |
| --- | --- |
| 660 vendor | `f65700d90d2768dea0cea02dfcb5aad3c4bfe6cfb8769af17dbf1c36218ed5d9` |
| 660 delta | `6ebc1ef148a90f411ab6b93d7ad8f88727ffbb468558451089be06268c314fb5` |
| 660 disk | `ad2a1d821392fab4198cb3841df97f10294fecd9e3f91a531f1155a2feb2d583` |
| 660 guest | `43e20b58616b87e430ea983dd1b647faed4860fca2d0dd339d91452d608825c6` |
| 661 vendor | `80967006bcbb9033094390071e2df69d9bd724560fbbcc75af963d8e75b29011` |
| 661 delta | `0f924a4a65bfcaf8f4bcee5a6a637dddb4d06a720dd1af00d1ecc0607877f080` |
| 661 disk | `97e4a28d2be4290f1ecaa61a36989e288e45574ac89026c5c8e912e9c3b157e2` |
| 661 guest | `6790919b95f7a316e1e35f3416a3fca927ec81b79c6ac48e29156d691fd1a3cb` |
| 662 vendor | `5d27c746deda3da8b853c5ad6b550824c8046831579c94ed3bcbf5557178109e` |
| 662 delta | `0f924a4a65bfcaf8f4bcee5a6a637dddb4d06a720dd1af00d1ecc0607877f080` |
| 662 disk | `16dec3c08a8808d2c0df174f941914efc9e70e76bf16bc27f2f492d0e71b686a` |
| 662 guest | `65c8b811c89ad636d5a67fb774893349fa1818949554010de63ec97615476098` |
| Launch APK | `24a9147897c903f7b5c5ba76a6c45f251eae650b2ea37c21cac52e8fbb7c1a06` |
| 663 ZIP | `023ea88d2bf43557162653f806bd98459c7b930bb13576faab4ce48ab5fef715` |
| 663 vendor | `938aff52b4b1230cafb3b8d3a821ac15eaf5191aa67f3f8ecc04dce5ca063761` |
| 663 initrd | `d159db81c25b112cda8e861b2d1fe87488c341df00aa2d05c5e6037c75c598ce` |
| 663 trial list | `31b665d231859a2c0ca4c1223a47be38e50183457ca03a510fb6cd3e4cafc0ea` |

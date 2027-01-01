# J72t Android 16 VM trial 631

Returning to a settled Home screen averaged 708 ms across eight returns,
down from 1386 ms in trial 630. All eight matched in under a second.
Median time for the full 22-action sequence fell from 752 ms to 508 ms.
These are separate cold-boot measurements on the same Raspberry Pi 5
KVM configuration with two ARM64 vCPUs, 2 GiB of guest RAM and a
1536 by 2048 virtual panel. Software graphics and synthetic tablet
input cannot establish physical iPad timing or PowerVR behavior.

## What changed

The reduced-motion launcher keeps the existing registered transition
runner. For a pair of fullscreen targets with no rotation change it
uses the original handling of the pending visibility flag and split
surfaces, clears the force-invisible flags and finishes through Android's
AnimationResult. The destroyed-activity case and regular transition path
remain available. This change applies to the private VM launcher.

In the first experiment, the app icons returned much earlier but the
bottom dock moved for another 700 ms after returning from Files and
Clock. The second experiment also changed the slow scaling reveal branch
of getTaskbarToHomeDuration from 1000 to 200 ms. The 600 ms pinned
taskbar and 300 ms fast branches are unchanged.

## Navigation measurements

The observer matches the Home search field, app row and dock against
the same reference pixels in all three runs. Values in the table are
milliseconds from the start of a gesture to the matching preview.
Each column is one 22-action run. A first large visual change can occur
long before Home settles.

| Target | 630 navfullb | 631 navsnapa | 631 navdocka |
| --- | ---: | ---: | ---: |
| Home from first Settings | 1411 | 1391 | 807 |
| Home from repeat Settings | 1364 | 1352 | 800 |
| Home from first Files | 1309 | 1355 | 840 |
| Home from repeat Files | 1325 | 1305 | 758 |
| Home from Settings shortcut | 1239 | 1273 | 507 |
| Home from Files shortcut | 1209 | 1237 | 509 |
| Home from Clock shortcut | 1227 | 1282 | 464 |
| Home from search | 2007 | 1816 | 978 |
| Mean of eight returns | 1386 | 1376 | 708 |
| Mean of eight openings | 599 | 608 | 576 |
| Mean of all 22 actions | 852 | 855 | 593 |

The first Settings launch was slower in the dock run at 887 ms versus
809 ms. The gains were concentrated in Home returns. Under load, the
VM still had background process kills. Neither long 631 navigation
run retained every early precompilation record. Their separate preopt
postchecks remained incomplete. Neither is counted as a package pass.

## Separate cold boot and display checks

| Configuration | Home | Boot and SELinux confirmed | Focus | First drawer |
| --- | ---: | ---: | ---: | ---: |
| Home return only, recorded | 18.58 s | 18.91 s | 19.78 s | 21.97 s |
| Home return only, navigation | 18.11 s | 18.42 s | 19.58 s | 20.07 s |
| Home and dock, recorded | 18.95 s | 19.30 s | 20.15 s | 22.60 s |
| Home and dock, navigation | 18.75 s | 19.07 s | 20.22 s | 20.68 s |

Both recorded cold tours passed the eight post-boot checks, including
the 18 precompiled package pairs, simulated PowerVR import and rollback,
GPU-only buffer usage with a virtual backend, YUV readback and ExtServices.
The first tour required a recheck of the same stopped guest. A split
OsuLogin record crossed pages after a system server GC. Its skip decision
and matching package result followed two interleaved daemon threads.
A separate process-start event for ExtServices split inside the user ID.
The updated readers require independent evidence for both joins and
reject ambiguous fragments. The dock tour passed on the first inspection.

The recorded dock run used direct composition for 617 of 640 presentations.
All six retained DRM error counts were zero. Two background process kills
appeared in that log. No protected process kill was found. The six swipe
rates were 59.96, 57.73, 59.80, 59.90, 59.85 and 59.80 changes per second.
One upward swipe had a 29.72 ms gap at sequence 594 in both the requested
and actual flip timeline. No preview sample was skipped in the dock tour.
The 12 s cut was decoded and each of its 194 measured scrolling frames
matched its own reference more closely than the adjacent motion samples.
The full 72 s export includes the initial wait and fixed test pauses. Both
videos use H.264 at 60 fps and repeat static frames.

The separate keyboard boot confirmed Android boot by 18.95 s, launcher
focus at 19.85 s and keyboard acknowledgment at 23.00 s. Search, delete,
clear, dismiss, reopen, retype, Clock and final Home focus passed.
Clock took 2149 ms to open from the search result versus 1537 ms in
trial 630. This slower case needs more investigation. All 18 package
pairs were present in this boot.

## Rebuild and verify

The launch-only VM system from trial 622 and the unchanged trial 630
vendor form the base. On a disposable copy, use the original H4 image
to compile against the paired system and use the three launch-only files
as the current bundle. Select either `--home` or `--dock` in both calls.
The latter includes both changes.

```sh
python3 -IB "$BOOT/h4-motion.py" build --dock "$H4" "$AOSP" "$CURRENT622" "$BUNDLE"
python3 -IB "$BOOT/h4-motion.py" stage --dock "$SYSTEM622" "$BUNDLE" "$OUTPUT"
bash "$BOOT/test-h4-host.sh"
```

The incremental builds were generated from the pinned Quickstep DEX
and signed with the existing VM test key. Both rebuilt bundles matched
their original trials byte for byte, including the ARM64 ODEX and VDEX.
The corresponding Java source patches apply cleanly on the paired AOSP
tree in motion, home, dock order. The source patches were checked on a
scratch copy. No full AOSP rebuild or physical installation was performed.

* Home system SHA-256 `1b63a5894393ff89abfc0d11c0d633822ff5376458187fefecbf30819555a0ea`
* Home and dock system SHA-256 `79c61830ab6c9886c16eb14ffc728a9cd2b6a95ef1bd7e916780afee2949a2ee`
* Unchanged vendor SHA-256 `989127aa63c2578b19be86188f738562251940df858e05343826a0e29ded9233`

The 34 host suites passed all 515 tests. The stage command independently reproduced both tested system hashes.
Both scratch disks and their guest ramdisks were verified before KVM
launch. For the recorded cold boot, use the [trial 630](h4-transitions630.md)
capture and audit commands with a fresh snapshot, new system digest
and matching guest manifest. Keep the original guest available as fallback.
Private outputs remain under `outputs/ipad5-android16/VM-631`.

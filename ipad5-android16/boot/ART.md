# J72t Android 16 runtime smoke test

Run only on the J72t S8003 Omarchy installation with the trusted experimental reference build. The script checks pinned hashes, needs sudo, and mounts filesystem images as root. Use a private, trusted directory. Never substitute untrusted images. The reference KeyMint and Gatekeeper packages lack hardware isolation. Keep personal accounts off this build.

From the AOSP tree with the J72t host tools built, set PROBE to the absolute path of this source directory and run

```bash
export JAVA_HOME=$PWD/prebuilts/jdk/jdk21/linux-x86
tmp=$(mktemp -d)
"$JAVA_HOME/bin/javac" --release 8 -cp prebuilts/sdk/36/public/android.jar -d "$tmp" "$PROBE/J72tProbe.java"
"$JAVA_HOME/bin/java" -Xmx512m -cp out-j72t/host/linux-x86/framework/d8.jar com.android.tools.r8.D8 --lib prebuilts/sdk/36/public/android.jar --min-api 36 --output "$tmp" "$tmp/J72tProbe.class"
cp "$tmp/classes.dex" "$tmp/J72tFramework.dex"
sha256sum "$tmp/J72tFramework.dex"
```

Copy J72tFramework.dex and test-omarchy-art.sh next to system.img and vendor.img on the iPad. From that directory run `bash test-omarchy-art.sh`. Toolchain changes can change the DEX digest. Investigate mismatches before updating pins.

The probe uses read-only loop devices, private mount, PID, IPC and network namespaces, temporary linker configuration and a non-root Android interpreter. CMC matches this build's precompiled boot framework. The isolated environment lacks the tracing endpoint and may log a cutils-trace warning. Expect PASS for android.util.Base64 and android.util.SparseArray.

This checks framework code execution under the running Linux kernel. It does not start Android init, apply SELinux policy, start security services, launch apps or test Android display drivers. The linker settings are temporary test scaffolding. No boot entry is installed.

For the recovered PowerVR image, run the same DEX build with
`prebuilts/r8/r8.jar` as the D8 classpath if the host output was removed.
Use a trusted private tmpfs directory containing J72tFramework.dex and
the new vendor.img. The script verifies the installed fixed system image.
Use `--pvr` for dalvikvm64 or `--app-process` for app_process64 RuntimeInit.
The latter reads ABI and version properties from the images and mounts the
tethering APEX for TrafficStats. It creates temporary Binder device nodes
only after checking the expected device numbers and an empty Binder
process inventory. Orchard has no binderfs, so these nodes share the
host kernel's Binder contexts. Run only with the pinned test program
on an idle device. No service manager or Android system server is started.

## Staged opaque PowerVR pair

A staged XRGB test verifies the system and vendor images under
`/j72t-android-stage-5a8935f7-b08b039a` and uses read-only loops. Run
`bash test-omarchy-art.sh --staged-xrgb` with the original DEX to test
ART. Use a separate directory and the following two-class build for
`bash test-omarchy-art.sh --staged-xrgb-app-process`. Use the JDK and
PROBE variables above. Check that the shared Binder contexts are idle.

```bash
tmp=$(mktemp -d)
sdk=prebuilts/sdk/36/public/android.jar
"$JAVA_HOME/bin/javac" --release 8 -cp "$sdk" -d "$tmp" \
    "$PROBE/J72tProbe.java" "$PROBE/J72tAppProbe.java"
"$JAVA_HOME/bin/java" -Xmx512m -cp prebuilts/r8/r8.jar com.android.tools.r8.D8 \
    --lib "$sdk" --min-api 36 --output "$tmp" "$tmp"/*.class
cp "$tmp/classes.dex" "$tmp/J72tFramework.dex"
sha256sum "$tmp/J72tFramework.dex"
```

The test checks for an open Binder descriptor while main runs, performs
an in-process Parcel exchange, and emits a marker before returning.
The log check fails if a thread-pool descriptor warning precedes this
marker. The AOSP app_process onStarted function calls stopProcess after
callMain. IPCThreadState closes its driver descriptor during stopProcess.
A later joinThreadPool warning with FD -1 is consistent with this sequence.
This test cannot establish cross-process Binder calls or service startup.

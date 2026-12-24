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

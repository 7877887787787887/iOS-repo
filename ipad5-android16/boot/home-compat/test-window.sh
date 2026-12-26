#!/usr/bin/env bash
# Exercise the real adapter with a simulated default display, without a guest.
set -euo pipefail
umask 077
src=$(dirname "$(realpath "$0")")
java="$PWD/prebuilts/jdk/jdk21/linux-x86/bin"
sdk="$PWD/prebuilts/sdk/36/public/android.jar"
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
cat > "$tmp/Resources.java" <<'EOF'
package android.content.res;
import android.util.DisplayMetrics;
public class Resources {
    private static final Resources SYSTEM = new Resources();
    public static Resources getSystem() { return SYSTEM; }
    public final DisplayMetrics metrics = new DisplayMetrics();
    public DisplayMetrics getDisplayMetrics() { return metrics; }
}
EOF
cat > "$tmp/DisplayMetrics.java" <<'EOF'
package android.util;
public class DisplayMetrics { public int densityDpi; }
EOF
cat > "$tmp/WindowTest.java" <<'EOF'
import android.content.res.Resources;
import com.samsung.android.view.SemWindowManager;
public class WindowTest {
    public static void main(String[] args) {
        SemWindowManager wm = SemWindowManager.getInstance();
        assert wm == SemWindowManager.getInstance();
        SemWindowManager.FoldStateListener listener = new SemWindowManager.FoldStateListener() {
            public void onFoldStateChanged(boolean folded) { throw new AssertionError(); }
            public void onTableModeChanged(boolean table) { throw new AssertionError(); }
        };
        wm.registerFoldStateListener(listener, null);
        for (int density : new int[]{240, 320, 264}) {
            Resources.getSystem().getDisplayMetrics().densityDpi = density;
            assert wm.getUserDensity() == density;
            assert !wm.isFolded();
        }
        wm.unregisterFoldStateListener(listener);
        assert !wm.requestSystemKeyEvent(3, null, true);
        assert wm.screenshot(0, 0, false, null, 100, 100, false) == null;
        System.out.println("PASS simulated density changes, fixed posture and unsupported operations");
    }
}
EOF
"$java/javac" --release 17 -proc:none -cp "$sdk" -d "$tmp" \
    "$src/window/com/samsung/android/view/SemWindowManager.java"
"$java/javac" --release 17 -proc:none -cp "$tmp:$sdk" -d "$tmp" "$tmp"/*.java
"$java/java" -ea -cp "$tmp:$sdk" WindowTest

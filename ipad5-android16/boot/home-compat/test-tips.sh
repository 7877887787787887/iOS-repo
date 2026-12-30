#!/usr/bin/env bash
# Run from the AOSP root. No device or Samsung APK required.
set -euo pipefail
umask 077
src=$(dirname "$(realpath "$0")")/tips/com/samsung/android/widget
tools=prebuilts/jdk/jdk21/linux-x86/bin
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
cat > "$tmp/Test.java" <<'JAVA'
package com.samsung.android.widget;
class Test {
    public static void main(String[] args) {
        for (int w : new int[]{1536, 2048, 320}) {
            int h = w == 1536 ? 2048 : 1536;
            int width = Math.min(w - 32, 720);
            for (int x = -100; x <= w + 100; x += 17) {
                int left = TipPosition.clamp(x - width/2, width, 16, w - 16);
                assert left >= 16 && left + width <= w - 16;
            }
            for (boolean above : new boolean[]{true,false}) {
                for (int size : new int[]{96, 700, h - 128}) {
                    for (int y = 60; y <= h - 100; y += 13) {
                        int top = TipPosition.top(y, y+10, size, 48, h-64, 8, above);
                        assert top >= 48 && top + size <= h-64;
                        if (y - 8 - size >= 48 || y + 18 + size <= h-64) {
                            assert top + size <= y - 8 || top >= y + 18;
                        }
                    }
                }
            }
        }
        assert TipPosition.top(320, 340, 80, 0, 600, 8, true) == 232;
        assert TipPosition.top(320, 340, 80, 0, 600, 8, false) == 348;
        System.out.println("PASS popup placement, edge flip, constrained space and rotation");
    }
}
JAVA
"$tools/javac" --release 17 -proc:none -cp prebuilts/sdk/36/public/android.jar \
    -d "$tmp" "$src"/{SemTipPopup,TipPosition}.java "$tmp/Test.java"
"$tools/java" -ea -cp "$tmp" com.samsung.android.widget.Test

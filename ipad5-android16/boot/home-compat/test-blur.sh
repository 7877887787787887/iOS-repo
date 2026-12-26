#!/usr/bin/env bash
set -euo pipefail
umask 077
src=$(dirname "$(realpath "$0")")
java="$PWD/prebuilts/jdk/jdk21/linux-x86/bin"
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
cat > "$tmp/TestBlur.java" <<'EOF'
package com.samsung.android.graphics;
import java.util.Arrays;
import java.util.Random;

class TestBlur {
    // Independent direct averages for opaque grayscale inputs.
    static int[] average(int[] a, int w, int h, int radius, boolean horizontal) {
        int[] out = new int[a.length];
        for (int i = 0; i < a.length; i++) {
            int sum = 0, count = 0;
            for (int j = -radius; j <= radius; j++) {
                int x = i % w + (horizontal ? j : 0);
                int y = i / w + (horizontal ? 0 : j);
                if (x < 0 || x >= w || y < 0 || y >= h) continue;
                sum += a[y * w + x] & 255;
                count++;
            }
            out[i] = 0xff000000 | Math.round((float) sum / count) * 0x010101;
        }
        return out;
    }

    public static void main(String[] args) {
        Random rng = new Random(72);
        for (int w = 1; w <= 12; w++) for (int h = 1; h <= 12; h++) {
            int[] data = rng.ints(w * h, 0, 256).map(v -> 0xff000000 | v * 0x010101).toArray();
            int[] expected = data.clone();
            for (int pass = 0; pass < 2; pass++) {
                expected = average(average(expected, w, h, 3, true), w, h, 3, false);
            }
            WidgetBlur.filter(data, w, h, w, h, 6);
            assert Arrays.equals(data, expected);
        }
        int[] alpha = {0x00ff0000, 0xff0000ff, 0x0000ff00};
        WidgetBlur.filter(alpha, 3, 1, 3, 1, 2000);
        for (int p : alpha) assert p == 0x550000ff;
        int w = WidgetBlur.sampleSize(2048), h = WidgetBlur.sampleSize(1536);
        assert w * h <= 512 * 512;
        int[] data = new int[w * h];
        Arrays.fill(data, 0xffedcba9);
        WidgetBlur.filter(data, w, h, 2048, 1536, 2000);
        for (int p : data) assert p == 0xffedcba9;
        System.out.println("PASS 144 reference comparisons, transparent edges and tablet-size working grid");
    }
}
EOF
"$java/javac" --release 17 -proc:none -d "$tmp" "$tmp/TestBlur.java" \
    "$src/blur/com/samsung/android/graphics/WidgetBlur.java"
"$java/java" -ea -Xmx24m -cp "$tmp" com.samsung.android.graphics.TestBlur

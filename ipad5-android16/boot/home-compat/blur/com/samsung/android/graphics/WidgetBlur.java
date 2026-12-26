package com.samsung.android.graphics;

final class WidgetBlur {
    private WidgetBlur() {}

    static int sampleSize(int dimension) {
        return Math.min(512, dimension);
    }

    static void filter(int[] pixels, int w, int h, int originalW, int originalH, float radius) {
        if (!(radius > 0) || !Float.isFinite(radius)) return;
        int rx = Math.min(w - 1, Math.max(1, Math.round(radius * w / originalW / 2)));
        int ry = Math.min(h - 1, Math.max(1, Math.round(radius * h / originalH / 2)));
        int[] tmp = new int[pixels.length];
        for (int pass = 0; pass < 2; pass++) {
            rows(pixels, tmp, w, h, rx);
            rows(tmp, pixels, h, w, ry);
        }
    }

    // Transpose while writing. Running sums make cost independent of large radii.
    // Weight by alpha so hidden RGB values cannot bleed from transparent pixels.
    private static void rows(int[] in, int[] out, int w, int h, int radius) {
        for (int y = 0; y < h; y++) {
            int a = 0, r = 0, g = 0, b = 0, left = 0, right = 0;
            for (int x = 0; x < w; x++) {
                while (right < w && right <= x + radius) {
                    int p = in[y * w + right++], alpha = p >>> 24;
                    a += alpha;
                    r += alpha * ((p >>> 16) & 255);
                    g += alpha * ((p >>> 8) & 255);
                    b += alpha * (p & 255);
                }
                if (left < x - radius) {
                    int p = in[y * w + left++], alpha = p >>> 24;
                    a -= alpha;
                    r -= alpha * ((p >>> 16) & 255);
                    g -= alpha * ((p >>> 8) & 255);
                    b -= alpha * (p & 255);
                }
                int n = right - left, opacity = (a + n / 2) / n;
                out[x * h + y] = opacity == 0 ? 0 : (opacity << 24)
                        | (((r + a / 2) / a) << 16) | (((g + a / 2) / a) << 8) | ((b + a / 2) / a);
            }
        }
    }
}

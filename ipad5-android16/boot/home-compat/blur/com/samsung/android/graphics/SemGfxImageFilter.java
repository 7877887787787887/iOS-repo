package com.samsung.android.graphics;

import android.graphics.Bitmap;

/** CPU approximation for Home's widget bitmaps on a rigid, low-memory tablet. */
public final class SemGfxImageFilter {
    private float radius;

    public void setBlurPreset(int preset) {
        // Local visual defaults for the two widget presets, not Samsung calibration.
        radius = (preset == 106 || preset == 121) ? 24f : 0f;
    }

    public void setBlurRadius(float pixels) {
        radius = Float.isFinite(pixels) ? Math.max(0f, pixels) : 0f;
    }

    public Bitmap applyToBitmap(Bitmap source) {
        int w = source.getWidth(), h = source.getHeight();
        if (radius == 0) return source.copy(Bitmap.Config.ARGB_8888, false);
        int width = WidgetBlur.sampleSize(w);
        int height = WidgetBlur.sampleSize(h);
        Bitmap small = Bitmap.createScaledBitmap(source, width, height, true);
        Bitmap readable = small;
        int[] pixels = new int[width * height];
        try {
            if (small.getConfig() == Bitmap.Config.HARDWARE) {
                readable = small.copy(Bitmap.Config.ARGB_8888, false);
                if (readable == null) throw new IllegalStateException("Hardware bitmap readback failed");
            }
            readable.getPixels(pixels, 0, width, 0, 0, width, height);
        } finally {
            if (readable != null && readable != small) readable.recycle();
            if (small != source) small.recycle();
        }
        WidgetBlur.filter(pixels, width, height, w, h, radius);
        Bitmap filtered = Bitmap.createBitmap(pixels, width, height, Bitmap.Config.ARGB_8888);
        filtered.setDensity(source.getDensity());
        if (width == w && height == h) return filtered;
        try {
            return Bitmap.createScaledBitmap(filtered, w, h, true);
        } finally {
            filtered.recycle();
        }
    }
}

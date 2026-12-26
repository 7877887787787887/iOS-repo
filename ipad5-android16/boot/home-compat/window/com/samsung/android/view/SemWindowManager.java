package com.samsung.android.view;

import android.content.ComponentName;
import android.content.res.Resources;
import android.graphics.Bitmap;
import android.graphics.Rect;
import android.os.Handler;

/** Single built-in, rigid J72t display. No privileged window operations. */
public final class SemWindowManager {
    private static final SemWindowManager INSTANCE = new SemWindowManager();

    private SemWindowManager() {}

    public static SemWindowManager getInstance() {
        return INSTANCE;
    }

    public int getUserDensity() {
        // Configuration changes can update the software density at runtime.
        return Resources.getSystem().getDisplayMetrics().densityDpi;
    }

    public boolean isFolded() {
        return false;
    }

    public interface FoldStateListener {
        void onFoldStateChanged(boolean folded);
        void onTableModeChanged(boolean tableMode);
    }

    public void registerFoldStateListener(FoldStateListener listener, Handler handler) {
        // No hinge or changing posture. Do not retain the listener or its Activity.
    }

    public void unregisterFoldStateListener(FoldStateListener listener) {}

    public boolean requestSystemKeyEvent(int keyCode, ComponentName owner, boolean request) {
        return false;
    }

    public Bitmap screenshot(int displayId, int windowType, boolean containsTarget,
                             Rect crop, int width, int height, boolean identityTransform) {
        // No privileged screenshot service. Do not synthesize a successful capture.
        return null;
    }
}

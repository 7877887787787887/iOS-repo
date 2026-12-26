package com.samsung.android.os;

import android.os.Trace;
import android.util.Log;

/** Keep scroll intervals measurable without issuing vendor power commands. */
public final class SemPerfManager {
    private static boolean scrolling;
    private SemPerfManager() {}

    public static synchronized void onSmoothScrollEvent(boolean active) {
        if (active == scrolling) return;
        scrolling = active;
        if (active) Trace.beginAsyncSection("J72t Home scroll", 0);
        else Trace.endAsyncSection("J72t Home scroll", 0);
    }

    public static void sendCommandToSsrm(String command, String value) {
        Log.d("J72tHome", "Samsung resource manager unavailable on this guest");
    }
}

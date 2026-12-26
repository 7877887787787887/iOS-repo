package com.samsung.android.util;

import android.util.Log;

public final class SemLog {
    private SemLog() {}
    public static int d(String tag, String message) { return Log.d(tag, message); }
    public static int i(String tag, String message) { return Log.i(tag, message); }
    public static int e(String tag, String message) { return Log.e(tag, message); }
    public static int e(String tag, String message, Throwable cause) {
        return Log.e(tag, message, cause);
    }
}

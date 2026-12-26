package com.samsung.android.os;

import android.content.Context;
import android.hardware.display.DisplayManager;
import android.os.Handler;
import android.os.Looper;
import android.os.PerformanceHintManager;
import android.os.Process;
import android.os.SystemClock;
import android.util.Log;
import android.view.Display;

/**
 * Maps paired acquire/release calls to bounded Android performance sessions.
 * The VM has no Samsung resource IDs, frequency table or vendor hint service.
 */
public final class SemDvfsManager {
    private static final String TAG = "J72tHome";
    private static final int MAX_WINDOW_MS = 1000;
    private final PerformanceHintManager hints;
    private final Display display;
    private final Handler handler = new Handler(Looper.getMainLooper());
    private PerformanceHintManager.Session session;
    private Runnable expiration;
    private long started;
    private int thread;
    private int deadline;

    public static SemDvfsManager createInstance(Context context, String tag) {
        return new SemDvfsManager(context);
    }

    private SemDvfsManager(Context context) {
        hints = context.getSystemService(PerformanceHintManager.class);
        DisplayManager displays = context.getSystemService(DisplayManager.class);
        display = displays == null ? null : displays.getDisplay(Display.DEFAULT_DISPLAY);
        Log.i(TAG, "Performance manager initialized, Android hint service present=" + (hints != null));
    }

    public boolean checkHintSupported(int hint) { return false; }

    public void setHint(int hint) {
        // Samsung hint numbers have no public Android mapping.
        Log.d(TAG, "Vendor performance hint unavailable");
    }

    public int[] getSupportedFrequency(int resource, int level) {
        // Android hint sessions do not enumerate vendor clock levels.
        return new int[0];
    }

    public void acquire() { acquire(MAX_WINDOW_MS); }
    public void acquire(String label) { acquire(); }

    public synchronized void acquire(int milliseconds) {
        closeSession(false);
        if (hints == null || display == null || !display.isValid()) return;
        float hz = display.getRefreshRate();
        if (hz <= 0 || !Float.isFinite(hz)) return;
        thread = Process.myTid();
        deadline = milliseconds > 0 ? Math.min(milliseconds, MAX_WINDOW_MS) : MAX_WINDOW_MS;
        try {
            session = hints.createHintSession(new int[] {thread}, Math.round(1_000_000_000d / hz));
        } catch (SecurityException | IllegalArgumentException | IllegalStateException e) {
            Log.w(TAG, "Android rejected the performance session", e);
            return;
        }
        if (session == null) return;
        started = SystemClock.elapsedRealtimeNanos();
        PerformanceHintManager.Session current = session;
        expiration = () -> {
            synchronized (SemDvfsManager.this) {
                if (session == current) closeSession(false);
            }
        };
        if (!handler.postDelayed(expiration, deadline)) closeSession(false);
    }

    public synchronized void release() { closeSession(true); }

    private void closeSession(boolean completed) {
        if (session == null) return;
        handler.removeCallbacks(expiration);
        PerformanceHintManager.Session current = session;
        session = null;
        expiration = null;
        long duration = SystemClock.elapsedRealtimeNanos() - started;
        try (PerformanceHintManager.Session active = current) {
            if (completed && Process.myTid() == thread && duration > 0
                    && duration <= deadline * 1_000_000L) {
                active.reportActualWorkDuration(duration);
            }
        } catch (IllegalArgumentException | IllegalStateException e) {
            Log.w(TAG, "Android rejected the performance sample", e);
        }
    }
}

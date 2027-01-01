package org.j72t.vmhardwareprobe;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.hardware.HardwareBuffer;
import android.os.Process;
import android.util.Log;

/** Disposable VM-only test; it never presents a frame or accesses the iPad. */
public final class J72AppHardwareBufferProbe extends BroadcastReceiver {
    private static final String TAG = "J72AppBuffer";

    @Override public void onReceive(Context context, Intent intent) {
        if (intent == null || !Intent.ACTION_BOOT_COMPLETED.equals(intent.getAction())) return;
        try {
            long usage = HardwareBuffer.USAGE_GPU_SAMPLED_IMAGE | HardwareBuffer.USAGE_GPU_COLOR_OUTPUT;
            int[] formats = {HardwareBuffer.RGBA_8888, HardwareBuffer.RGBX_8888};
            for (int format : formats) {
                try (HardwareBuffer buffer = HardwareBuffer.create(128, 128, format, 1, usage)) {
                    if (buffer == null || buffer.getWidth() != 128 || buffer.getHeight() != 128
                            || buffer.getLayers() != 1 || buffer.getFormat() != format
                            || (buffer.getUsage() & usage) != usage) {
                        throw new IllegalStateException("Wrong buffer description");
                    }
                }
            }
            Log.i(TAG, "PASS real RGBA and RGBX hardware buffers uid=" + Process.myUid());
        } catch (RuntimeException error) {
            Log.e(TAG, "FAIL hardware-buffer allocation", error);
        }
    }
}

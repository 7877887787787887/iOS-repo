package org.j72t.vmhardwareprobe;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.hardware.HardwareBuffer;
import android.opengl.EGL14;
import android.opengl.EGLConfig;
import android.opengl.EGLContext;
import android.opengl.EGLDisplay;
import android.opengl.EGLSurface;
import android.opengl.GLES20;
import android.os.Process;
import android.util.Log;
import java.nio.ByteBuffer;

/** Disposable VM-only test; it never presents a frame or accesses the iPad. */
public final class J72AppHardwareBufferProbe extends BroadcastReceiver {
    private static final String TAG = "J72AppBuffer";
    private static native int testHardwareBufferEgl(int format, int width, int height, boolean gpuOnly);
    private static native int testPvrMapperBridge();
    private static native int testYuvPlanes();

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
            for (int format : new int[]{HardwareBuffer.RGBA_FP16, HardwareBuffer.RGBA_1010102}) {
                try (HardwareBuffer buffer = HardwareBuffer.create(128, 128, format, 1, usage)) {
                    if (buffer == null || buffer.getWidth() != 128 || buffer.getHeight() != 128
                            || buffer.getLayers() != 1 || buffer.getFormat() != format
                            || (buffer.getUsage() & usage) != usage)
                        throw new IllegalStateException("Wrong high-precision buffer description");
                    Log.i("J72AppLayers", "PASS allocate format=" + format + " uid=" + Process.myUid());
                } catch (RuntimeException unavailable) {
                    Log.w("J72AppLayers", "FAIL allocate format=" + format + " uid=" + Process.myUid(), unavailable);
                }
            }
            checkGles();
        } catch (RuntimeException error) {
            Log.e(TAG, "FAIL hardware-buffer or GLES check", error);
        }
    }

    private static void checkGles() {
        EGLDisplay display = EGL14.eglGetDisplay(EGL14.EGL_DEFAULT_DISPLAY);
        if (display == EGL14.EGL_NO_DISPLAY) throw new IllegalStateException("No EGL display");
        EGLContext context = EGL14.EGL_NO_CONTEXT;
        EGLSurface surface = EGL14.EGL_NO_SURFACE;
        try {
            int[] version = new int[2];
            if (!EGL14.eglInitialize(display, version, 0, version, 1))
                throw new IllegalStateException("EGL initialize failed");
            int[] attrs = {EGL14.EGL_RENDERABLE_TYPE, EGL14.EGL_OPENGL_ES2_BIT,
                    EGL14.EGL_SURFACE_TYPE, EGL14.EGL_PBUFFER_BIT,
                    EGL14.EGL_RED_SIZE, 8, EGL14.EGL_GREEN_SIZE, 8,
                    EGL14.EGL_BLUE_SIZE, 8, EGL14.EGL_ALPHA_SIZE, 8, EGL14.EGL_NONE};
            EGLConfig[] configs = new EGLConfig[1];
            int[] count = new int[1];
            if (!EGL14.eglChooseConfig(display, attrs, 0, configs, 0, 1, count, 0) || count[0] < 1)
                throw new IllegalStateException("No EGL config");
            context = EGL14.eglCreateContext(display, configs[0], EGL14.EGL_NO_CONTEXT,
                    new int[]{EGL14.EGL_CONTEXT_CLIENT_VERSION, 2, EGL14.EGL_NONE}, 0);
            surface = EGL14.eglCreatePbufferSurface(display, configs[0],
                    new int[]{EGL14.EGL_WIDTH, 1, EGL14.EGL_HEIGHT, 1, EGL14.EGL_NONE}, 0);
            if (context == EGL14.EGL_NO_CONTEXT || surface == EGL14.EGL_NO_SURFACE
                    || !EGL14.eglMakeCurrent(display, surface, surface, context))
                throw new IllegalStateException("EGL context failed");
            String extensions = GLES20.glGetString(GLES20.GL_EXTENSIONS);
            String renderer = GLES20.glGetString(GLES20.GL_RENDERER);
            if (extensions == null || renderer == null) throw new IllegalStateException("Missing GL strings");
            boolean ext = (" " + extensions + " ").contains(" GL_EXT_texture_format_BGRA8888 ");
            boolean apple = (" " + extensions + " ").contains(" GL_APPLE_texture_format_BGRA8888 ");
            GLES20.glClearColor(0.25f, 0.5f, 0.75f, 1f);
            GLES20.glClear(GLES20.GL_COLOR_BUFFER_BIT);
            ByteBuffer pixel = ByteBuffer.allocateDirect(4);
            GLES20.glReadPixels(0, 0, 1, 1, GLES20.GL_RGBA, GLES20.GL_UNSIGNED_BYTE, pixel);
            if (GLES20.glGetError() != GLES20.GL_NO_ERROR || (pixel.get(0) & 255) != 64
                    || (pixel.get(1) & 255) != 128 || Math.abs((pixel.get(2) & 255) - 191) > 1
                    || (pixel.get(3) & 255) != 255) throw new IllegalStateException("Wrong GL pixel");
            Log.i("J72AppGles", "PASS pbuffer RGBA pixel ext_bgra=" + ext + " apple_bgra=" + apple
                    + " uid=" + Process.myUid());
            Log.i("J72AppGles", "renderer=" + renderer);
            if (ext) checkBgraTexture();
            else Log.w("J72AppGles", "SKIP BGRA texture: EXT_texture_format_BGRA8888 unavailable");
            try {
                System.loadLibrary("j72tahb");
                int yuvStatus = testYuvPlanes();
                if (yuvStatus == 0)
                    Log.i("J72AppYuv", "PASS flexible YUV three-plane CPU readback uid=" + Process.myUid());
                else
                    Log.w("J72AppYuv", "FAIL flexible YUV stage=" + yuvStatus + " uid=" + Process.myUid());
                int status = testHardwareBufferEgl(HardwareBuffer.RGBA_8888, 1, 1, false);
                if (status != 0) throw new IllegalStateException("HardwareBuffer EGL stage " + status);
                Log.i("J72AppGles", "PASS HardwareBuffer EGL RGBA readback uid=" + Process.myUid());
                // Android's platform-private B8G8R8A8 format has value 5.
                status = testHardwareBufferEgl(5, 1, 1, false);
                if (status != 0) throw new IllegalStateException("BGRA HardwareBuffer EGL stage " + status);
                Log.i("J72AppGles", "PASS HardwareBuffer EGL BGRA readback uid=" + Process.myUid());
                int[][] sizes = {{1536, 48}, {1233, 48}, {1536, 2048}};
                for (int[] size : sizes) {
                    for (int format : new int[]{HardwareBuffer.RGBA_8888, 5}) {
                        status = testHardwareBufferEgl(format, size[0], size[1], false);
                        if (status != 0) throw new IllegalStateException("HardwareBuffer " + format + " "
                                + size[0] + "x" + size[1] + " EGL stage " + status);
                        Log.i("J72AppGles", "PASS HardwareBuffer EGL format=" + format + " size="
                                + size[0] + "x" + size[1] + " four-corner readback uid=" + Process.myUid());
                        status = testHardwareBufferEgl(format, size[0], size[1], true);
                        if (status != 0) throw new IllegalStateException("GPU-only HardwareBuffer " + format + " "
                                + size[0] + "x" + size[1] + " EGL stage " + status);
                        Log.i("J72AppGles", "PASS GPU-only EGL format=" + format + " size="
                                + size[0] + "x" + size[1] + " four-corner readback uid=" + Process.myUid());
                    }
                }
                for (int format : new int[]{HardwareBuffer.RGBA_FP16, HardwareBuffer.RGBA_1010102}) {
                    status = testHardwareBufferEgl(format, 128, 128, false);
                    if (status == 0)
                        Log.i("J72AppLayers", "PASS EGL pixels format=" + format + " uid=" + Process.myUid());
                    else
                        Log.w("J72AppLayers", "FAIL EGL pixels format=" + format + " stage=" + status + " uid=" + Process.myUid());
                }
                status = testPvrMapperBridge();
                if (status == 0) {
                    Log.i("J72AppPvrBridge", "PASS app ICD mapper lookup valid and wrong-pitch rejected uid=" + Process.myUid());
                    Log.i("J72AppPvrImport", "PASS app ICD real AHB import with simulated winsys uid=" + Process.myUid());
                } else {
                    Log.w("J72AppPvrBridge", "UNAVAILABLE app ICD mapper lookup stage=" + status + " uid=" + Process.myUid());
                }
            } catch (UnsatisfiedLinkError missing) {
                Log.w("J72AppGles", "SKIP HardwareBuffer EGL probe: native library unavailable", missing);
            }
        } finally {
            EGL14.eglMakeCurrent(display, EGL14.EGL_NO_SURFACE, EGL14.EGL_NO_SURFACE, EGL14.EGL_NO_CONTEXT);
            if (surface != EGL14.EGL_NO_SURFACE) EGL14.eglDestroySurface(display, surface);
            if (context != EGL14.EGL_NO_CONTEXT) EGL14.eglDestroyContext(display, context);
            EGL14.eglTerminate(display);
        }
    }

    private static void checkBgraTexture() {
        final int glBgraExt = 0x80e1;
        int[] texture = new int[1];
        int[] framebuffer = new int[1];
        try {
            GLES20.glGenTextures(1, texture, 0);
            GLES20.glBindTexture(GLES20.GL_TEXTURE_2D, texture[0]);
            GLES20.glTexParameteri(GLES20.GL_TEXTURE_2D, GLES20.GL_TEXTURE_MIN_FILTER, GLES20.GL_NEAREST);
            GLES20.glTexParameteri(GLES20.GL_TEXTURE_2D, GLES20.GL_TEXTURE_MAG_FILTER, GLES20.GL_NEAREST);
            ByteBuffer bgra = ByteBuffer.allocateDirect(4);
            bgra.put((byte) 191).put((byte) 128).put((byte) 64).put((byte) 255).position(0);
            GLES20.glTexImage2D(GLES20.GL_TEXTURE_2D, 0, glBgraExt, 1, 1, 0, glBgraExt,
                    GLES20.GL_UNSIGNED_BYTE, bgra);
            GLES20.glGenFramebuffers(1, framebuffer, 0);
            GLES20.glBindFramebuffer(GLES20.GL_FRAMEBUFFER, framebuffer[0]);
            GLES20.glFramebufferTexture2D(GLES20.GL_FRAMEBUFFER, GLES20.GL_COLOR_ATTACHMENT0,
                    GLES20.GL_TEXTURE_2D, texture[0], 0);
            if (GLES20.glCheckFramebufferStatus(GLES20.GL_FRAMEBUFFER) != GLES20.GL_FRAMEBUFFER_COMPLETE
                    || GLES20.glGetError() != GLES20.GL_NO_ERROR)
                throw new IllegalStateException("BGRA framebuffer unsupported");
            ByteBuffer rgba = ByteBuffer.allocateDirect(4);
            GLES20.glReadPixels(0, 0, 1, 1, GLES20.GL_RGBA, GLES20.GL_UNSIGNED_BYTE, rgba);
            if (GLES20.glGetError() != GLES20.GL_NO_ERROR || (rgba.get(0) & 255) != 64
                    || (rgba.get(1) & 255) != 128 || (rgba.get(2) & 255) != 191
                    || (rgba.get(3) & 255) != 255) throw new IllegalStateException("Wrong BGRA pixel");
            Log.i("J72AppGles", "PASS BGRA texture RGBA readback uid=" + Process.myUid());
        } finally {
            GLES20.glBindFramebuffer(GLES20.GL_FRAMEBUFFER, 0);
            if (framebuffer[0] != 0) GLES20.glDeleteFramebuffers(1, framebuffer, 0);
            if (texture[0] != 0) GLES20.glDeleteTextures(1, texture, 0);
        }
    }
}

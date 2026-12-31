import android.hardware.HardwareBuffer;
import android.media.Image;
import android.media.ImageReader;
import android.opengl.EGLConfig;
import android.opengl.EGLContext;
import android.opengl.EGLDisplay;
import android.opengl.EGLSurface;
import android.util.Log;
import android.view.Surface;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import static android.hardware.HardwareBuffer.*;
import static android.opengl.EGL14.*;
import static android.opengl.GLES30.*;

// Test actual Android window buffers. Nothing is attached to the display.
public final class H4LayerProbe {
    private static final int W = 64, H = 32;
    private static final long USAGE = USAGE_GPU_SAMPLED_IMAGE | USAGE_GPU_COLOR_OUTPUT |
            USAGE_COMPOSER_OVERLAY;
    private static final String TAG = "J72Layers";
    // EGL_EXT_pixel_format_float. EGL otherwise chooses only fixed-point configs.
    private static final int COMPONENT_TYPE = 0x3339;
    private static final int FIXED = 0x333a, FLOAT = 0x333b;

    private static void require(boolean ok, String what) {
        if (!ok) throw new IllegalStateException(what + " EGL=" + eglGetError());
    }

    private static EGLConfig config(EGLDisplay display, int format, int bits, int alpha) {
        int[] attributes = {
            EGL_SURFACE_TYPE, EGL_WINDOW_BIT, EGL_RENDERABLE_TYPE, EGL_OPENGL_ES2_BIT,
            EGL_RED_SIZE, bits, EGL_GREEN_SIZE, bits, EGL_BLUE_SIZE, bits,
            EGL_ALPHA_SIZE, alpha, EGL_STENCIL_SIZE, 8, EGL_DEPTH_SIZE, 0,
            COMPONENT_TYPE, format == RGBA_FP16 ? FLOAT : FIXED, EGL_NONE
        };
        int[] count = new int[1];
        EGLConfig[] choices = new EGLConfig[128];
        require(eglChooseConfig(display, attributes, 0, choices, 0, choices.length, count, 0),
                "choose " + format);
        // EGL channel sizes are minima. Require the exact Android native format.
        int[] id = new int[1];
        for (int i = 0; i < count[0]; i++) {
            require(eglGetConfigAttrib(display, choices[i], EGL_NATIVE_VISUAL_ID, id, 0), "visual");
            if (id[0] == format) return choices[i];
        }
        throw new IllegalStateException("No matching visual " + format + " of " + count[0]);
    }

    private static void checkPixel(int format, int x, int y, boolean right) {
        ByteBuffer pixel = ByteBuffer.allocateDirect(16).order(ByteOrder.nativeOrder());
        int type = format == RGBA_FP16 ? GL_FLOAT :
                format == RGBA_1010102 ? GL_UNSIGNED_INT_2_10_10_10_REV : GL_UNSIGNED_BYTE;
        glReadPixels(x, y, 1, 1, GL_RGBA, type, pixel);
        int error = glGetError();
        require(error == GL_NO_ERROR, "read format " + format + " GL=" + error);
        // Values distinguish 10-bit and floating point surfaces from an 8-bit fallback.
        if (format == RGBA_FP16) {
            require(pixel.getFloat(0) == (right ? .75f : .125f) && pixel.getFloat(4) == .5f
                    && pixel.getFloat(8) == (right ? .125f : .75f) && pixel.getFloat(12) == 1f,
                    "FP16 pixel " + pixel.getFloat(0));
        } else if (format == RGBA_1010102) {
            int packed = pixel.getInt(0);
            require((packed & 1023) == (right ? 767 : 128) && ((packed >>> 10) & 1023) == 512
                    && ((packed >>> 20) & 1023) == (right ? 128 : 767) && (packed >>> 30) == 3,
                    "RGB10_A2 pixel " + Integer.toHexString(packed));
        } else {
            require((pixel.get(0) & 255) == (right ? 191 : 32) && (pixel.get(1) & 255) == 128
                    && (pixel.get(2) & 255) == (right ? 32 : 191) && (pixel.get(3) & 255) == 255,
                    "RGBA8 pixel " + Integer.toHexString(pixel.getInt(0)));
        }
    }

    private static void render(EGLDisplay display, EGLConfig config, int format, ImageReader reader) {
        Surface queue = reader.getSurface();
        EGLSurface surface = eglCreateWindowSurface(display, config, queue, new int[]{EGL_NONE}, 0);
        require(surface != null && !EGL_NO_SURFACE.equals(surface), "create surface " + format);
        try {
            EGLContext context = eglCreateContext(display, config, EGL_NO_CONTEXT,
                    new int[]{EGL_CONTEXT_CLIENT_VERSION, 3, EGL_NONE}, 0);
            require(context != null && !EGL_NO_CONTEXT.equals(context), "create ES3 context");
            try {
                require(eglMakeCurrent(display, surface, surface, context), "make current");
                String renderer = glGetString(GL_RENDERER);
                require(renderer != null && renderer.contains("SwiftShader"), "renderer " + renderer);
                glDisable(GL_DITHER);
                glClearColor(.125f, .5f, .75f, 1f);
                glClear(GL_COLOR_BUFFER_BIT);
                glEnable(GL_SCISSOR_TEST);
                glScissor(W / 2, 0, W / 2, H);
                glClearColor(.75f, .5f, .125f, 1f);
                glClear(GL_COLOR_BUFFER_BIT);
                checkPixel(format, 0, 0, false);
                checkPixel(format, W - 1, H - 1, true);
                require(eglSwapBuffers(display, surface), "queue");
                try (Image frame = reader.acquireNextImage()) {
                    require(frame != null, "missing frame");
                    try (HardwareBuffer buffer = frame.getHardwareBuffer()) {
                        require(buffer != null && buffer.getFormat() == format && buffer.getWidth() == W
                                && buffer.getHeight() == H && buffer.getLayers() == 1
                                && (buffer.getUsage() & USAGE) == USAGE, "queued buffer " + format);
                    }
                }
            } finally {
                require(eglMakeCurrent(display, EGL_NO_SURFACE, EGL_NO_SURFACE, EGL_NO_CONTEXT), "detach");
                require(eglDestroyContext(display, context), "destroy context");
            }
        } finally {
            require(eglDestroySurface(display, surface), "destroy surface");
        }
    }

    private static void test(EGLDisplay display, int format, int bits, int alpha, String name) {
        require(HardwareBuffer.isSupported(1, 1, format, 1, USAGE), name + " query");
        EGLConfig config = config(display, format, bits, alpha);
        try (ImageReader reader = new ImageReader.Builder(W, H)
                .setDefaultHardwareBufferFormat(format).setMaxImages(2)
                .setUsage(USAGE_GPU_SAMPLED_IMAGE | USAGE_COMPOSER_OVERLAY).build()) {
            render(display, config, format, reader);
        }
        Log.i(TAG, name + " 64x32 pixels=2 queued=1 SwiftShader");
    }

    public static void main(String[] args) throws Exception {
        H4VideoProbe.main(args);
        Log.i(TAG, "begin windows");
        try {
            EGLDisplay display = eglGetDisplay(EGL_DEFAULT_DISPLAY);
            require(eglInitialize(display, null, 0, null, 0), "initialize");
            try {
                test(display, RGBA_8888, 8, 8, "RGBA8");
                test(display, RGBA_1010102, 10, 2, "RGB10_A2");
                test(display, RGBA_FP16, 16, 16, "FP16");
            } finally {
                require(eglTerminate(display), "terminate");
                require(eglReleaseThread(), "release");
            }
        } catch (Throwable error) {
            Log.e(TAG, "window test failed", error);
            throw error;
        }
        Log.i(TAG, "windows released");
    }
}

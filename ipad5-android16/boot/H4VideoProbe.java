import android.graphics.ImageFormat;
import android.media.Image;
import android.media.MediaCodec;
import android.media.MediaCodecInfo;
import android.media.MediaFormat;
import android.os.SystemClock;
import android.util.Base64;
import android.util.Log;
import java.nio.ByteBuffer;

public final class H4VideoProbe {
    // Original 64x64 YUV420 frames. Cb=96, Cr=160, Y=32,128,224 in order.
    // Each independent libx265 IDR uses the same VPS, SPS and PPS.
    static final String HEAD = "AAAAAUABDAH//wFgAAADAJAAAAMAAAMAHroCQAAAAAFCAQEBYAAAAwCQAAADAAADAB6gIIEFlukpMLmgIAAAAwAgAAADAyEAAAABRAHAcYES";
    static final String[] PICTURES = {
        "AAAAASgBrBng7JGb/1XHf//8CP/IfT/CQc12QX8=",
        "AAAAASgBrBng7Nn//8up/Q/aueAdZFHb8A==",
        "AAAAASgBrBng7JFD/1XHf//8CP/IfT/CQc12QX8="
    };

    private static void check(Image image, int frame) {
        if (image == null || image.getFormat() != ImageFormat.YUV_420_888 ||
                image.getWidth() != 64 || image.getHeight() != 64 || image.getPlanes().length != 3)
            throw new IllegalStateException("Expected 64x64 YUV");
        for (int p = 0; p < 3; p++) {
            int edge = p == 0 ? 64 : 32;
            int expected = p == 0 ? 32 + frame * 96 : p == 1 ? 96 : 160;
            Image.Plane plane = image.getPlanes()[p];
            ByteBuffer data = plane.getBuffer();
            for (int y = 0; y < edge; y++) {
                for (int x = 0; x < edge; x++) {
                    int offset = data.position() + y * plane.getRowStride() + x * plane.getPixelStride();
                    int sample = data.get(offset) & 255;
                    if (sample != expected) throw new IllegalStateException(
                            "Bad frame=" + frame + " plane=" + p + " value=" + sample);
                }
            }
        }
    }

    private static void decode(MediaCodec codec) {
        MediaFormat format = MediaFormat.createVideoFormat("video/hevc", 64, 64);
        format.setByteBuffer("csd-0", ByteBuffer.wrap(Base64.decode(HEAD, Base64.DEFAULT)));
        format.setInteger(MediaFormat.KEY_COLOR_FORMAT,
                MediaCodecInfo.CodecCapabilities.COLOR_FormatYUV420Flexible);
        codec.configure(format, null, null, 0);
        codec.start();
        int sent = 0, got = 0;
        MediaCodec.BufferInfo info = new MediaCodec.BufferInfo();
        long start = SystemClock.elapsedRealtime();
        while (SystemClock.elapsedRealtime() - start < 8000) {
            if (sent <= PICTURES.length) {
                int slot = codec.dequeueInputBuffer(10000);
                if (slot >= 0) {
                    boolean done = sent == PICTURES.length;
                    byte[] bytes = done ? new byte[0] : Base64.decode(PICTURES[sent], Base64.DEFAULT);
                    ByteBuffer buf = codec.getInputBuffer(slot);
                    buf.clear();
                    buf.put(bytes);
                    codec.queueInputBuffer(slot, 0, bytes.length, 1000000L + sent * 40000L,
                            done ? MediaCodec.BUFFER_FLAG_END_OF_STREAM : 0);
                    sent++;
                }
            }
            int index = codec.dequeueOutputBuffer(info, 10000);
            if (index < 0) continue;
            try {
                if (info.size > 0) {
                    if (got >= PICTURES.length || info.presentationTimeUs != 1000000L + got * 40000L)
                        throw new IllegalStateException("Unexpected presentation time");
                    try (Image frame = codec.getOutputImage(index)) {
                        check(frame, got);
                    }
                    got++;
                }
            } finally {
                codec.releaseOutputBuffer(index, false);
            }
            if ((info.flags & MediaCodec.BUFFER_FLAG_END_OF_STREAM) != 0) {
                if (got != 3 || sent != 4) throw new IllegalStateException("Incomplete stream");
                codec.stop();
                return;
            }
        }
        throw new IllegalStateException("HEVC timeout");
    }

    // On this paired Android build JMediaCodec stops its own looper on
    // kWhatAsyncReleaseComplete. Keep this short-lived app_process alive
    // until that exact attached thread has exited. Never stop it ourselves.
    private static Thread codecLooper() {
        Thread found = null;
        for (Thread thread : Thread.getAllStackTraces().keySet()) {
            if ("MediaCodec_looper".equals(thread.getName()) && thread.isAlive()) {
                if (found != null) throw new IllegalStateException("Multiple codec loopers");
                found = thread;
            }
        }
        return found;
    }

    private static void releaseAndWait(MediaCodec codec) throws InterruptedException {
        Thread looper;
        try {
            looper = codecLooper();
            if (looper == null) throw new IllegalStateException("Missing codec looper");
        } finally {
            codec.release();
        }
        looper.join(3000);
        if (looper.isAlive() || codecLooper() != null)
            throw new IllegalStateException("Codec looper still running");
    }

    public static void main(String[] args) throws Exception {
        if (args.length != 1 || !"j72t-vm-hevc".equals(args[0])) throw new IllegalArgumentException();
        Log.i("J72Video", "begin software HEVC");
        try {
            if (codecLooper() != null) throw new IllegalStateException("Existing codec looper");
            MediaCodec codec = MediaCodec.createByCodecName("c2.android.hevc.decoder");
            try {
                decode(codec);
            } finally {
                releaseAndWait(codec);
            }
        } catch (Exception error) {
            Log.e("J72Video", "decode failed", error);
            throw error;
        }
        Log.i("J72Video", "HEVC frames=3 samples=18432 timestamps=3 eos=1 looper=exited");
    }
}

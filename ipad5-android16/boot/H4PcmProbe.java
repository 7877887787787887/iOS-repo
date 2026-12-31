// Verify Android can actually start and advance a silent 48 kHz stream.
import android.media.AudioAttributes;
import android.media.AudioDeviceInfo;
import android.media.AudioFormat;
import android.media.AudioTrack;
import android.media.SoundPool;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.util.Log;

public final class H4PcmProbe implements SoundPool.OnLoadCompleteListener, Runnable {
    private int decoded;
    private int result = -1;

    @Override
    public void onLoadComplete(SoundPool source, int id, int status) {
        decoded = id;
        result = status;
        Looper.myLooper().quitSafely();
    }

    @Override
    public void run() {
        Looper.myLooper().quitSafely();
    }

    // Decode the stock Android tap through SoundPool and its real codec.
    // Do not play it. The separate AudioTrack check remains digital silence.
    private void decodeTap() {
        SoundPool pool = new SoundPool.Builder().setMaxStreams(1).build();
        Handler handler = new Handler(Looper.myLooper());
        try {
            pool.setOnLoadCompleteListener(this);
            int sample = pool.load("/product/media/audio/ui/Effect_Tick.ogg", 1);
            if (sample <= 0) throw new IllegalStateException("Tap file not opened");
            handler.postDelayed(this, 5000);
            Looper.loop();
            if (sample != decoded || result != 0) {
                throw new IllegalStateException("Tap decode failed, status=" + result);
            }
            Log.i("J72SFX", "SoundPool decoded Effect_Tick.ogg");
        } finally {
            pool.release();
        }
    }

    public static void main(String[] args) {
        if (args.length != 1 || !"j72t-vm-pcm".equals(args[0])) {
            throw new IllegalArgumentException("Expected the disposable VM");
        }
        if (Looper.myLooper() == null) Looper.prepare();
        final int rate = 48000;
        final int frames = 24000;
        AudioTrack track = null;
        try {
            track = new AudioTrack.Builder()
                    .setAudioAttributes(new AudioAttributes.Builder()
                            .setUsage(AudioAttributes.USAGE_MEDIA)
                            .setContentType(AudioAttributes.CONTENT_TYPE_MUSIC).build())
                    .setAudioFormat(new AudioFormat.Builder().setSampleRate(rate)
                            .setEncoding(AudioFormat.ENCODING_PCM_16BIT)
                            .setChannelMask(AudioFormat.CHANNEL_OUT_STEREO).build())
                    .setBufferSizeInBytes(frames * 4)
                    .setTransferMode(AudioTrack.MODE_STATIC).build();
            byte[] silence = new byte[frames * 4];
            int wrote = track.write(silence, 0, silence.length);
            if (wrote != silence.length || track.getState() != AudioTrack.STATE_INITIALIZED) {
                throw new IllegalStateException("Incomplete buffer");
            }
            track.play();
            final long start = SystemClock.elapsedRealtime();
            int advanced = 0;
            boolean speaker = false;
            while (SystemClock.elapsedRealtime() - start < 3500 && advanced < frames) {
                SystemClock.sleep(25);
                AudioDeviceInfo route = track.getRoutedDevice();
                if (route != null && route.getType() == AudioDeviceInfo.TYPE_BUILTIN_SPEAKER) {
                    speaker = true;
                }
                advanced = track.getPlaybackHeadPosition();
            }
            if (!speaker || advanced != frames) {
                throw new IllegalStateException("speaker=" + speaker + " frames=" + advanced);
            }
            Log.i("J72PCM", "speaker frames=" + advanced + " rate=" + track.getSampleRate()
                    + " channels=" + track.getChannelCount());
        } catch (RuntimeException e) {
            Log.e("J72PCM", "probe failed", e);
            throw e;
        } finally {
            if (track != null) track.release();
        }
        new H4PcmProbe().decodeTap();
    }
}

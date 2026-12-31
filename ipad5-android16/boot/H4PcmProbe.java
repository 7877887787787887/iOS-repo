// Verify Android can actually start and advance a silent 48 kHz stream.
import android.media.AudioAttributes;
import android.media.AudioDeviceInfo;
import android.media.AudioFormat;
import android.media.AudioTrack;
import android.os.Looper;
import android.os.SystemClock;
import android.util.Log;

public final class H4PcmProbe {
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
    }
}

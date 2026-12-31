// VM only. Decode independently of playback and of any virtual sound card.
import android.media.SoundPool;
import android.os.Handler;
import android.os.Looper;

public final class H4TapProbe implements SoundPool.OnLoadCompleteListener, Runnable {
    private int sample;
    private int status = -1;

    @Override public void onLoadComplete(SoundPool pool, int id, int result) {
        sample = id;
        status = result;
        Looper.myLooper().quitSafely();
    }

    @Override public void run() {
        Looper.myLooper().quitSafely();
    }

    public static void main(String[] args) {
        if (args.length != 1 || !"j72t-vm-decode".equals(args[0])) {
            throw new IllegalArgumentException("Expected a VM decode test");
        }
        if (Looper.myLooper() == null) Looper.prepare();
        H4TapProbe listener = new H4TapProbe();
        SoundPool pool = new SoundPool.Builder().setMaxStreams(1).build();
        try {
            pool.setOnLoadCompleteListener(listener);
            int id = pool.load("/product/media/audio/ui/Effect_Tick.ogg", 1);
            if (id <= 0) throw new IllegalStateException("Tap unavailable");
            new Handler(Looper.myLooper()).postDelayed(listener, 5000);
            Looper.loop();
            if (listener.sample != id || listener.status != 0) {
                throw new IllegalStateException("SoundPool status " + listener.status);
            }
            System.out.println("J72T-tap-decoded");
        } finally {
            pool.release();
        }
    }
}

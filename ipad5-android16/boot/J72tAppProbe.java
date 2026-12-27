import android.os.Binder;
import android.os.IBinder;
import android.os.Parcel;
import android.system.ErrnoException;
import android.system.Os;
import android.util.Log;
import java.io.File;

/** A local Parcel exchange and a timestamped check of the app process.
 * No service registration or requests to external Binder objects.
 */
public final class J72tAppProbe extends Binder {
    private static final int TOKEN = 0x4a373274;

    @Override
    protected boolean onTransact(int code, Parcel request, Parcel reply, int flags) {
        if (code != IBinder.FIRST_CALL_TRANSACTION || request.readInt() != TOKEN) {
            return false;
        }
        reply.writeInt(TOKEN);
        return true;
    }

    public static void main(String[] args) throws Exception {
        J72tProbe.main(args);
        boolean open = false;
        File[] fds = new File("/proc/self/fd").listFiles();
        if (fds == null) throw new AssertionError("Missing private procfs");
        for (File fd : fds) {
            try {
                if ("/dev/binder".equals(Os.readlink(fd.getPath()))) open = true;
            } catch (ErrnoException transientFd) {
                // The directory handle can close between listFiles and readlink.
                if (transientFd.errno != android.system.OsConstants.ENOENT) throw transientFd;
            }
        }
        if (!open) throw new AssertionError("Missing Binder descriptor in main");
        System.out.println("PASS app_process64 has Binder open during main");
        Parcel request = Parcel.obtain();
        Parcel reply = Parcel.obtain();
        try {
            request.writeInt(TOKEN);
            if (!new J72tAppProbe().transact(IBinder.FIRST_CALL_TRANSACTION, request, reply, 0)
                    || reply.readInt() != TOKEN) {
                throw new AssertionError("Local Binder round trip");
            }
        } finally {
            request.recycle();
            reply.recycle();
        }
        Binder.flushPendingCommands();
        System.out.println("PASS local Binder Parcel exchange");
        Log.i("J72tAppProbe", "returning from main");
    }
}

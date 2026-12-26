package android.os;

import java.util.Locale;

/** Only expose device information already public in the Android SDK. */
public final class SemSystemProperties {
    private SemSystemProperties() {}

    public static String get(String key, String fallback) {
        switch (key) {
            case "ro.product.brand": return Build.BRAND;
            case "ro.product.manufacturer": return Build.MANUFACTURER;
            case "ro.product.name": return Build.PRODUCT;
            case "ro.product.model": return Build.MODEL;
            case "ro.product.device": return Build.DEVICE;
            case "ro.hardware": return Build.HARDWARE;
            case "ro.build.fingerprint": return Build.FINGERPRINT;
            case "ro.build.version.sdk": return Integer.toString(Build.VERSION.SDK_INT);
            case "ro.build.version.release": return Build.VERSION.RELEASE;
            default: return fallback;
        }
    }

    public static String get(String key) { return get(key, ""); }
    public static int getInt(String key, int fallback) {
        try {
            return Integer.parseInt(get(key));
        } catch (NumberFormatException e) {
            return fallback;
        }
    }
    public static boolean getBoolean(String key, boolean fallback) {
        String value = get(key);
        if ("true".equalsIgnoreCase(value) || "1".equals(value)) return true;
        if ("false".equalsIgnoreCase(value) || "0".equals(value)) return false;
        return fallback;
    }
    public static String getCountryCode() { return Locale.getDefault().getCountry(); }
    public static String getSalesCode() { return ""; }
}

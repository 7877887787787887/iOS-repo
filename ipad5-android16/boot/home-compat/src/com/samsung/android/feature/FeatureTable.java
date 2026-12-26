package com.samsung.android.feature;

import android.util.Log;
import android.util.Xml;
import java.io.File;
import java.io.FileInputStream;
import java.io.IOException;
import java.util.HashMap;
import java.util.Map;
import org.xmlpull.v1.XmlPullParser;
import org.xmlpull.v1.XmlPullParserException;

/** Read plain, local product feature declarations. Missing capabilities stay absent. */
public class FeatureTable {
    private final Map<String, String> values = new HashMap<>();

    FeatureTable(String file, String prefix) {
        File path = new File(file);
        if (path.isFile()) {
            try (FileInputStream data = new FileInputStream(path)) {
                XmlPullParser parser = Xml.newPullParser();
                parser.setInput(data, "UTF-8");
                while (parser.next() != XmlPullParser.END_DOCUMENT) {
                    if (parser.getEventType() == XmlPullParser.START_TAG
                            && parser.getName().startsWith(prefix)) {
                        String name = parser.getName();
                        values.put(name, parser.nextText().trim());
                    }
                }
            } catch (IOException | XmlPullParserException e) {
                values.clear();
                Log.w("J72tHome", "Unreadable feature table " + file, e);
            }
        }
        Log.i("J72tHome", "Loaded " + values.size() + " entries for " + prefix);
    }

    public final boolean getBoolean(String name) { return getBoolean(name, false); }

    public final boolean getBoolean(String name, boolean fallback) {
        String value = values.get(name);
        if ("true".equalsIgnoreCase(value) || "1".equals(value)) return true;
        if ("false".equalsIgnoreCase(value) || "0".equals(value)) return false;
        return fallback;
    }

    public final int getInt(String name) { return getInt(name, -1); }

    public final int getInt(String name, int fallback) {
        String value = values.get(name);
        if (value == null) return fallback;
        try {
            return Integer.parseInt(value);
        } catch (NumberFormatException e) {
            return fallback;
        }
    }

    public final String getString(String name) { return getString(name, ""); }
    public final String getString(String name, String fallback) {
        return values.getOrDefault(name, fallback);
    }
}

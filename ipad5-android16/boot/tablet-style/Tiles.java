package org.j72t.home;

import android.graphics.*;
import com.android.launcher3.icons.FastBitmapDrawable;
import com.android.launcher3.model.data.ItemInfoWithIcon;
import java.util.HashMap;
import java.util.Map;

/** Original glyphs for the bundled apps. Keep launch targets, text and events in Launcher3. */
final class Tiles {
    private static final Map<String,Bitmap> icons = new HashMap<>();

    static FastBitmapDrawable forApp(ItemInfoWithIcon info) {
        if (info.itemType != 0 || !android.os.Process.myUserHandle().equals(info.user)
                || info.isDisabled() || (info.runtimeStatusFlags & 0x4c00) != 0) return null;
        String pkg = info.getTargetPackage();
        if (pkg == null) return null;
        Bitmap icon;
        synchronized (icons) {
            icon = icons.get(pkg);
            if (icon == null) {
                icon = make(pkg);
                if (icon == null) return null;
                icons.put(pkg, icon);
            }
        }
        return new FastBitmapDrawable(icon);
    }

    private static Bitmap make(String pkg) {
        int light, dark;
        switch (pkg) {
            case "com.android.contacts": light=0xffffbf50; dark=0xffff721d; break;
            case "com.android.deskclock": light=0xff9a86ff; dark=0xff6145e8; break;
            case "com.android.documentsui": light=0xffffc739; dark=0xffff8a0a; break;
            case "com.android.settings": light=0xff98a7bc; dark=0xff526782; break;
            case "com.android.calendar": light=0xff4adb95; dark=0xff10a365; break;
            case "com.android.gallery3d": light=0xffff7089; dark=0xffec2351; break;
            case "com.android.quicksearchbox": light=0xff53c2ff; dark=0xff2674f4; break;
            case "com.android.camera2": light=0xfff98dc1; dark=0xffd83489; break;
            case "org.chromium.webview_shell":
            case "com.android.webview.shell": light=0xff7e85ff; dark=0xff3938d6; break;
            default: return null;
        }
        Bitmap bitmap=Bitmap.createBitmap(144,144,Bitmap.Config.ARGB_8888);
        Canvas c=new Canvas(bitmap);
        c.scale(1.44f,1.44f);
        Paint p=new Paint(Paint.ANTI_ALIAS_FLAG);
        p.setShader(new LinearGradient(25,1,65,99,light,dark,Shader.TileMode.CLAMP));
        Path tile=new Path();
        tile.moveTo(50,2);
        tile.cubicTo(86,2,98,14,98,50);
        tile.cubicTo(98,86,86,98,50,98);
        tile.cubicTo(14,98,2,86,2,50);
        tile.cubicTo(2,14,14,2,50,2);
        c.drawPath(tile,p);
        p.setShader(null);
        p.setColor(Color.WHITE);
        p.setStrokeCap(Paint.Cap.ROUND);
        switch(pkg) {
            case "com.android.contacts":
                c.drawCircle(50,36,14,p);
                c.drawRoundRect(23,54,77,76,11,11,p);
                break;
            case "com.android.deskclock":
                c.drawCircle(50,50,32,p);
                p.setColor(0xff251d5c); p.setStrokeWidth(6);
                c.drawLine(50,50,50,30,p); c.drawLine(50,50,65,58,p);
                p.setColor(0xffed5280); c.drawCircle(50,50,4,p);
                break;
            case "com.android.documentsui":
                c.drawRoundRect(18,26,48,57,7,7,p);
                c.drawRoundRect(18,34,82,74,8,8,p);
                p.setColor(0xffffefd0); c.drawRoundRect(18,41,82,74,8,8,p);
                break;
            case "com.android.settings":
                for(int i=0;i<8;i++) {
                    c.drawRoundRect(44,17,56,35,3,3,p);
                    c.rotate(45,50,50);
                }
                c.drawCircle(50,50,26,p);
                p.setColor(dark); c.drawCircle(50,50,15,p);
                p.setColor(0xff92a4bc); c.drawCircle(50,50,10,p);
                break;
            case "com.android.calendar":
                c.drawRoundRect(19,24,81,78,9,9,p);
                p.setColor(0xff138652); p.setStrokeWidth(6);
                c.drawLine(34,21,34,32,p); c.drawLine(66,21,66,32,p);
                for(int y=44;y<=65;y+=11) for(int x=35;x<=65;x+=15) c.drawCircle(x,y,3.5f,p);
                break;
            case "com.android.gallery3d":
                for(int i=0;i<8;i++) {
                    c.drawOval(43,17,57,46,p);
                    c.rotate(45,50,50);
                }
                p.setColor(0xffffcc58); c.drawCircle(50,50,7,p);
                break;
            case "com.android.quicksearchbox":
                p.setStyle(Paint.Style.STROKE); p.setStrokeWidth(9);
                c.drawCircle(44,44,21,p); c.drawLine(60,60,76,76,p);
                break;
            case "com.android.camera2":
                c.drawRoundRect(18,32,82,76,10,10,p); c.drawRoundRect(34,24,62,43,6,6,p);
                p.setColor(0xff523658); c.drawCircle(50,54,17,p);
                p.setColor(0xff9370df); c.drawCircle(50,54,11,p);
                p.setColor(Color.WHITE); c.drawCircle(46,50,4,p);
                break;
            default:
                c.rotate(-32,50,50);
                c.drawCircle(50,50,25,p);
                p.setStyle(Paint.Style.STROKE); p.setStrokeWidth(6);
                c.drawOval(13,41,87,59,p);
                p.setStrokeWidth(4); p.setColor(dark); c.drawArc(14,41,86,60,35,110,false,p);
        }
        return bitmap;
    }
}

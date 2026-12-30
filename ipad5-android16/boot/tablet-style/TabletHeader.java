package org.j72t.home;

import android.content.Context;
import android.content.Intent;
import android.graphics.*;
import android.graphics.drawable.*;
import android.util.AttributeSet;
import android.view.*;
import android.widget.*;

/** A native first-row widget for the AOSP tablet workspace. */
public final class TabletHeader extends LinearLayout {
    private final float density;
    private final LinearLayout timeGroup;
    private final TextClock clock;
    private final TextClock date;
    private final TextView search;

    public TabletHeader(Context context, AttributeSet attributes) {
        super(context, attributes);
        density = getResources().getDisplayMetrics().density;
        setOrientation(HORIZONTAL);
        setGravity(Gravity.CENTER_VERTICAL);
        setPadding(dp(8), 0, dp(8), 0);
        timeGroup = new LinearLayout(context);
        timeGroup.setOrientation(VERTICAL);
        timeGroup.setGravity(Gravity.CENTER_VERTICAL);
        clock = makeClock("h:mm", "HH:mm", 54);
        clock.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        clock.setLetterSpacing(-.045f);
        date = makeClock("EEEE, MMM d", "EEEE, MMM d", 16);
        date.setPadding(dp(2), 0, 0, 0);
        timeGroup.addView(clock);
        timeGroup.addView(date);
        addView(timeGroup, new LayoutParams(0, LayoutParams.MATCH_PARENT, 1));
        open(timeGroup, "com.android.deskclock");
        search = new TextView(context);
        search.setText(android.R.string.search_go);
        search.setTextSize(16);
        search.setTextColor(0xff303653);
        search.setGravity(Gravity.CENTER_VERTICAL);
        search.setSingleLine(true);
        search.setPadding(dp(20), 0, dp(18), 0);
        search.setCompoundDrawablesRelativeWithIntrinsicBounds(new Lens(dp(22)), null, null, null);
        search.setCompoundDrawablePadding(dp(12));
        GradientDrawable pill = new GradientDrawable();
        pill.setColor(0xecffffff);
        pill.setCornerRadius(dp(32));
        pill.setStroke(dp(1), 0x85ffffff);
        search.setBackground(new RippleDrawable(android.content.res.ColorStateList.valueOf(0x284687ff), pill, null));
        addView(search, new LayoutParams(0, dp(52), 1.45f));
        open(search, "com.android.quicksearchbox");
    }

    private int dp(int n) { return Math.round(n * density); }

    private TextClock makeClock(String twelve, String full, float size) {
        TextClock text = new TextClock(getContext());
        text.setFormat12Hour(twelve);
        text.setFormat24Hour(full);
        text.setTextColor(Color.WHITE);
        text.setTextSize(size);
        text.setSingleLine(true);
        text.setIncludeFontPadding(false);
        text.setShadowLayer(dp(4), 0, dp(1), 0x44273b70);
        return text;
    }

    private void open(View view, String pkg) {
        view.setOnClickListener(v -> {
            Intent launch = getContext().getPackageManager().getLaunchIntentForPackage(pkg);
            if (launch != null) {
                try { getContext().startActivity(launch); }
                catch (android.content.ActivityNotFoundException | SecurityException ignored) {
                    // Package may be disabled while Launcher3 is visible.
                    v.setEnabled(false);
                }
            }
        });
    }

    @Override protected void onMeasure(int widthSpec, int heightSpec) {
        int h = MeasureSpec.getSize(heightSpec);
        float scale = getResources().getConfiguration().fontScale;
        float size = Math.min(dp(56) * scale, h * .49f);
        clock.setTextSize(android.util.TypedValue.COMPLEX_UNIT_PX, size);
        date.setTextSize(android.util.TypedValue.COMPLEX_UNIT_PX, Math.min(dp(17) * scale, h * .18f));
        super.onMeasure(widthSpec, heightSpec);
    }

    @Override protected void onAttachedToWindow() {
        super.onAttachedToWindow();
        for (ViewParent parent = getParent(); parent instanceof View; parent = parent.getParent()) {
            if ("com.android.launcher3.Workspace".equals(parent.getClass().getName())) {
                View workspace = (View) parent;
                if (workspace.getBackground() == null) workspace.setBackground(new Aurora());
                break;
            }
        }
    }

    private static final class Lens extends Drawable {
        private final int size;
        private final Paint ink = new Paint(Paint.ANTI_ALIAS_FLAG);
        Lens(int px) {
            size = px;
            ink.setColor(0xff424969);
            ink.setStyle(Paint.Style.STROKE);
            ink.setStrokeWidth(2);
            ink.setStrokeCap(Paint.Cap.ROUND);
        }
        @Override public void draw(Canvas c) {
            c.save();
            c.scale(size / 24f, size / 24f);
            c.drawCircle(10, 10, 7, ink);
            c.drawLine(15, 15, 21, 21, ink);
            c.restore();
        }
        @Override public int getIntrinsicWidth() { return size; }
        @Override public int getIntrinsicHeight() { return size; }
        @Override public void setAlpha(int a) { ink.setAlpha(a); }
        @Override public void setColorFilter(ColorFilter f) { ink.setColorFilter(f); }
        @Override public int getOpacity() { return PixelFormat.TRANSLUCENT; }
    }

    // Rasterize once per aspect change. The taskbar remains on the user's
    // wallpaper. The native widget has no animation loop or polling timer.
    private static final class Aurora extends Drawable {
        private final Paint bitmapPaint = new Paint(Paint.FILTER_BITMAP_FLAG);
        private Bitmap art;
        @Override protected void onBoundsChange(Rect b) {
            if (b.isEmpty()) return;
            int h = Math.round(768f * b.height() / b.width());
            h = Math.max(320, Math.min(h, 1280));
            if (art != null && art.getHeight() == h) return;
            art = Bitmap.createBitmap(768, h, Bitmap.Config.ARGB_8888);
            Canvas c = new Canvas(art);
            c.scale(.768f, h / 1300f);
            Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
            Shader.TileMode tile = Shader.TileMode.CLAMP;
            p.setShader(new LinearGradient(0, 0, 850, 1130,
                    new int[]{0xff16255e,0xff495ac4,0xff0c327a,0xff101d43}, null, tile));
            c.drawRect(0,0,1000,1300,p);
            p.setShader(new RadialGradient(115,620,780,0xff3fbfea,0x00178cff,tile));
            c.drawRect(0,0,1000,1300,p);
            Path wave = new Path();
            wave.moveTo(-40,675);
            wave.cubicTo(300,798,408,210,1040,220);
            wave.lineTo(1040,1300); wave.lineTo(-40,1300); wave.close();
            p.setShader(new LinearGradient(485,330,750,825,
                    new int[]{0xffc3f9ff,0xff6bd9fc,0xff3170ef,0xff20249f,0xff160d5a},
                    new float[]{0,.09f,.42f,.7f,1},tile));
            c.drawPath(wave,p);
            wave.reset();
            wave.moveTo(-20,683);
            wave.cubicTo(400,744,580,130,1060,280);
            wave.cubicTo(654,205,570,1090,-20,933);
            wave.close();
            p.setShader(new LinearGradient(455,325,798,752,
                    new int[]{0xffc4dfff,0xff988bff,0xff6653ec,0xff2726ae,0xff13156f},null,tile));
            c.drawPath(wave,p);
            wave.reset();
            wave.moveTo(-5,695);
            wave.cubicTo(381,1010,713,221,1050,303);
            wave.lineTo(1050,1200); wave.lineTo(-5,1200); wave.close();
            p.setShader(new LinearGradient(425,562,678,924,
                    new int[]{0xffbccdff,0xff889cff,0xff3c69dd,0xff1a3076,0xff101532},null,tile));
            c.drawPath(wave,p);
            p.setShader(new LinearGradient(0,725,0,1110,0x00111b37,0xff081028,tile));
            c.drawRect(0,725,1000,1300,p);
            p.setXfermode(new PorterDuffXfermode(PorterDuff.Mode.DST_IN));
            p.setShader(new LinearGradient(0,905,0,1110,Color.BLACK,Color.TRANSPARENT,tile));
            c.drawRect(0,905,1000,1300,p);
        }
        @Override public void draw(Canvas c) { if (art != null) c.drawBitmap(art,null,getBounds(),bitmapPaint); }
        @Override public void setAlpha(int a) { bitmapPaint.setAlpha(a); }
        @Override public void setColorFilter(ColorFilter f) { bitmapPaint.setColorFilter(f); }
        @Override public int getOpacity() { return PixelFormat.TRANSLUCENT; }
    }
}

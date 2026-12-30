package com.samsung.android.widget;

import android.content.Context;
import android.content.res.Configuration;
import android.graphics.Rect;
import android.graphics.drawable.GradientDrawable;
import android.view.Gravity;
import android.view.View;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.PopupWindow;
import android.widget.ScrollView;
import android.widget.TextView;

/** Optional tablet launcher compatibility view. Uses an ordinary attached window. */
public final class SemTipPopup implements View.OnAttachStateChangeListener {
    private final View anchor;
    private CharSequence message, action;
    private View.OnClickListener listener;
    private boolean expanded, targeted;
    private int targetX, targetY;
    private PopupWindow window;

    public SemTipPopup(View anchor) {
        this.anchor = java.util.Objects.requireNonNull(anchor);
    }

    public void setMessage(CharSequence value) { message = value; }
    public void setExpanded(boolean value) { expanded = value; }
    public void setAction(CharSequence title, View.OnClickListener callback) {
        action = title;
        listener = callback;
    }
    public void setTargetPosition(int x, int y) {
        targeted = true;
        targetX = x;
        targetY = y;
    }

    public boolean isShowing() { return window != null && window.isShowing(); }
    public void dismiss(boolean animate) {
        if (window == null) return;
        if (!animate) window.setAnimationStyle(0);
        window.dismiss();
    }

    @Override public void onViewAttachedToWindow(View v) {}
    @Override public void onViewDetachedFromWindow(View v) { dismiss(false); }

    public void show(int direction) {
        dismiss(false);
        if (!anchor.isAttachedToWindow() || anchor.getWindowToken() == null) return;
        Context context = anchor.getContext();
        float density = context.getResources().getDisplayMetrics().density;
        int gap = Math.round(8 * density);
        Rect bounds = new Rect();
        anchor.getWindowVisibleDisplayFrame(bounds);
        int[] screen = new int[2];
        int[] local = new int[2];
        anchor.getLocationOnScreen(screen);
        anchor.getLocationInWindow(local);
        bounds.offset(local[0] - screen[0], local[1] - screen[1]);
        bounds.inset(gap, gap);
        if (bounds.isEmpty()) return;
        boolean night = (context.getResources().getConfiguration().uiMode
                & Configuration.UI_MODE_NIGHT_MASK) == Configuration.UI_MODE_NIGHT_YES;
        LinearLayout content = new LinearLayout(context);
        content.setOrientation(LinearLayout.VERTICAL);
        content.setPadding(gap * 2, gap * 2, gap * 2, gap * 2);
        TextView text = new TextView(context);
        text.setTextColor(night ? 0xffeff2fa : 0xff11223d);
        text.setTextSize(16);
        boolean compact = !expanded && listener != null && action != null;
        text.setText(compact ? "?" : message);
        text.setContentDescription(message);
        content.addView(text);
        if (compact) {
            text.setMinimumHeight(Math.round(48 * density));
            text.setMinimumWidth(Math.round(48 * density));
            text.setGravity(Gravity.CENTER);
            text.setOnClickListener(v -> {
                expanded = true;
                show(direction);
            });
        } else if (listener != null && action != null) {
            Button button = new Button(context);
            button.setText(action);
            View.OnClickListener callback = listener;
            button.setOnClickListener(v -> {
                dismiss(true);
                callback.onClick(v);
            });
            content.addView(button);
        }
        ScrollView scroll = new ScrollView(context);
        scroll.addView(content);
        GradientDrawable bg = new GradientDrawable();
        bg.setCornerRadius(gap * 2);
        bg.setColor(night ? 0xff1d293b : 0xffeff5ff);
        scroll.setBackground(bg);
        int maxWidth = Math.min(bounds.width(), Math.round(360 * density));
        scroll.measure(View.MeasureSpec.makeMeasureSpec(maxWidth, View.MeasureSpec.AT_MOST),
                View.MeasureSpec.makeMeasureSpec(bounds.height(), View.MeasureSpec.AT_MOST));
        int w = scroll.getMeasuredWidth(), h = scroll.getMeasuredHeight();
        int x = targeted ? targetX : local[0] + anchor.getWidth() / 2;
        int y = targeted ? targetY : local[1];
        int bottom = targeted ? y : y + anchor.getHeight();
        int left = TipPosition.clamp(x - w / 2, w, bounds.left, bounds.right);
        int top = TipPosition.top(y, bottom, h, bounds.top, bounds.bottom, gap,
                direction == 0 || direction == 1);
        PopupWindow popup = new PopupWindow(scroll, w, h, true);
        popup.setBackgroundDrawable(new android.graphics.drawable.ColorDrawable(0));
        popup.setOutsideTouchable(true);
        popup.setElevation(gap);
        popup.setOnDismissListener(() -> {
            if (window == popup) {
                anchor.removeOnAttachStateChangeListener(this);
                window = null;
            }
        });
        popup.showAtLocation(anchor, Gravity.LEFT | Gravity.TOP, left, top);
        window = popup;
        anchor.addOnAttachStateChangeListener(this);
    }
}
